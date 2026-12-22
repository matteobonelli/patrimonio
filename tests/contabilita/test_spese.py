"""Test delle spese previste (dati v35): calcolo, rotte, effetto sulla liquidità usabile e su «Da fare»."""
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.contabilita import spese
from app.sicurezza import cestino
from app.util import oggi


def spesa(importo="1200", data="2027-06-01", dal="2026-12-01", gia="0"):
    return {"importo": importo, "data": data, "dal": dal, "gia_da_parte": gia}


class TestCalcolo(unittest.TestCase):
    def test_lineare(self):
        s = spesa()
        self.assertEqual(spese.da_parte(s, date(2026, 12, 1)), 0)
        metà = date(2026, 12, 1) + (date(2027, 6, 1) - date(2026, 12, 1)) / 2
        self.assertAlmostEqual(spese.da_parte(s, metà), 600, places=6)
        self.assertEqual(spese.da_parte(s, date(2027, 6, 1)), 1200)
        self.assertEqual(spese.da_parte(s, date(2027, 9, 1)), 1200)

    def test_gia_da_parte(self):
        s = spesa(gia="300")
        self.assertEqual(spese.da_parte(s, date(2026, 12, 1)), 300)
        self.assertEqual(spese.da_parte(s, date(2026, 11, 1)), 300)        # prima dell'inizio: solo quanto c'è già

    def test_al_mese(self):
        s = spesa()
        self.assertAlmostEqual(spese.al_mese(s, date(2026, 12, 1)), 1200 / (182 / spese.GIORNI_MESE), places=6)
        self.assertEqual(spese.al_mese(s, date(2027, 6, 1)), 0)
        self.assertEqual(spese.al_mese(spesa(gia="1200"), date(2026, 12, 1)), 0)

    def test_stato(self):
        s = spesa()
        self.assertEqual(spese.stato(s, date(2027, 1, 1)), "futura")
        self.assertEqual(spese.stato(s, date(2027, 5, 10)), "vicina")
        self.assertEqual(spese.stato(s, date(2027, 6, 1)), "scaduta")


class TestMigrazione35(unittest.TestCase):
    def test_tabella_nuova(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "vecchio.db"
            db.inizializza()
            with db.apri() as con:
                con.execute("DROP TABLE spese_previste")
                con.execute("PRAGMA user_version = 34")
            db.inizializza()
            with db.apri() as con:
                self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], 35)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM spese_previste").fetchone()[0], 0)


class TestApiSpese(unittest.TestCase):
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

    def prepara(self, c):
        self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "2000"}))
        self.ok(c.post("/api/conti", json={"nome": "Banca", "tipo": "conto_corrente", "saldo": "3000"}))
        casse = {k["nome"]: k["id"] for k in self.ok(c.get("/api/v2/struttura"))["casse"]}
        comparto = self.ok(c.post("/api/v2/comparti", json={"nome": "Broker", "cassa_id": casse["Broker"]}))["id"]
        sid = self.ok(c.post("/api/posizioni", json={
            "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Mondo", "valuta": "EUR"},
            "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100", "comparto_id": comparto},
            "prezzo_manuale": {"prezzo": "100"}}))["id"]
        self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}}))
        return casse

    def test_riduce_la_liquidita_usabile(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            casse = self.prepara(c)
            prima = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto"}))
            self.assertEqual(prima["riserva_spese"], 0)
            fra = (oggi() + timedelta(days=90)).isoformat()
            self.ok(c.post("/api/v2/spese-previste", json={"nome": "Vacanze", "importo": "1500", "data": fra,
                                                            "gia_da_parte": "1000", "conto_id": casse["Banca"]}))
            dopo = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto"}))
            self.assertEqual(dopo["riserva_spese"], 1000)
            self.assertAlmostEqual(dopo["liquidita_usabile"], prima["liquidita_usabile"] - 1000, places=2)
            r = self.ok(c.get("/api/v2/spese-previste"))
            self.assertEqual((r["totale_da_parte"], r["scoperti"]), (1000, []))
            self.assertGreater(r["spese"][0]["al_mese"], 0)
            # il comparto Broker non vede la cassa Banca: lì nulla cambia
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "c" + str(self.ok(c.get("/api/v2/struttura"))["comparti"][0]["id"])}))
            self.assertEqual(sim.get("riserva_spese", 0), 0)

    def test_scoperto_e_da_fare(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            casse = self.prepara(c)
            fra = (oggi() + timedelta(days=10)).isoformat()
            self.ok(c.post("/api/v2/spese-previste", json={"nome": "Computer", "importo": "4000", "data": fra,
                                                            "gia_da_parte": "3500", "conto_id": casse["Banca"]}))
            r = self.ok(c.get("/api/v2/spese-previste"))
            self.assertEqual(r["scoperti"][0]["mancano"], 500)
            da_fare = self.ok(c.get("/api/v2/promemoria"))
            self.assertEqual([s["nome"] for s in da_fare["spese_previste"]], ["Computer"])

    def test_fatta_una_volta_e_ogni_anno(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            casse = self.prepara(c)
            fra = oggi() + timedelta(days=20)
            a = self.ok(c.post("/api/v2/spese-previste", json={"nome": "Regalo", "importo": "200", "data": fra.isoformat(),
                                                                "conto_id": casse["Banca"]}))["id"]
            b = self.ok(c.post("/api/v2/spese-previste", json={"nome": "Assicurazione", "importo": "600", "data": fra.isoformat(),
                                                                "conto_id": casse["Banca"], "ripeti": "annuale"}))["id"]
            self.ok(c.post(f"/api/v2/spese-previste/{a}/fatta", json={}))
            r = self.ok(c.post(f"/api/v2/spese-previste/{b}/fatta", json={}))
            self.assertEqual(r["prossima"][:4], str(fra.year + 1))
            elenco = self.ok(c.get("/api/v2/spese-previste"))["spese"]
            self.assertEqual([s["nome"] for s in elenco], ["Assicurazione"])
            self.assertEqual(elenco[0]["gia_da_parte"], 0)
            self.assertEqual([s["nome"] for s in self.ok(c.get("/api/v2/spese-previste/fatte"))["spese"]], ["Regalo"])
            self.assertEqual(c.post(f"/api/v2/spese-previste/{a}/fatta", json={}).status_code, 422)

    def test_modifica_e_controlli(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            casse = self.prepara(c)
            fra = (oggi() + timedelta(days=100)).isoformat()
            base = {"nome": "Auto", "importo": "1000", "data": fra, "conto_id": casse["Banca"]}
            self.assertEqual(c.post("/api/v2/spese-previste", json={**base, "gia_da_parte": "2000"}).status_code, 422)
            self.assertEqual(c.post("/api/v2/spese-previste", json={**base, "data": oggi().isoformat()}).status_code, 422)
            ident = self.ok(c.post("/api/v2/spese-previste", json={**base, "gia_da_parte": "100"}))["id"]
            self.ok(c.put(f"/api/v2/spese-previste/{ident}", json={**base, "nome": "Auto nuova", "gia_da_parte": ""}))
            s = self.ok(c.get("/api/v2/spese-previste"))["spese"][0]
            self.assertEqual((s["nome"], s["gia_da_parte"], s["da_parte"]), ("Auto nuova", 100, 100))
            self.ok(c.request("DELETE", f"/api/v2/spese-previste/{ident}", json={}))
            self.assertEqual(self.ok(c.get("/api/v2/spese-previste"))["spese"], [])
