"""Grafico del prezzo di una posizione: medie mobili, taglio del periodo, livelli e percorso API (numeri a mano)."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.rischio_e_timing import grafico
from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi

OGGI = date(2026, 11, 17)


def chiusure(valori, fine=OGGI):
    n = len(valori)
    return [(fine - timedelta(days=n - 1 - i), float(v)) for i, v in enumerate(valori)]


def posizione(**campi):
    base = {"id": 1, "nome": "Titolo", "fonte": "yahoo", "valuta": "EUR", "quotazione": "unita", "prezzo": 110.0,
            "prezzo_medio": 80.0, "soglia_sotto": "", "soglia_sopra": "", "trailing_pct": ""}
    return {**base, **campi}


class TestSerie(unittest.TestCase):
    def test_media_mobile(self):
        self.assertEqual(grafico.medie_mobili([1, 2, 3, 4, 5], 3), [None, None, 2.0, 3.0, 4.0])
        self.assertEqual(grafico.medie_mobili([1, 2], 3), [None, None])

    def test_taglio_del_periodo_con_medie_calcolate_sull_intera_serie(self):
        r = grafico.serie_con_medie(chiusure(range(1, 61)), None, OGGI, 3)     # 60 giorni: 1, 2, … 60
        self.assertEqual(r["prezzi"], [57.0, 58.0, 59.0, 60.0])                 # ultimi 3 giorni di calendario (4 punti)
        self.assertEqual(r["media_50"][-1], 35.5)                               # media di 11…60
        self.assertEqual(r["media_50"][0], 32.5)                                # media di 8…57: c'era già prima del taglio
        self.assertEqual(r["media_200"], [None] * 4)                            # servono 200 giorni
        self.assertEqual((r["giorni"][0], r["giorni"][-1], r["punti_totali"]), ("2026-11-14", "2026-11-17", 60))

    def test_il_prezzo_di_adesso_si_aggiunge_solo_se_piu_recente(self):
        ieri = OGGI - timedelta(days=1)
        r = grafico.serie_con_medie(chiusure([100.0] * 5, fine=ieri), 105.0, OGGI, 30)
        self.assertEqual((r["giorni"][-1], r["prezzi"][-1]), ("2026-11-17", 105.0))
        r = grafico.serie_con_medie(chiusure([100.0] * 5), 105.0, OGGI, 30)       # la chiusura di oggi è provvisoria: vale il prezzo live
        self.assertEqual((r["prezzi"][-1], len(r["prezzi"])), (105.0, 5))
        r = grafico.serie_con_medie(chiusure([100.0] * 5, fine=ieri), 100.0, OGGI, 30)   # weekend: stesso prezzo, nessun punto in più
        self.assertEqual(len(r["prezzi"]), 5)


class TestLivelli(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il)
                           VALUES (1, 'azione', 'Titolo', 'yahoo', 'EUR', 'x')""")
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'acquisto', '2026-03-01', '10', '80', 'EUR', 'x')""")

    def tearDown(self):
        self.cartella.cleanup()

    def test_livelli_con_trailing_e_senza(self):
        with db.apri() as con:
            con.executemany("INSERT INTO chiusure VALUES (1, ?, ?)", [("2026-02-01", "150"), ("2026-04-01", "120")])   # il 150 è prima dell'acquisto
            r = grafico.livelli(con, posizione(soglia_sotto="90", soglia_sopra="130", trailing_pct="10"))
            self.assertEqual((r["carico"], r["stop"], r["target"]), (80.0, 90.0, 130.0))
            self.assertEqual((r["trailing"]["massimo"], r["trailing"]["stop"], r["trailing"]["pct"]), (120.0, 108.0, 10.0))
            self.assertEqual(r["trailing"]["giorno_massimo"], "2026-04-01")
            vuoti = grafico.livelli(con, posizione())
        self.assertEqual((vuoti["stop"], vuoti["target"], vuoti["trailing"]), (None, None, None))

    def test_riepilogo_disponibile_manuale_e_storico_mancante(self):
        with db.apri() as con:
            con.executemany("INSERT INTO chiusure VALUES (1, ?, ?)",
                            [(d.isoformat(), str(v)) for d, v in chiusure([100, 101, 102, 103])])
            r = grafico.riepilogo(con, posizione(), OGGI, 365)
            manuale = grafico.riepilogo(con, posizione(fonte="manuale"), OGGI, 365)
            senza = grafico.riepilogo(con, posizione(id=2), OGGI, 365, "Yahoo non risponde")
        self.assertTrue(r["disponibile"])
        self.assertEqual(r["livelli"]["carico"], 80.0)
        self.assertEqual(r["prezzi"], [100.0, 101.0, 102.0, 110.0])                # l'ultima chiusura (oggi) vale il prezzo di adesso
        self.assertFalse(manuale["disponibile"])
        self.assertIn("a mano", manuale["motivo"])
        self.assertFalse(senza["disponibile"])
        self.assertIn("Yahoo non risponde", senza["motivo"])


class TestApi(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def test_percorso_grafico(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = c.post("/api/posizioni", json={
                "strumento": {"classe": "azione", "fonte": "manuale", "nome": "Titolo", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100"}, "prezzo_manuale": {"prezzo": "100"}})
            sid = r.json()["id"]
            g = c.get(f"/api/strumenti/{sid}/grafico")
            self.assertEqual(g.status_code, 200, g.text)
            self.assertFalse(g.json()["disponibile"])                                # prezzo manuale: nessuno storico
            self.assertEqual(c.get(f"/api/strumenti/{sid}/grafico?giorni=7").status_code, 422)
            inesistente = c.get("/api/strumenti/9999/grafico")
            self.assertEqual((inesistente.status_code, inesistente.json()["codice"]), (422, "non_trovato"))


if __name__ == "__main__":
    unittest.main()
