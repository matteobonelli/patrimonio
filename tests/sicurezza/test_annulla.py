"""«Annulla» dopo un'eliminazione: movimenti, operazioni, prezzi manuali e promemoria."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi

JSON = {"Content-Type": "application/json"}


class TestAnnulla(unittest.TestCase):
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

    def client(self):
        return TestClient(self.app, base_url="http://localhost")

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def elimina(self, c, percorso):
        return self.ok(c.request("DELETE", percorso, headers=JSON))["annulla"]

    def rifiutato(self, c, chiave, parola):
        r = c.post(f"/api/annulla/{chiave}", json={})
        self.assertEqual(r.status_code, 422, r.text)
        self.assertIn(parola, r.json()["errore"])

    def test_movimento_torna_uguale(self):
        with self.client() as c:
            self.assertTrue(self.ok(c.get("/api/panoramica"))["annulla_eliminazioni"])
            conto = self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "conto_corrente", "saldo": "1000"}))["id"]
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "data": oggi().isoformat(),
                                                   "importo": "200,25", "descrizione": "Spesa", "categoria": "Casa"}))
            prima = self.ok(c.get("/api/movimenti"))["movimenti"]
            spesa = next(m for m in prima if m["tipo"] == "uscita")

            chiave = self.elimina(c, f"/api/movimenti/{spesa['id']}")
            self.assertEqual(self.ok(c.get("/api/panoramica"))["totale"], 1000)
            self.assertEqual(self.ok(c.post(f"/api/annulla/{chiave}", json={}))["tabella"], "movimenti")
            self.assertEqual(self.ok(c.get("/api/movimenti"))["movimenti"], prima)     # stesso id, stessi campi
            self.assertEqual(self.ok(c.get("/api/panoramica"))["totale"], 799.75)

            # Una seconda volta non si può: il codice è già stato usato.
            self.rifiutato(c, chiave, "Non si può più annullare")
            self.rifiutato(c, "inesistente", "Non si può più annullare")

    def test_movimento_di_un_conto_eliminato(self):
        with self.client() as c:
            conto = self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "conto_corrente", "saldo": "1000"}))["id"]
            movimento = self.ok(c.get("/api/movimenti"))["movimenti"][0]
            chiave = self.elimina(c, f"/api/movimenti/{movimento['id']}")
            self.ok(c.request("DELETE", f"/api/conti/{conto}", headers=JSON))
            self.rifiutato(c, chiave, "Il conto del movimento è stato eliminato")

    def test_operazione_ripristinata_solo_se_coerente(self):
        with self.client() as c:
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP 2030", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10000", "prezzo": "98"},
                "prezzo_manuale": {"prezzo": "99"}}))["id"]
            vendita = {"strumento_id": sid, "tipo": "vendita", "data": oggi().isoformat(), "quantita": "4000", "prezzo": "99"}
            self.ok(c.post("/api/operazioni", json=vendita))
            op = next(o for o in self.ok(c.get(f"/api/strumenti/{sid}"))["operazioni"] if o["tipo"] == "vendita")

            chiave = self.elimina(c, f"/api/operazioni/{op['id']}")
            self.assertEqual(self.ok(c.get("/api/panoramica"))["posizioni"][0]["quantita"], 10000.0)
            self.ok(c.post(f"/api/annulla/{chiave}", json={}))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["posizioni"][0]["quantita"], 6000.0)

            # Se nel frattempo un'altra vendita ha usato le quote, il ripristino viene rifiutato senza lasciare tracce.
            chiave = self.elimina(c, f"/api/operazioni/{op['id']}")
            self.ok(c.post("/api/operazioni", json={**vendita, "quantita": "8000"}))
            self.assertEqual(c.post(f"/api/annulla/{chiave}", json={}).status_code, 422)
            self.assertEqual(len(self.ok(c.get(f"/api/strumenti/{sid}"))["operazioni"]), 2)

    def test_prezzo_manuale(self):
        with self.client() as c:
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP 2030", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "100", "prezzo": "98"},
                "prezzo_manuale": {"prezzo": "99"}}))["id"]
            prezzo = self.ok(c.get(f"/api/strumenti/{sid}"))["prezzi_manuali"][0]
            chiave = self.elimina(c, f"/api/prezzi-manuali/{prezzo['id']}")
            self.ok(c.post(f"/api/annulla/{chiave}", json={}))
            self.assertEqual(self.ok(c.get(f"/api/strumenti/{sid}"))["prezzi_manuali"], [prezzo])

            # Prezzo eliminato e poi reinserito per lo stesso giorno: non si può rimettere il vecchio.
            chiave = self.elimina(c, f"/api/prezzi-manuali/{prezzo['id']}")
            self.ok(c.post(f"/api/strumenti/{sid}/prezzi", json={"prezzo": "101", "data": prezzo["data"]}))
            self.rifiutato(c, chiave, "dato uguale")


if __name__ == "__main__":
    unittest.main()
