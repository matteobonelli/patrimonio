"""Cartella degli estratti: l'app trova da sola gli estratti nuovi scaricati in una cartella (di solito Download)."""
import base64
import os
import shutil
import tempfile
import time
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi
from tests.portafoglio.test_estratti import INTESTAZIONE, riga_tr, xlsx_bancademo

JSON = {"Content-Type": "application/json"}


class TestCartellaEstratti(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.download = Path(self.cartella.name) / "Download"
        self.download.mkdir()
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

    def csv_tr(self, ident="i1", importo="7.00"):
        quando = f"{oggi().isoformat()}T12:00:00Z"
        return (INTESTAZIONE + riga_tr(quando, "CASH", "INTEREST_PAYMENT", "", "", "", "", "", importo, "", "", ident)).encode()

    def test_senza_cartella_non_trova_nulla(self):
        with TestClient(self.app, base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
            esito = self.ok(c.get("/api/estratti/cartella"))
            self.assertIsNone(esito["cartella"])
            self.assertEqual(esito["file"], [])
            self.assertEqual(c.post("/api/estratti/cartella/file", json={"nome": "a.csv"}, headers=JSON).status_code, 422)

    def test_trova_solo_gli_estratti_con_qualcosa_di_nuovo(self):
        d = oggi().strftime("%d/%m/%Y")
        (self.download / "transazioni.csv").write_bytes(self.csv_tr())
        (self.download / "Ultime transazioni.xlsx").write_bytes(xlsx_bancademo([(d, d, "Caffe", -10, 990.0)]))
        (self.download / "altro.csv").write_text("a;b\n1;2\n", encoding="utf-8")         # un CSV qualsiasi
        (self.download / "foglio.xlsx").write_bytes(b"PK non un xlsx")                    # un file rotto
        (self.download / "nota.txt").write_text("ciao", encoding="utf-8")
        vecchio = self.download / "vecchio.csv"                                            # troppo vecchio
        vecchio.write_bytes(self.csv_tr("v1"))
        prima = time.time() - 60 * 86400
        os.utime(vecchio, (prima, prima))
        with TestClient(self.app, base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "100"}))
            self.ok(c.post("/api/conti", json={"nome": "BancaDemo", "tipo": "conto_corrente", "saldo": "1000"}))
            esito = self.ok(c.put("/api/estratti/cartella", json={"cartella": str(self.download)}, headers=JSON))
            self.assertEqual(esito["cartella"], str(self.download))
            per_nome = {f["nome"]: f for f in esito["file"]}
            self.assertEqual(set(per_nome), {"transazioni.csv", "Ultime transazioni.xlsx"})
            self.assertEqual(per_nome["transazioni.csv"]["banca"], "Broker Demo")
            self.assertEqual(per_nome["transazioni.csv"]["conto"], "Broker Demo")
            self.assertEqual(per_nome["transazioni.csv"]["novita"]["movimenti"], 1)
            self.assertEqual(per_nome["Ultime transazioni.xlsx"]["conto"], "BancaDemo")

            # il contenuto va nell'anteprima e nell'importazione di sempre
            f = self.ok(c.post("/api/estratti/cartella/file", json={"nome": "transazioni.csv"}, headers=JSON))
            self.assertEqual(base64.b64decode(f["contenuto"]), self.csv_tr())
            self.ok(c.post("/api/estratti/importa", json={"contenuto": f["contenuto"], "conferma": True}, headers=JSON))
            # importato, non si propone più
            nomi = [x["nome"] for x in self.ok(c.get("/api/estratti/cartella"))["file"]]
            self.assertEqual(nomi, ["Ultime transazioni.xlsx"])

            # «Ignora» lo nasconde; se il file cambia torna
            esito = self.ok(c.post("/api/estratti/cartella/ignora", json={"nome": "Ultime transazioni.xlsx"}, headers=JSON))
            self.assertEqual(esito["file"], [])
            (self.download / "Ultime transazioni.xlsx").write_bytes(xlsx_bancademo([(d, d, "Caffe", -10, 990.0), (d, d, "Pane", -5, 985.0)]))
            dopo = time.time() + 5
            os.utime(self.download / "Ultime transazioni.xlsx", (dopo, dopo))
            nomi = [x["nome"] for x in self.ok(c.get("/api/estratti/cartella"))["file"]]
            self.assertEqual(nomi, ["Ultime transazioni.xlsx"])

    def test_nomi_e_cartelle_non_validi(self):
        (Path(self.cartella.name) / "fuori.csv").write_bytes(self.csv_tr())
        with TestClient(self.app, base_url="http://localhost", client=("127.0.0.1", 50000)) as c:
            self.assertEqual(c.put("/api/estratti/cartella", json={"cartella": "relativa"}, headers=JSON).status_code, 422)
            self.assertEqual(c.put("/api/estratti/cartella", json={"cartella": str(self.download / "manca")}, headers=JSON).status_code, 422)
            self.ok(c.put("/api/estratti/cartella", json={"cartella": str(self.download)}, headers=JSON))
            for nome in ("../fuori.csv", "..\\fuori.csv", str(Path(self.cartella.name) / "fuori.csv"), "nota.txt", ""):
                r = c.post("/api/estratti/cartella/file", json={"nome": nome}, headers=JSON)
                self.assertEqual(r.status_code, 422, nome)
            (self.download / "altro.csv").write_text("a;b\n", encoding="utf-8")
            self.assertEqual(c.post("/api/estratti/cartella/file", json={"nome": "altro.csv"}, headers=JSON).status_code, 422)
            # la cartella sparisce: lo dice invece di sbagliare
            shutil.rmtree(self.download)
            esito = self.ok(c.get("/api/estratti/cartella"))
            self.assertTrue(esito["errore"])
            # vuota = smette di guardare
            esito = self.ok(c.put("/api/estratti/cartella", json={"cartella": ""}, headers=JSON))
            self.assertIsNone(esito["cartella"])


if __name__ == "__main__":
    unittest.main()
