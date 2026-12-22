"""Test della proiezione del patrimonio (app/contabilita/proiezione.py)."""
from datetime import date

from app import db
from app.contabilita import motore, proiezione, struttura
from app.util import ErroreDati

from .test_motore import BaseDb

OGGI = date(2026, 12, 2)
TASSI = {"prudente": 0.0, "medio": 6.0, "favorevole": 12.0}


class TestCalcolo(BaseDb):
    def test_senza_rendimento_somma_i_versamenti(self):
        r = proiezione.calcola(1000, 0, 0, 100, TASSI, 0, OGGI)
        prudente = r["scenari"][0]
        self.assertAlmostEqual(prudente["punti"][1]["nominale"], 1000 + 1200, places=6)
        self.assertAlmostEqual(prudente["orizzonti"][0]["versato"], 1000 + 100 * 60, places=6)
        self.assertAlmostEqual(prudente["orizzonti"][0]["rendimento"], 0, places=6)

    def test_interesse_composto_annuo(self):
        r = proiezione.calcola(1000, 0, 0, 0, TASSI, 0, OGGI)
        self.assertAlmostEqual(r["scenari"][1]["punti"][10]["nominale"], 1000 * 1.06 ** 10, places=6)

    def test_euro_di_oggi_e_liquidita(self):
        r = proiezione.calcola(0, 1000, 2, 0, TASSI, 2, OGGI)
        p = r["scenari"][0]["punti"][5]
        self.assertAlmostEqual(p["nominale"], 1000 * 1.02 ** 5, places=6)
        self.assertAlmostEqual(p["reale"], 1000, places=6)               # cresce quanto l'inflazione

    def test_mese_dell_obiettivo(self):
        r = proiezione.calcola(0, 0, 0, 100, TASSI, 0, OGGI, obiettivo=1000)
        self.assertEqual(r["scenari"][0]["obiettivo"], {"nominale": "2027-10", "reale": "2027-10"})   # 10 mesi
        r = proiezione.calcola(0, 0, 0, 100, TASSI, 0, OGGI, obiettivo=10 ** 9)
        self.assertIsNone(r["scenari"][0]["obiettivo"]["nominale"])

    def test_impostazioni(self):
        with db.apri() as con:
            self.assertEqual(float(proiezione.leggi_impostazioni(con)["proiezione_medio_pct"]), 4.5)
            proiezione.salva_impostazioni(con, {"proiezione_medio_pct": "5,5", "sconosciuta": "1"})
            self.assertEqual(float(proiezione.leggi_impostazioni(con)["proiezione_medio_pct"]), 5.5)
            with self.assertRaises(ErroreDati):
                proiezione.salva_impostazioni(con, {"proiezione_favorevole_pct": "45"})

    def test_perimetro_con_pac_e_tasso_netto(self):
        with db.apri() as con:
            cassa = self.conto(con, "Banca")
            con.execute("UPDATE conti SET tasso = '2' WHERE id = ?", (cassa,))
            cid = self.comparto(con, "Broker", cassa)
            sid = self.strumento(con)
            self.movimento(con, cassa, "2026-11-01", "3000", natura="versamento")
            self.prezzo(con, sid, "2026-11-01", "100")
            self.operazione(con, sid, "acquisto", "2026-11-01", "10", "100", cid, cassa=cassa)
            a = motore.Archivio(con, oggi=OGGI)
            p = struttura.perimetro(con, "tutto")
            r = proiezione.per_perimetro(a, p, proiezione.leggi_impostazioni(con), proiezione.Decimal(300))
            self.assertEqual((r["investito"], r["liquidita"], r["versamento"]), (1000, 2000, 300))
            self.assertAlmostEqual(r["tasso_liquidita"], 1.48, places=4)  # 2% lordo meno il 26%
            r = proiezione.per_perimetro(a, p, proiezione.leggi_impostazioni(con), proiezione.Decimal(300), "0")
            self.assertEqual(r["versamento"], 0)

    def test_peso_dei_costi(self):
        r = proiezione.calcola(1000, 0, 0, 0, TASSI, 0, OGGI, costo_pct=1.0)
        medio = r["scenari"][1]["orizzonti"][1]                         # 10 anni
        self.assertAlmostEqual(medio["costi_nominale"], 1000 * (1.07 ** 10 - 1.06 ** 10), places=6)
        senza = proiezione.calcola(1000, 0, 0, 0, TASSI, 0, OGGI)
        self.assertEqual(senza["scenari"][1]["orizzonti"][1]["costi_nominale"], 0)

    def test_costi_correnti(self):
        with db.apri() as con:
            cassa = self.conto(con, "Banca")
            cid = self.comparto(con, "Broker", cassa)
            etf = self.strumento(con, "ETF", ter="0,2")
            senza_ter = self.strumento(con, "ETF senza TER")
            azione = self.strumento(con, "Azione", classe="azione")
            for sid in (etf, senza_ter, azione):
                self.prezzo(con, sid, "2026-11-01", "100")
            self.operazione(con, etf, "acquisto", "2026-11-01", "60", "100", cid)
            self.operazione(con, senza_ter, "acquisto", "2026-11-01", "20", "100", cid)
            self.operazione(con, azione, "acquisto", "2026-11-01", "20", "100", cid)
            c = proiezione.costi_correnti(motore.Archivio(con, oggi=OGGI), struttura.perimetro(con, "tutto"))
        self.assertEqual((c["base"], c["ter"], c["bollo"]), (10000, 12, 20))   # TER solo sull'ETF, bollo su tutto
        self.assertAlmostEqual(c["pct"], 0.32, places=6)
        self.assertEqual(c["ter_mancanti"], ["ETF senza TER"])

    def test_rotte(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with TestClient(app, base_url="http://localhost") as c:
            self.assertEqual(c.get("/api/v2/proiezione?perimetro=tutto&obiettivo=50000").status_code, 200)
            r = c.post("/api/v2/proiezione/impostazioni", json={"proiezione_prudente_pct": "1"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["proiezione_prudente_pct"], 1.0)
            self.assertEqual(c.post("/api/v2/proiezione/impostazioni", json={"proiezione_prudente_pct": "abc"}).status_code, 422)
