"""Test dei promemoria con data e del PAC del mese (carta «Da fare» della Dashboard)."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.promemoria import piu_mesi, prossima_scadenza, stato
from app.config import cfg
from app.sicurezza import cestino
from app.util import oggi


class TestScadenze(unittest.TestCase):
    def test_piu_mesi_fine_mese(self):
        self.assertEqual(piu_mesi(date(2027, 1, 31), 1), date(2027, 2, 28))
        self.assertEqual(piu_mesi(date(2026, 11, 15), 3), date(2027, 2, 15))
        self.assertEqual(piu_mesi(date(2026, 12, 1), 12), date(2027, 12, 1))

    def test_prossima_scadenza_dopo_oggi(self):
        # in ritardo di mesi: salta direttamente alla prima scadenza futura, non una alla volta
        self.assertEqual(prossima_scadenza(date(2026, 1, 31), "mensile", date(2026, 5, 10)), date(2026, 5, 31))
        self.assertEqual(prossima_scadenza(date(2026, 1, 1), "trimestrale", date(2026, 1, 1)), date(2026, 4, 1))
        self.assertEqual(prossima_scadenza(date(2027, 1, 1), "annuale", date(2026, 12, 20)), date(2028, 1, 1))

    def test_stato(self):
        o = date(2026, 12, 1)
        self.assertEqual(stato(o, o), "scaduto")
        self.assertEqual(stato(o + timedelta(days=7), o), "vicino")
        self.assertEqual(stato(o + timedelta(days=8), o), "futuro")


class TestApiPromemoria(unittest.TestCase):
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

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_promemoria(self):
        o = oggi()
        with TestClient(self.app, base_url="http://localhost") as c:
            vuoto = self.ok(c.get("/api/v2/promemoria"))
            self.assertEqual(vuoto["promemoria"], [])
            self.assertIsNone(vuoto["pac"])            # nessun PAC salvato
            scaduto = self.ok(c.post("/api/v2/promemoria", json={"data": o.isoformat(), "titolo": "Controllo",
                                                                  "ripeti": "trimestrale"}))["id"]
            futuro = self.ok(c.post("/api/v2/promemoria", json={"data": (o + timedelta(days=30)).strftime("%d/%m/%Y"),
                                                                 "titolo": "Tasso BancaDemo", "testo": "nuovo tasso"}))["id"]
            elenco = self.ok(c.get("/api/v2/promemoria"))["promemoria"]
            self.assertEqual([(p["id"], p["stato"]) for p in elenco], [(scaduto, "scaduto"), (futuro, "futuro")])
            # «Fatto» su un promemoria che si ripete: passa alla scadenza successiva
            r = self.ok(c.post(f"/api/v2/promemoria/{scaduto}/fatto", json={}))
            self.assertEqual(r["prossima"], piu_mesi(o, 3).isoformat())
            # «Fatto» su un promemoria di una volta sola: sparisce dall'elenco ma resta nel database
            self.ok(c.post(f"/api/v2/promemoria/{futuro}/fatto", json={}))
            self.assertEqual([p["id"] for p in self.ok(c.get("/api/v2/promemoria"))["promemoria"]], [scaduto])
            self.assertEqual(c.post(f"/api/v2/promemoria/{futuro}/fatto", json={}).status_code, 422)
            # modifica, errori e eliminazione
            self.ok(c.put(f"/api/v2/promemoria/{scaduto}", json={"data": o.isoformat(), "titolo": "Controllo trimestrale",
                                                                 "ripeti": "annuale"}))
            p = self.ok(c.get("/api/v2/promemoria"))["promemoria"][0]
            self.assertEqual((p["titolo"], p["ripeti"]), ("Controllo trimestrale", "annuale"))
            self.assertEqual(c.post("/api/v2/promemoria", json={"data": o.isoformat(), "titolo": ""}).status_code, 422)
            self.assertEqual(c.post("/api/v2/promemoria", json={"data": "31/02/2027", "titolo": "x"}).status_code, 422)
            self.assertEqual(c.post("/api/v2/promemoria", json={"data": o.isoformat(), "titolo": "x",
                                                                "ripeti": "settimanale"}).status_code, 422)
            self.ok(c.delete(f"/api/v2/promemoria/{scaduto}", headers={"Content-Type": "application/json"}))
            self.assertEqual(self.ok(c.get("/api/v2/promemoria"))["promemoria"], [])
            self.assertEqual(c.delete(f"/api/v2/promemoria/{scaduto}", headers={"Content-Type": "application/json"}).status_code, 422)

    def test_pac_del_mese(self):
        o = oggi()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "5000"}))
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {}, "pac_mensile": "500"}))
            pac = self.ok(c.get("/api/v2/promemoria"))["pac"]
            self.assertEqual((pac["importo"], pac["registrato"], pac["mancante"], pac["fatto"]), (500, 0, 500, False))
            # un acquisto del mese passato non conta; uno di questo mese sì (commissioni comprese)
            mese_scorso = o.replace(day=1) - timedelta(days=1)
            r = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Mondo", "valuta": "EUR"},
                "operazione": {"data": mese_scorso.isoformat(), "quantita": "1", "prezzo": "100"},
                "prezzo_manuale": {"prezzo": "100"}}))
            sid = r["id"]
            self.assertEqual(self.ok(c.get("/api/v2/promemoria"))["pac"]["registrato"], 0)
            self.ok(c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "acquisto", "data": o.isoformat(),
                                                   "quantita": "3", "prezzo": "100", "commissioni": "2"}))
            pac = self.ok(c.get("/api/v2/promemoria"))["pac"]
            self.assertEqual((pac["registrato"], pac["mancante"], pac["fatto"]), (302, 198, False))
            # le vendite non contano; arrivati al PAC è fatto
            self.ok(c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "vendita", "data": o.isoformat(),
                                                   "quantita": "1", "prezzo": "100"}))
            self.ok(c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "acquisto", "data": o.isoformat(),
                                                   "quantita": "2", "prezzo": "100"}))
            pac = self.ok(c.get("/api/v2/promemoria"))["pac"]
            self.assertEqual((pac["registrato"], pac["mancante"], pac["fatto"]), (502, 0, True))


if __name__ == "__main__":
    unittest.main()
