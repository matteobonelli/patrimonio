"""Test del controllo col broker (app/contabilita/quadratura.py)."""
from datetime import date

from app import db
from app.contabilita import motore, quadratura
from app.util import ErroreDati

from .test_motore import BaseDb

OGGI = date(2026, 12, 2)


class TestQuadratura(BaseDb):
    def prepara(self, con):
        cassa = self.conto(con, "Broker")
        a, b = self.comparto(con, "Nucleo", cassa), self.comparto(con, "Satellite", cassa)
        sid = self.strumento(con, "ETF mondo")
        venduto = self.strumento(con, "Venduto")
        self.movimento(con, cassa, "2026-11-01", "5000", natura="versamento")
        self.operazione(con, sid, "acquisto", "2026-11-02", "10.123456", "100", a, cassa=cassa)
        self.operazione(con, sid, "acquisto", "2026-11-03", "2", "100", b, cassa=cassa)
        self.operazione(con, venduto, "acquisto", "2026-11-04", "1", "50", a, cassa=cassa)
        self.operazione(con, venduto, "vendita", "2026-11-05", "1", "60", a, cassa=cassa)
        return cassa, sid, venduto

    def test_stato_somma_i_comparti_e_salta_i_venduti(self):
        with db.apri() as con:
            cassa, sid, _ = self.prepara(con)
            s = quadratura.stato(con, motore.Archivio(con, oggi=OGGI))
            self.assertEqual([(x["id"], x["app"]) for x in s["strumenti"]], [(sid, 12.123456)])
            self.assertAlmostEqual(s["conti"][0]["app"], 3797.66, places=2)   # il centesimo segue i movimenti di cassa
            self.assertIsNone(s["ultimo"])

    def test_tolleranza_sulle_cifre_scritte(self):
        with db.apri() as con:
            cassa, sid, _ = self.prepara(con)
            a = motore.Archivio(con, oggi=OGGI)
            r = quadratura.confronta(con, a, {"strumenti": {str(sid): "12,12"}})
            self.assertTrue(r["righe"][0]["torna"])                     # il broker mostra due decimali
            r = quadratura.confronta(con, a, {"strumenti": {str(sid): "12,12347"}})
            self.assertFalse(r["righe"][0]["torna"])                    # tutte le cifre: controllo stretto
            r = quadratura.confronta(con, a, {"strumenti": {str(sid): "10,123456"}})
            self.assertEqual(r["differenze"], 1)
            self.assertAlmostEqual(r["righe"][0]["differenza"], 2, places=6)

    def test_saldo_e_ultimo_controllo_salvato(self):
        with db.apri() as con:
            cassa, sid, _ = self.prepara(con)
            a = motore.Archivio(con, oggi=OGGI)
            r = quadratura.confronta(con, a, {"strumenti": {str(sid): ""}, "conti": {str(cassa): "3797,66"}})
            self.assertEqual(len(r["righe"]), 1)                        # le righe vuote non si confrontano
            self.assertTrue(r["righe"][0]["torna"])
            ultimo = quadratura.stato(con, a)["ultimo"]
            self.assertEqual((ultimo["giorno"], ultimo["differenze"]), ("2026-12-02", 0))

    def test_errori(self):
        with db.apri() as con:
            cassa, sid, _ = self.prepara(con)
            a = motore.Archivio(con, oggi=OGGI)
            for dati in ({}, {"strumenti": {str(sid): "abc"}}, {"strumenti": {"999": "1"}},
                         {"strumenti": {"x": "1"}}, {"strumenti": {str(sid): "-1"}}):
                with self.assertRaises(ErroreDati, msg=dati):
                    quadratura.confronta(con, a, dati)

    def test_rotte(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with db.apri() as con:
            _, sid, _ = self.prepara(con)
        with TestClient(app, base_url="http://localhost") as c:
            r = c.get("/api/v2/quadratura")
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["strumenti"][0]["id"], sid)
            r = c.post("/api/v2/quadratura", json={"strumenti": {str(sid): "12,123456"}})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["differenze"], 0)
            self.assertEqual(c.post("/api/v2/quadratura", json={}).status_code, 422)
