"""Test della scheda «Controllo» per i titoli non USA, con i bilanci di Yahoo (app/titoli/controllo.py e le rotte): niente Internet."""
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.fornitori import ErroreFornitore, Quotazione
from app.fornitori.yahoo import DatiMercato, Dettagli, Stime, StimaPeriodo
from app.titoli import controllo
from tests.titoli.test_bilanci_yahoo import MLN, dati_sap, punti

S = {"id": None, "nome": "SAP SE", "sigla": "SAP.DE", "simbolo": "SAP.DE", "valuta": "EUR", "settore": "", "paese": "", "nota_libera": ""}


def voci(scheda):
    return {x["id"]: x for p in scheda["passi"] for x in p["voci"]}


class TestScheda(unittest.TestCase):
    def test_la_scheda_lo_dice_e_scrive_in_euro(self):
        scheda = controllo.costruisci(S, None, 160.0, None, date(2026, 11, 21), None, yahoo=dati_sap(), capitalizzazione=185e9)
        self.assertTrue(scheda["disponibile"])
        self.assertEqual(scheda["origine_bilanci"], "yahoo")
        self.assertEqual(scheda["titolo"]["valuta"], "EUR")
        self.assertIn("Yahoo", scheda["avvisi_dati"][0])
        self.assertIn("EUR", scheda["avvisi_dati"][0])
        self.assertIn("Yahoo", scheda["fonti"][0])
        v = voci(scheda)
        self.assertAlmostEqual(v["crescita_ricavi"]["valore"], 7.68, places=1)
        self.assertIn("anno fiscale", v["crescita_ricavi"]["nota"])
        self.assertNotIn("ricavi_prima", v)                          # il confronto è su anni fiscali: la voce a 12 mesi non c'è
        self.assertEqual(v["ricavi_fiscale"]["valore"], 36800 * MLN)
        self.assertIsNone(v["diluizione"]["valore"])                 # il dato che Yahoo non ha resta vuoto
        self.assertEqual(v["diluizione"]["tono"], "manca")
        self.assertNotIn("GAAP", v["eps"]["nota"])                   # i bilanci di Yahoo non sono US-GAAP

    def test_la_scheda_della_sec_resta_come_prima(self):
        from tests.titoli.test_controllo import S as S_SEC
        from tests.titoli.test_controllo import fatti_con_utile_netto
        scheda = controllo.costruisci(S_SEC, fatti_con_utile_netto((60, 100, 120, 70, 40)), 50.0, None, date(2026, 11, 20))
        self.assertEqual(scheda["origine_bilanci"], "sec")
        self.assertEqual(scheda["titolo"]["valuta"], "USD")
        self.assertIn("ricavi_prima", voci(scheda))
        self.assertIn("SEC", scheda["fonti"][0])

    def test_senza_capitalizzazione_i_rapporti_con_il_prezzo_restano_vuoti(self):
        v = voci(controllo.costruisci(S, None, 160.0, None, date(2026, 11, 21), None, yahoo=dati_sap(), capitalizzazione=None))
        self.assertIsNone(v["capitalizzazione"]["valore"])
        self.assertIsNone(v["prezzo_flusso"]["valore"])

    def test_bilanci_senza_ricavi_non_sono_disponibili(self):
        scheda = controllo.costruisci(S, None, 160.0, None, date(2026, 11, 21), None,
                                      yahoo={"valuta": "EUR", "serie": {"annualNetIncome": punti(("2025-12-31", 1))}})
        self.assertFalse(scheda["disponibile"])


class TestRotta(unittest.TestCase):
    """Il ramo Yahoo delle rotte: solo lettura."""

    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    @staticmethod
    def dettagli(valuta="EUR"):
        return Dettagli(Quotazione(prezzo=Decimal("160")), valuta, "SAP SE", "XETRA")

    @staticmethod
    def mercato_dati(capitalizzazione):
        return DatiMercato(pe=None, ps=None, capitalizzazione=Decimal(str(capitalizzazione)), prezzo=Decimal("160"), azioni=None, fine_anno=None)

    def leggi(self, sigla="SAP.DE", valuta_prezzo="EUR", capitalizzazione=185e9, stime=None):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            m.yahoo.attivo = True
            def conta():
                with db.apri() as con:
                    return [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("strumenti", "stime_analisti", "controllo_scelte")]
            prima = conta()
            with patch.object(m.sec, "fatti", AsyncMock(return_value=None)), \
                 patch.object(m.yahoo, "bilanci", AsyncMock(return_value=dati_sap())), \
                 patch.object(m.yahoo, "dettagli", AsyncMock(return_value=self.dettagli(valuta_prezzo))), \
                 patch.object(m.yahoo, "dati_di_mercato", AsyncMock(return_value=self.mercato_dati(capitalizzazione))), \
                 patch.object(m.yahoo, "profilo", AsyncMock(return_value=("Germany", "Technology"))), \
                 patch.object(m.yahoo, "stime", AsyncMock(return_value=stime or Stime("SAP.DE", {}))):
                r = c.get(f"/api/controllo/sigla/{sigla}")
            self.assertEqual(prima, conta())                           # niente titolo, niente stime, niente scelte salvate
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_un_titolo_europeo_si_controlla_con_i_bilanci_di_yahoo(self):
        d = self.leggi()
        self.assertTrue(d["disponibile"], d)
        self.assertEqual(d["origine_bilanci"], "yahoo")
        self.assertEqual(d["titolo"]["valuta"], "EUR")
        self.assertEqual(d["titolo"]["nome"], "SAP SE")
        v = voci(d)
        self.assertEqual(v["prezzo"]["valore"], 160.0)
        self.assertEqual(v["capitalizzazione"]["valore"], 185e9)
        self.assertEqual(v["settore"]["valore"], "Technology")
        self.assertIn("Prezzo: letto ora da Yahoo", d["fonti"][-1])

    def test_con_il_prezzo_in_un_altra_valuta_non_si_confronta(self):
        d = self.leggi(valuta_prezzo="USD")
        self.assertTrue(d["disponibile"], d)
        v = voci(d)
        self.assertIsNone(v["prezzo"]["valore"])
        self.assertIsNone(v["capitalizzazione"]["valore"])
        self.assertTrue(any("non li confronto" in a for a in d["avvisi_dati"]))

    def test_se_le_azioni_non_tornano_con_la_capitalizzazione_non_si_calcola_il_pe(self):
        stime = Stime("SAP.DE", {"0y": StimaPeriodo("0y", date(2026, 12, 31), Decimal("6"), Decimal("1"), 10, 8),
                                 "+1y": StimaPeriodo("+1y", date(2027, 12, 31), Decimal("7"), Decimal("1"), 12, 9)})
        d = self.leggi(capitalizzazione=60e9, stime=stime)             # 160 × 1,154 mld di azioni = 185 mld, non 60: forse un ADR
        v = voci(d)
        self.assertEqual(v["capitalizzazione"]["valore"], 60e9)        # vale quella di Yahoo
        self.assertIsNone(v["pe_atteso"]["valore"])
        self.assertTrue(any("ADR" in a for a in d["avvisi_dati"]))

    def test_la_sigla_con_cifra_iniziale_e_valida(self):
        from app.api.titoli.controllo import SIGLA_VALIDA
        for ok in ("1COV.DE", "0700.HK", "SAP.DE", "BRK-B", "OMGX"):
            self.assertTrue(SIGLA_VALIDA.match(ok), ok)
        self.assertFalse(SIGLA_VALIDA.match("$$$"))

    def test_yahoo_che_non_risponde_si_avvisa(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            m.yahoo.attivo = True
            with patch.object(m.sec, "fatti", AsyncMock(return_value=None)), \
                 patch.object(m.yahoo, "bilanci", AsyncMock(side_effect=ErroreFornitore("giù", rete=True))):
                d = c.get("/api/controllo/sigla/SAP.DE").json()
        self.assertFalse(d["disponibile"])
        self.assertIn("Yahoo", d["motivo"])

    def test_un_azione_europea_in_portafoglio_usa_il_prezzo_salvato(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            m.yahoo.attivo = True
            with db.apri() as con:
                ident = con.execute("INSERT INTO strumenti (classe, nome, sigla, simbolo, fonte, valuta, creato_il) "
                                    "VALUES ('azione', 'SAP SE', 'SAP', 'SAP.DE', 'yahoo', 'EUR', '2026-11-20')").lastrowid
                con.execute("INSERT INTO prezzi_attuali (strumento_id, prezzo) VALUES (?, '150')", (ident,))
                con.commit()
            with patch.object(m.yahoo, "bilanci", AsyncMock(return_value=dati_sap())), \
                 patch.object(m.yahoo, "dettagli", AsyncMock(side_effect=AssertionError("il prezzo è già salvato"))), \
                 patch.object(m.yahoo, "dati_di_mercato", AsyncMock(return_value=self.mercato_dati(173e9))), \
                 patch.object(m.yahoo, "stime", AsyncMock(return_value=Stime("SAP.DE", {}))):
                d = c.get(f"/api/controllo/{ident}").json()
        self.assertTrue(d["disponibile"], d)
        self.assertEqual(voci(d)["prezzo"]["valore"], 150.0)
        self.assertEqual(d["titolo"]["id"], ident)


if __name__ == "__main__":
    unittest.main()
