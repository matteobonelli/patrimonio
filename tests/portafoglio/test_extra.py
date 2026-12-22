"""Dividendi, altri beni e profilo paese/settore: salvataggio, totali e ripartizioni."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi


JSON = {"Content-Type": "application/json"}


class TestExtra(unittest.TestCase):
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

    def posizione(self, c, nome, prezzo):
        return self.ok(c.post("/api/posizioni", json={
            "strumento": {"classe": "azione", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
            "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
            "prezzo_manuale": {"prezzo": prezzo}}))["id"]

    def test_paese_e_settore(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            a = self.posizione(c, "Alfa", "100")      # 1000 €
            b = self.posizione(c, "Beta", "300")      # 3000 €
            self.posizione(c, "Gamma", "100")         # 1000 €, senza profilo
            self.ok(c.put(f"/api/strumenti/{a}/profilo", json={"paese": "Stati Uniti", "settore": "Tecnologia"}))
            self.ok(c.put(f"/api/strumenti/{b}/profilo", json={"paese": "Stati Uniti", "settore": "Energia"}))
            p = self.ok(c.get("/api/panoramica"))
            paesi = {v["nome"]: v for v in p["per_paese"]}
            self.assertEqual(paesi["Stati Uniti"]["valore"], 4000.0)
            self.assertAlmostEqual(paesi["Stati Uniti"]["quota"], 80.0)
            self.assertEqual(p["per_paese"][-1]["nome"], "Non indicato")
            self.assertEqual([v["nome"] for v in p["per_settore"]], ["Energia", "Tecnologia", "Non indicato"])
            self.assertEqual(next(x for x in p["posizioni"] if x["id"] == a)["settore"], "Tecnologia")

    def test_profili_automatici_dal_nome(self):
        from app.portafoglio import profili
        self.assertEqual(profili.dal_nome("Fondo Mondo All-World (acc)", "etf"), ("Mondo", "Diversificato"))
        self.assertEqual(profili.dal_nome("Oro fisico ETC", "etf"), ("Mondo", "Materie prime"))
        self.assertEqual(profili.dal_nome("Fondo Monetario EUR Overnight", "etf"), ("Europa", "Obbligazioni"))
        self.assertEqual(profili.dal_nome("Indice S&P 500 UCITS (Acc)", "etf"), ("Stati Uniti", "Diversificato"))
        self.assertEqual(profili.dal_nome("Bitcoin", "cripto"), ("Mondo", "Criptovalute"))
        self.assertEqual(profili.da_yahoo("United States", "Technology"), ("Stati Uniti", "Tecnologia"))
        with TestClient(self.app, base_url="http://localhost") as c:
            a = self.posizione(c, "Fondo Mondo All-World", "100")
            r = self.ok(c.post("/api/profili/automatici", headers=JSON))
            self.assertEqual(r["risolti"], 1)
            p = next(x for x in self.ok(c.get("/api/panoramica"))["posizioni"] if x["id"] == a)
            self.assertEqual((p["paese"], p["settore"]), ("Mondo", "Diversificato"))     # titolo manuale: dal nome
            self.ok(c.put(f"/api/strumenti/{a}/profilo", json={"paese": "Italia", "settore": "Finanza"}))
            self.ok(c.post("/api/profili/automatici", headers=JSON))
            p = next(x for x in self.ok(c.get("/api/panoramica"))["posizioni"] if x["id"] == a)
            self.assertEqual((p["paese"], p["settore"]), ("Italia", "Finanza"))      # ciò che scrivi tu non si tocca


if __name__ == "__main__":
    unittest.main()
