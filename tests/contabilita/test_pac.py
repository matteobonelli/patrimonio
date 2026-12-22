"""Test di «Registra il PAC» (2/12/2026): proposta per la finestra e acquisti registrati tutti insieme o nessuno."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import cfg
from app.sicurezza import cestino
from app.util import oggi


class TestRegistraPac(unittest.TestCase):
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

    def saldo(self, c, conto_id):
        return round(sum(m["importo"] for m in self.ok(c.get(f"/api/movimenti?conto_id={conto_id}"))["movimenti"]), 2)

    def nuovo(self, c, nome, prezzo, comparto):
        r = self.ok(c.post("/api/posizioni", json={
            "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
            "operazione": {"data": "2026-01-05", "quantita": "1", "prezzo": prezzo, "comparto_id": comparto},
            "prezzo_manuale": {"prezzo": prezzo}}))
        return r["id"]

    def test_proposta_e_registrazione(self):
        o = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            banca = self.ok(c.post("/api/conti", json={"nome": "Banca", "tipo": "conto_corrente", "saldo": "1000"}))["id"]
            broker = self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "2000"}))["id"]
            vuoto = self.ok(c.post("/api/v2/comparti", json={"nome": "Altro", "cassa_id": banca}))["id"]
            tr = self.ok(c.post("/api/v2/comparti", json={"nome": "Broker", "cassa_id": broker}))["id"]
            etf = self.nuovo(c, "Fondo Mondo", "100", tr)
            obb = self.nuovo(c, "Obbligazioni", "50", tr)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(etf): "80", str(obb): "20"},
                                                     "pac_mensile": "500"}))

            # proposta: comparto dell'ultimo acquisto (non il primo creato), prezzi, PAC del mese
            p = self.ok(c.get("/api/v2/pac/proposta?perimetro=tutto"))
            self.assertEqual(p["comparto_id"], tr)
            self.assertEqual({x["id"] for x in p["comparti"]}, {vuoto, tr})
            self.assertEqual({x["strumento_id"]: x["prezzo"] for x in p["strumenti"]}, {etf: 100.0, obb: 50.0})
            self.assertEqual((p["pac"]["importo"], p["pac"]["mancante"]), (500, 500))

            # una riga sbagliata: non entra niente (né l'altra riga né il movimento di cassa)
            prima = self.saldo(c, broker)
            r = c.post("/api/v2/pac/registra", json={"data": o, "comparto_id": tr, "acquisti": [
                {"strumento_id": etf, "quantita": "4", "prezzo": "100"},
                {"strumento_id": obb, "quantita": "0", "prezzo": "50"}]})
            self.assertEqual(r.status_code, 422)
            self.assertIn("Obbligazioni", r.json()["errore"])
            self.assertEqual(self.saldo(c, broker), prima)
            self.assertEqual(self.ok(c.get("/api/v2/promemoria"))["pac"]["registrato"], 0)

            # tutto giusto: due acquisti sulla cassa del comparto, PAC del mese fatto
            esito = self.ok(c.post("/api/v2/pac/registra", json={"data": o, "comparto_id": tr, "acquisti": [
                {"strumento_id": etf, "quantita": "4", "prezzo": "100"},
                {"strumento_id": obb, "quantita": "2", "prezzo": "50", "commissioni": "0"}]}))
            self.assertEqual((esito["registrati"], esito["totale"]), (2, 500.0))
            self.assertEqual(self.saldo(c, broker), round(prima - 500, 2))
            self.assertEqual(self.saldo(c, banca), 1000.0)
            self.assertTrue(self.ok(c.get("/api/v2/promemoria"))["pac"]["fatto"])

            # errori di forma
            self.assertEqual(c.post("/api/v2/pac/registra", json={"data": o, "comparto_id": tr, "acquisti": []}).status_code, 422)
            doppio = [{"strumento_id": etf, "quantita": "1", "prezzo": "100"}] * 2
            self.assertEqual(c.post("/api/v2/pac/registra", json={"data": o, "comparto_id": tr, "acquisti": doppio}).status_code, 422)
            self.assertEqual(c.post("/api/v2/pac/registra", json={"data": o, "comparto_id": 999, "acquisti": doppio[:1]}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
