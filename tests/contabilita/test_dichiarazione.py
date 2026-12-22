"""Test del promemoria per la dichiarazione dei redditi (app/contabilita/dichiarazione.py, rotte /api/v2/dichiarazione)."""
from datetime import date

from app import db
from app.contabilita import dichiarazione
from app.util import ErroreDati

from .test_motore import BaseDb


class TestDichiarazione(BaseDb):
    def test_anno_e_stagione(self):
        with db.apri() as con:
            r = dichiarazione.calcola(con, date(2027, 3, 31))
            self.assertEqual((r["anno"], r["da_fare"], r["fatte"], r["totale"]), (2026, False, 0, 3))
            self.assertTrue(dichiarazione.calcola(con, date(2027, 4, 1))["da_fare"])
            self.assertTrue(dichiarazione.calcola(con, date(2027, 10, 31))["da_fare"])
            r = dichiarazione.calcola(con, date(2027, 11, 1))          # da novembre si prepara l'anno in corso
            self.assertEqual((r["anno"], r["da_fare"]), (2027, False))
            self.assertEqual(dichiarazione.calcola(con, date(2026, 12, 2))["anno"], 2026)

    def test_segna_tutte_toglie_la_riga(self):
        giorno = date(2027, 5, 10)
        with db.apri() as con:
            for v in ("resoconto", "rw", "conto_vecchio"):
                dichiarazione.segna(con, giorno, v)
            r = dichiarazione.calcola(con, giorno)
            self.assertEqual(r["fatte"], 3)
            self.assertFalse(r["da_fare"])
            dichiarazione.segna(con, giorno, "rw", False)
            r = dichiarazione.calcola(con, giorno)
            self.assertTrue(r["da_fare"])
            self.assertFalse({v["id"]: v for v in r["voci"]}["rw"]["fatto"])
            # l'anno dopo si riparte da zero
            self.assertEqual(dichiarazione.calcola(con, date(2028, 5, 10))["fatte"], 0)
            with self.assertRaises(ErroreDati):
                dichiarazione.segna(con, giorno, "inventata")

    def test_rotte(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app, base_url="http://localhost") as c:
            r = c.get("/api/v2/dichiarazione")
            self.assertEqual(r.status_code, 200, r.text)
            r = c.post("/api/v2/dichiarazione/segna", json={"voce": "resoconto"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue({v["id"]: v for v in r.json()["voci"]}["resoconto"]["fatto"])
            self.assertEqual(c.post("/api/v2/dichiarazione/segna", json={"voce": "x"}).status_code, 422)
