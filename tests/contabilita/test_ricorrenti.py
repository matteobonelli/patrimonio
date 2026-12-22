"""Test dei movimenti che si ripetono ogni mese (dati versione 33): scadenze, «Registra», «Salta» e carta «Da fare»."""
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.api.ricorrenti import nel_mese_dopo
from app.config import cfg
from app.sicurezza import cestino
from app.util import oggi


class TestMeseDopo(unittest.TestCase):
    def test_nel_mese_dopo(self):
        self.assertEqual(nel_mese_dopo(date(2026, 11, 28), 28), date(2026, 12, 28))
        self.assertEqual(nel_mese_dopo(date(2026, 12, 28), 28), date(2027, 1, 28))
        # il 31 passa a fine febbraio e poi torna al 31
        self.assertEqual(nel_mese_dopo(date(2027, 1, 31), 31), date(2027, 2, 28))
        self.assertEqual(nel_mese_dopo(date(2027, 2, 28), 31), date(2027, 3, 31))


class TestApiRicorrenti(unittest.TestCase):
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

    def test_bonifico_ricorrente(self):
        o = oggi()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.assertEqual(self.ok(c.get("/api/v2/ricorrenti"))["ricorrenti"], [])
            bancademo = self.ok(c.post("/api/conti", json={"nome": "BancaDemo", "tipo": "conto_corrente", "saldo": "3000"}))["id"]
            tr = self.ok(c.post("/api/conti", json={"nome": "il broker", "tipo": "conto_corrente", "saldo": "0"}))["id"]
            nuovo = {"tipo": "trasferimento", "conto_id": bancademo, "a_conto_id": tr, "importo": "500",
                     "descrizione": "Bonifico PAC", "prossima": o.isoformat()}
            ident = self.ok(c.post("/api/v2/ricorrenti", json=nuovo))["id"]

            # compare nella carta «Da fare» come scaduto, con i nomi dei conti
            r = self.ok(c.get("/api/v2/promemoria"))["ricorrenti"]
            self.assertEqual(len(r), 1)
            self.assertEqual((r[0]["conto"], r[0]["a_conto"], r[0]["importo"], r[0]["stato"], r[0]["giorno"]),
                             ("BancaDemo", "il broker", 500.0, "scaduto", o.day))

            # «Registra» con importo corretto: due lati legati, saldi spostati, scadenza al mese dopo
            fatto = self.ok(c.post(f"/api/v2/ricorrenti/{ident}/registra", json={"data": o.isoformat(), "importo": "450"}))
            self.assertEqual(fatto["prossima"], nel_mese_dopo(o, o.day).isoformat())
            self.assertEqual((self.saldo(c, bancademo), self.saldo(c, tr)), (2550.0, 450.0))
            lati = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "trasferimento"]
            self.assertEqual(len({m["gruppo"] for m in lati}), 1)
            self.assertEqual(sorted(m["controparte"] for m in lati), ["BancaDemo", "il broker"])
            # l'importo salvato resta quello indicativo
            self.assertEqual(self.ok(c.get("/api/v2/ricorrenti"))["ricorrenti"][0]["importo"], 500.0)

            # «Salta»: nessun movimento, un mese più avanti
            prima = len(self.ok(c.get("/api/movimenti"))["movimenti"])
            saltato = self.ok(c.post(f"/api/v2/ricorrenti/{ident}/salta", json={}))
            self.assertEqual(saltato["prossima"], nel_mese_dopo(date.fromisoformat(fatto["prossima"]), o.day).isoformat())
            self.assertEqual(len(self.ok(c.get("/api/movimenti"))["movimenti"]), prima)

            # entrata semplice, modifica ed errori
            self.ok(c.put(f"/api/v2/ricorrenti/{ident}", json={**nuovo, "tipo": "entrata", "a_conto_id": None,
                                                                "descrizione": "Interessi"}))
            self.ok(c.post(f"/api/v2/ricorrenti/{ident}/registra", json={"data": o.isoformat()}))
            self.assertEqual(self.saldo(c, bancademo), 3050.0)
            self.assertEqual(c.post("/api/v2/ricorrenti", json={**nuovo, "a_conto_id": bancademo}).status_code, 422)
            self.assertEqual(c.post("/api/v2/ricorrenti", json={**nuovo, "importo": "0"}).status_code, 422)
            self.assertEqual(c.post("/api/v2/ricorrenti", json={**nuovo, "descrizione": ""}).status_code, 422)
            futuro = (o + timedelta(days=3)).isoformat()
            self.assertEqual(c.post(f"/api/v2/ricorrenti/{ident}/registra", json={"data": futuro}).status_code, 422)

            # togliere la ripetizione lascia i movimenti già registrati
            self.ok(c.delete(f"/api/v2/ricorrenti/{ident}", headers={"Content-Type": "application/json"}))
            self.assertEqual(self.ok(c.get("/api/v2/ricorrenti"))["ricorrenti"], [])
            self.assertEqual(self.saldo(c, bancademo), 3050.0)
