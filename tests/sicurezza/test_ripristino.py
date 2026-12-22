"""Ripristino dall'app: da una copia automatica o da un file .db, salvando sempre lo stato attuale."""
import base64
import sqlite3
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.sicurezza import accesso, cestino, copie
from app.config import cfg
from app.util import oggi

JSON = {"Content-Type": "application/json"}


class TestRipristino(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        accesso.azzera_tentativi()
        from app.main import app
        self.app = app

    def tearDown(self):
        cfg.rete_locale = False
        self.cartella.cleanup()

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def errore(self, risposta, parola):
        self.assertEqual(risposta.status_code, 422, risposta.text)
        self.assertIn(parola, risposta.json()["errore"])

    def computer(self):
        return TestClient(self.app, base_url="http://localhost", client=("127.0.0.1", 50000))

    def conti(self, c):
        return sorted(x["nome"] for x in self.ok(c.get("/api/panoramica"))["conti"])

    def test_ripristino_da_una_copia_e_ritorno_indietro(self):
        with self.computer() as c:
            self.ok(c.post("/api/conti", json={"nome": "Primo", "tipo": "conto_corrente", "saldo": "100"}))
            for vecchia in copie.automatiche():          # la copia di inizio giornata è stata fatta all'avvio, a database vuoto
                vecchia.unlink()
            copia = copie.copia_del_giorno()
            self.assertIsNotNone(copia)
            self.ok(c.post("/api/conti", json={"nome": "Secondo", "tipo": "conto_corrente"}))
            self.assertEqual(self.conti(c), ["Primo", "Secondo"])
            nomi = [x["nome"] for x in self.ok(c.get("/api/copie"))["copie"]]
            self.assertEqual(nomi, [copia.name])

            anteprima = self.ok(c.post("/api/ripristino/anteprima", json={"nome": copia.name}))
            self.assertEqual((anteprima["copia"]["conti"], anteprima["attuale"]["conti"]), (1, 2))
            self.assertEqual(self.conti(c), ["Primo", "Secondo"])                # l'anteprima non cambia nulla

            self.errore(c.post("/api/ripristino", json={"nome": copia.name}), "conferma")
            esito = self.ok(c.post("/api/ripristino", json={"nome": copia.name, "conferma": True}))
            self.assertEqual(self.conti(c), ["Primo"])
            prima = esito["salvataggio"]
            self.assertIn("prima-del-ripristino", prima)
            elenco = {x["nome"]: x["tipo"] for x in self.ok(c.get("/api/copie"))["copie"]}
            self.assertEqual(elenco[prima], "prima_ripristino")

            # Si torna indietro ripristinando la copia fatta prima del ripristino.
            self.ok(c.post("/api/ripristino", json={"nome": prima, "conferma": True}))
            self.assertEqual(self.conti(c), ["Primo", "Secondo"])

    def test_ripristino_da_un_file_caricato(self):
        with self.computer() as c:
            self.ok(c.post("/api/conti", json={"nome": "Dal file", "tipo": "contanti"}))
            scaricato = c.get("/api/backup").content
            self.ok(c.post("/api/conti", json={"nome": "Nuovo", "tipo": "contanti"}))
            contenuto = base64.b64encode(scaricato).decode()
            self.ok(c.post("/api/ripristino", json={"contenuto": contenuto, "conferma": True}))
            self.assertEqual(self.conti(c), ["Dal file"])

    def test_file_non_validi_non_toccano_i_dati(self):
        with self.computer() as c:
            self.ok(c.post("/api/conti", json={"nome": "Resta", "tipo": "contanti"}))
            testo = base64.b64encode(b"non sono un database").decode()
            self.errore(c.post("/api/ripristino", json={"contenuto": testo, "conferma": True}), "database")
            altro = Path(self.cartella.name) / "altro.db"
            con = sqlite3.connect(altro)
            con.execute("CREATE TABLE cose (a)")
            con.commit()
            con.close()
            self.errore(c.post("/api/ripristino", json={"contenuto": base64.b64encode(altro.read_bytes()).decode(),
                                                       "conferma": True}), "non sembra")
            futuro = Path(self.cartella.name) / "futuro.db"
            futuro.write_bytes(c.get("/api/backup").content)
            con = sqlite3.connect(futuro)
            con.execute(f"PRAGMA user_version = {len(db.MIGRAZIONI) + 1}")
            con.close()
            self.errore(c.post("/api/ripristino", json={"contenuto": base64.b64encode(futuro.read_bytes()).decode(),
                                                       "conferma": True}), "più recente")
            self.errore(c.post("/api/ripristino", json={"nome": "../prova.db", "conferma": True}), "non trovata")
            self.errore(c.post("/api/ripristino", json={"conferma": True}), "Scegli")
            self.assertEqual(self.conti(c), ["Resta"])
            self.assertEqual([x["tipo"] for x in copie.elenco()], ["giornaliera"])      # nessun salvataggio «prima del ripristino»

    def test_solo_dal_computer(self):
        cfg.rete_locale = True
        with self.computer() as pc:
            pc.put("/api/password", json={"password": "abcdefgh1", "conferma": "abcdefgh1"})
        with TestClient(self.app, base_url="http://localhost", client=("192.168.1.50", 50000)) as tel:
            self.ok(tel.post("/api/accesso", json={"password": "abcdefgh1"}))
            r = tel.post("/api/ripristino", json={"nome": "x.db", "conferma": True})
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "solo_computer"))
            r = tel.post("/api/ripristino/anteprima", json={"nome": "x.db"})
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "solo_computer"))


if __name__ == "__main__":
    unittest.main()
