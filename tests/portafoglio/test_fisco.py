"""Test della stima fiscale (imposta se vendessi oggi) e delle aliquote."""
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from app import db
from app.portafoglio import fisco, regole
from app.config import cfg

IMP = {k: Decimal(p) for k, (_, p, _) in regole.IMPOSTAZIONI.items()}
OGGI = date(2026, 11, 17)


def posizione(**campi):
    return {"id": 1, "nome": "MNDO", "classe": "etf", "chiusa": False, "valore_eur": 1200.0, "costo_eur": 1000.0, **campi}


class TestStimaVendita(unittest.TestCase):
    def test_imposta_per_classe_e_nessuna_sulle_perdite(self):
        r = fisco.stima_vendita([
            posizione(),                                                                    # +200 al 26% = 52
            posizione(id=2, nome="BTP", classe="obbligazione", valore_eur=1100.0, costo_eur=1000.0),   # +100 al 12,5% = 12,5
            posizione(id=3, nome="Bitcoin", classe="cripto", valore_eur=900.0, costo_eur=1000.0),      # perdita: 0
            posizione(id=4, nome="Venduta", chiusa=True),
            posizione(id=5, nome="Senza prezzo", valore_eur=None)], IMP)
        per_id = {x["id"]: x for x in r["righe"]}
        self.assertEqual(set(per_id), {1, 2, 3})
        self.assertEqual((per_id[1]["imposta"], per_id[1]["netto"]), (52.0, 1148.0))
        self.assertEqual(per_id[2]["imposta"], 12.5)
        self.assertEqual((per_id[3]["imposta"], per_id[3]["latente"]), (0.0, -100.0))
        self.assertEqual(r["imposta_totale"], 64.5)
        self.assertEqual(r["latente_totale"], 200.0)             # 200 + 100 − 100
        self.assertEqual(r["righe"][0]["id"], 1)                  # dalla più cara

    def test_aliquote_modificate(self):
        r = fisco.stima_vendita([posizione(classe="cripto")], {**IMP, "aliquota_cripto": Decimal("26")})
        self.assertEqual(r["imposta_totale"], 52.0)


class ConDatabase(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()

    def tearDown(self):
        self.cartella.cleanup()


class TestImpostazioni(ConDatabase):
    def test_aliquote_salvate_e_limite(self):
        from app.util import ErroreDati
        with db.apri() as con:
            self.assertEqual(regole.leggi_impostazioni(con)["aliquota_azioni_etf"], Decimal(26))
            regole.salva_impostazioni(con, {"aliquota_cripto": "26", "aliquota_obbligazioni": "12,5"})
            valori = regole.leggi_impostazioni(con)
            self.assertEqual((valori["aliquota_cripto"], valori["aliquota_obbligazioni"]), (Decimal(26), Decimal("12.5")))
            with self.assertRaises(ErroreDati):
                regole.salva_impostazioni(con, {"aliquota_azioni_etf": "260"})


if __name__ == "__main__":
    unittest.main()
