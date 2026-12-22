"""Test del resoconto dell'anno (app/contabilita/resoconto_anno.py, rotta /api/v2/resoconto-anno)."""
from datetime import date, timedelta

from app import db
from app.contabilita import motore, resoconto_anno, struttura
from app.util import ErroreDati

from .test_motore import BaseDb

OGGI = date(2026, 12, 5)


class TestResocontoAnno(BaseDb):
    def prepara(self, con):
        """Dal 3/10: 5000 € in banca, 10 «A» a 100. Novembre: A a 120, +1000 € il 10, 5 A a 120 con 2 € di commissioni
        il 15, 5 € di interessi il 20."""
        self.cassa = self.conto(con, "Banca")
        self.cid = self.comparto(con, "Broker", self.cassa)
        self.a = self.strumento(con, "A")
        self.movimento(con, self.cassa, "2026-10-03", "5000", natura="versamento")
        giorno = date(2026, 10, 3)
        while giorno <= OGGI:
            self.prezzo(con, self.a, giorno.isoformat(), "100" if giorno.month == 10 else "120")
            giorno += timedelta(days=1)
        self.operazione(con, self.a, "acquisto", "2026-10-03", "10", "100", self.cid, cassa=self.cassa)
        self.movimento(con, self.cassa, "2026-11-10", "1000", natura="versamento")
        self.operazione(con, self.a, "acquisto", "2026-11-15", "5", "120", self.cid, commissioni="2", cassa=self.cassa)
        self.movimento(con, self.cassa, "2026-11-20", "5", natura="interessi")
        return motore.Archivio(con, oggi=OGGI)

    def calcola(self, anno=None):
        with db.apri() as con:
            a = self.prepara(con)
            return resoconto_anno.calcola(con, a, struttura.perimetro(con, "tutto"), anno)

    def test_anno_in_corso_predefinito_e_parziale(self):
        r = self.calcola()
        self.assertEqual(r["anno"], 2026)
        self.assertTrue(r["in_corso"])
        self.assertTrue(r["parziale"])
        self.assertEqual((r["dal"], r["al"], r["dati_dal"]), ("2026-10-03", "2026-12-05", "2026-10-03"))
        self.assertEqual(r["anni"], [2026])

    def test_variazione_e_costi(self):
        r = self.calcola("2026")
        v = r["variazione"]
        self.assertEqual((v["iniziale"], v["finale"], v["versati"]), (0, 6203, 6000))
        self.assertEqual(v["mercato"], 203)              # +200 su A, −2 di commissioni, +5 di interessi
        self.assertAlmostEqual(v["versati"] + v["mercato"], v["differenza"], places=2)
        self.assertEqual(r["costi"], {"redditi": 5, "imposte": 0, "commissioni": 2})
        self.assertEqual((r["operazioni"]["acquisti"], r["operazioni"]["quante"]), (1602, 2))

    def test_una_riga_per_mese(self):
        mesi = self.calcola("2026")["mesi"]
        self.assertEqual([m["mese"] for m in mesi], ["2026-10", "2026-11", "2026-12"])
        self.assertEqual([m["parziale"] for m in mesi], [True, False, True])
        self.assertEqual([m["finale"] for m in mesi], [5000, 6203, 6203])
        self.assertEqual([m["versati"] for m in mesi], [5000, 1000, 0])
        self.assertEqual([m["entrate"] for m in mesi], [5000, 1005, 0])
        self.assertEqual(sum(m["versati"] for m in mesi), 6000)
        self.assertAlmostEqual(sum(m["mercato"] for m in mesi), 203, places=2)

    def test_categorie_dell_anno(self):
        c = self.calcola("2026")["categorie"]
        self.assertEqual((c["entrate"], c["spese"], c["risparmio"]), (6005, 0, 6005))

    def test_strumenti_e_fasce(self):
        r = self.calcola("2026")
        self.assertEqual(r["strumenti"]["migliori"][0]["nome"], "A")
        self.assertEqual(r["fasce"]["investito"], 1800)

    def test_anni_senza_dati_e_futuri(self):
        with db.apri() as con:
            a = self.prepara(con)
            p = struttura.perimetro(con, "tutto")
            self.assertTrue(resoconto_anno.calcola(con, a, p, "2025")["senza_dati"])
            for anno in ("2027", "abc"):
                with self.assertRaises(ErroreDati):
                    resoconto_anno.calcola(con, a, p, anno)

    def test_rotta(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with db.apri() as con:
            self.prepara(con)
        with TestClient(app, base_url="http://localhost") as c:
            ok = c.get("/api/v2/resoconto-anno?perimetro=tutto&anno=2026")
            errore = c.get("/api/v2/resoconto-anno?anno=abc")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["anno"], 2026)
        self.assertEqual(errore.status_code, 422)
