"""Avviso di pareggio delle azioni singole: fino a «visto», riarmo quando il prezzo torna sotto il pari."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi

JSON = {"Content-Type": "application/json"}


class TestAvvisiPrezzo(unittest.TestCase):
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

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def avvisi(self, c):
        return self.ok(c.get("/api/panoramica"))["avvisi_prezzo"]

    def prezzo(self, c, sid, valore):
        self.ok(c.post(f"/api/strumenti/{sid}/prezzi", json={"prezzo": valore, "data": oggi().isoformat()}))

    def test_avviso_pareggio_azioni_singole(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "azione", "fonte": "manuale", "nome": "Titolo", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100"},
                "prezzo_manuale": {"prezzo": "101"}}))["id"]
            self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100"},
                "prezzo_manuale": {"prezzo": "110"}}))
            self.assertEqual(self.avvisi(c), [])                                      # spento finché non lo si accende
            from app import db                                                         # l'impostazione non ha più una rotta
            from app.portafoglio import regole
            with db.apri() as con:
                regole.salva_impostazioni(con, {"avviso_pareggio_azioni": "1"})
            [a] = self.avvisi(c)                                                       # l'ETF in guadagno non conta
            self.assertEqual((a["id"], a["lato"], a["guadagno_netto_eur"]), (sid, "pareggio", 9.0))  # +10 € − 1 € di commissione
            self.ok(c.post(f"/api/strumenti/{sid}/avviso-visto", json={"lato": "pareggio"}))
            self.assertEqual(self.avvisi(c), [])
            self.prezzo(c, sid, "100,05")                                              # +0,50 €: meno della commissione
            self.assertEqual(self.avvisi(c), [])                                       # sotto il pari: si riarma
            self.prezzo(c, sid, "100,1")                                               # +1 €: esattamente in pari
            [a] = self.avvisi(c)
            self.assertEqual(a["guadagno_netto_eur"], 0.0)
            from app.util import ErroreDati
            with db.apri() as con, self.assertRaises(ErroreDati):
                regole.salva_impostazioni(con, {"avviso_pareggio_azioni": "2"})


if __name__ == "__main__":
    unittest.main()
