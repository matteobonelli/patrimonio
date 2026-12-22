"""Password dell'accesso dalla rete locale: chiesta solo fuori dal computer dell'app."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import accesso, cestino
from app.config import cfg

JSON = {"Content-Type": "application/json"}


class TestAccesso(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = True
        cestino.svuota()
        accesso.azzera_tentativi()
        from app.main import app
        self.app = app

    def tearDown(self):
        cfg.rete_locale = False
        self.cartella.cleanup()

    def computer(self):
        return TestClient(self.app, base_url="http://localhost", client=("127.0.0.1", 50000))

    def telefono(self):
        return TestClient(self.app, base_url="http://localhost", client=("192.168.1.50", 50000))

    def test_senza_password_tutto_come_prima(self):
        with self.telefono() as t:
            self.assertEqual(t.get("/api/panoramica").status_code, 200)
            self.assertEqual(t.get("/api/accesso").json()["richiesta"], False)

    def test_password_dal_computer_e_accesso_dal_telefono(self):
        with self.computer() as pc, self.telefono() as tel:
            for corpo, parola in (({"password": "corta", "conferma": "corta"}, "almeno"),
                                  ({"password": "abcdefgh1", "conferma": "diversa123"}, "coincidono")):
                r = pc.put("/api/password", json=corpo)
                self.assertEqual(r.status_code, 422)
                self.assertIn(parola, r.json()["errore"])
            self.assertEqual(pc.put("/api/password", json={"password": "abcdefgh1", "conferma": "abcdefgh1"}).status_code, 200)
            self.assertTrue(pc.get("/api/panoramica").json()["password_impostata"])
            self.assertEqual(pc.get("/api/accesso").json()["richiesta"], False)        # dal computer non serve mai

            r = tel.get("/api/panoramica")
            self.assertEqual((r.status_code, r.json()["codice"]), (401, "accesso"))
            self.assertEqual(tel.get("/api/movimenti").status_code, 401)
            self.assertEqual(tel.get("/api/accesso").json(), {"richiesta": True, "autenticato": False, "dal_computer": False})

            r = tel.post("/api/accesso", json={"password": "sbagliata"})
            self.assertEqual(r.status_code, 422)
            self.assertIn("errata", r.json()["errore"])
            self.assertEqual(tel.get("/api/panoramica").status_code, 401)

            r = tel.post("/api/accesso", json={"password": "abcdefgh1"})
            self.assertEqual(r.status_code, 200)
            self.assertIn("httponly", r.headers["set-cookie"].lower())
            self.assertEqual(tel.get("/api/panoramica").status_code, 200)
            # Dal telefono non si cambia la password.
            r = tel.put("/api/password", json={"rimuovi": True})
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "solo_computer"))

            # Cambiare la password fa uscire i telefoni già collegati.
            pc.put("/api/password", json={"password": "nuovissima9", "conferma": "nuovissima9"})
            self.assertEqual(tel.get("/api/panoramica").status_code, 401)
            self.assertEqual(tel.post("/api/accesso", json={"password": "abcdefgh1"}).status_code, 422)
            self.assertEqual(tel.post("/api/accesso", json={"password": "nuovissima9"}).status_code, 200)

            # Togliendola, tutto torna libero.
            pc.put("/api/password", json={"rimuovi": True})
            tel.cookies.clear()
            self.assertEqual(tel.get("/api/panoramica").status_code, 200)

    def test_troppi_tentativi_sbagliati(self):
        with self.computer() as pc, self.telefono() as tel:
            pc.put("/api/password", json={"password": "abcdefgh1", "conferma": "abcdefgh1"})
            for _ in range(accesso.MAX_ERRORI):
                self.assertEqual(tel.post("/api/accesso", json={"password": "no"}).status_code, 422)
            r = tel.post("/api/accesso", json={"password": "abcdefgh1"})              # anche quella giusta aspetta
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "troppi_tentativi"))

    def test_la_password_non_e_salvata_in_chiaro(self):
        with self.computer() as pc:
            pc.put("/api/password", json={"password": "segretissima", "conferma": "segretissima"})
        contenuto = cfg.percorso_db.read_bytes()
        self.assertNotIn(b"segretissima", contenuto)
        self.assertIn(b"pbkdf2$", contenuto)


if __name__ == "__main__":
    unittest.main()
