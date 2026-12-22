"""Test del resoconto mensile (app/contabilita/resoconto.py, rotta /api/v2/resoconto)."""
from datetime import date, timedelta
from decimal import Decimal

from app import db
from app.contabilita import motore, resoconto, struttura
from app.util import ErroreDati

from .test_motore import ORA, BaseDb

OGGI = date(2026, 12, 5)


class TestResoconto(BaseDb):
    def prepara(self, con):
        """Dal 3/10: 5000 € in banca, 10 «A» a 100. Novembre: A a 120, +1000 € il 10, 5 A a 120 il 15, 5 € di interessi il 20."""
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
        self.operazione(con, self.a, "acquisto", "2026-11-15", "5", "120", self.cid, cassa=self.cassa)
        self.movimento(con, self.cassa, "2026-11-20", "5", natura="interessi")
        return motore.Archivio(con, oggi=OGGI)

    def calcola(self, mese=None):
        with db.apri() as con:
            a = self.prepara(con)
            return resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), mese)

    def test_novembre_predefinito(self):
        r = self.calcola()
        self.assertEqual(r["mese"], "2026-11")
        self.assertEqual(r["nome"], "novembre 2026")
        self.assertFalse(r["in_corso"])
        self.assertTrue(r["recente"])
        self.assertIsNone(r["dati_dal"])
        self.assertEqual([m["mese"] for m in r["mesi"]], ["2026-12", "2026-11", "2026-10"])

    def test_variazione_scomposta(self):
        v = self.calcola("2026-11")["variazione"]
        self.assertEqual(v["iniziale"], 5000)                 # 4000 in banca + 10 A a 100
        self.assertEqual(v["finale"], 6205)                   # 4405 in banca + 15 A a 120
        self.assertEqual(v["differenza"], 1205)
        self.assertEqual(v["versati"], 1000)
        self.assertEqual(v["mercato"], 205)
        self.assertEqual(v["redditi"], 5)
        self.assertEqual(v["prezzi"], 200)
        self.assertAlmostEqual(v["versati"] + v["mercato"], v["differenza"], places=2)

    def test_operazioni_conti_strumenti(self):
        r = self.calcola("2026-11")
        self.assertEqual(r["operazioni"]["acquisti"], 600)
        self.assertEqual(len(r["operazioni"]["elenco"]), 1)
        self.assertIsNone(r["operazioni"]["pac"])              # nessun PAC salvato
        self.assertEqual(r["conti"]["entrate"], 1005)          # il regolamento dell'acquisto non conta
        self.assertEqual(r["conti"]["uscite"], 0)
        self.assertEqual(r["conti"]["rettifiche"], 0)
        migliore = r["strumenti"]["migliori"][0]
        self.assertEqual((migliore["nome"], migliore["euro"], migliore["pct"]), ("A", 200, 20.0))
        self.assertEqual(r["strumenti"]["peggiori"], [])

    def test_rettifiche_a_parte(self):
        with db.apri() as con:
            a = self.prepara(con)
            self.movimento(con, self.cassa, "2026-11-25", "-30", tipo="rettifica", natura="rettifica")
            r = resoconto.calcola(con, motore.Archivio(con, oggi=OGGI), struttura.perimetro(con, "tutto"), "2026-11")
        self.assertEqual((r["conti"]["entrate"], r["conti"]["uscite"], r["conti"]["rettifiche"]), (1005, 0, -30))

    def test_fasce_a_fine_mese(self):
        f = self.calcola("2026-11")["fasce"]
        self.assertEqual(f["investito"], 1800)                 # la cassa non conta
        self.assertEqual([(c["classe"], c["pct"]) for c in f["classi"]], [("azioni", 100)])

    def test_affidabilita(self):
        a = self.calcola("2026-11")["affidabilita"]
        self.assertEqual(a["giorni"], 30)
        self.assertEqual((a["stimati"], a["mancanti"]), (0, 0))

    def test_primo_mese_parziale_e_non_recente(self):
        r = self.calcola("2026-10")
        self.assertEqual(r["dati_dal"], "2026-10-03")
        self.assertEqual(r["variazione"]["iniziale"], 0)
        self.assertFalse(r["recente"])
        self.assertIsNone(r["spese"])
        self.assertIsNone(r["da_fare"])

    def test_mese_in_corso(self):
        r = self.calcola("2026-12")
        self.assertTrue(r["in_corso"])
        self.assertEqual(r["al"], "2026-12-05")
        self.assertEqual(r["variazione"]["differenza"], 0)

    def test_prima_dei_dati_e_futuro(self):
        with db.apri() as con:
            a = self.prepara(con)
            p = struttura.perimetro(con, "tutto")
            self.assertTrue(resoconto.calcola(con, a, p, "2026-09")["senza_dati"])
            for sbagliato in ("2027-01", "novembre", "2026-13"):
                with self.assertRaises(ErroreDati):
                    resoconto.calcola(con, a, p, sbagliato)

    def test_pac_e_promemoria(self):
        with db.apri() as con:
            a = self.prepara(con)
            con.execute("INSERT INTO pac_mensili (aggregazione_id, importo) VALUES (0, '500')")
            con.execute("INSERT INTO promemoria (data, titolo, creato_il) VALUES ('2026-12-20', 'Controllo', ?)", (ORA,))
            con.execute("INSERT INTO promemoria (data, titolo, creato_il) VALUES ('2027-02-01', 'Lontano', ?)", (ORA,))
            r = resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), "2026-11")
        self.assertTrue(r["operazioni"]["pac"]["fatto"])
        self.assertEqual([x["titolo"] for x in r["da_fare"]], ["Controllo"])

    def test_ricorrenti_in_da_fare(self):
        with db.apri() as con:
            a = self.prepara(con)
            con.execute("""INSERT INTO ricorrenti (tipo, conto_id, importo, descrizione, giorno, prossima, creato_il)
                           VALUES ('uscita', ?, '500', 'Bonifico PAC', 28, '2026-12-28', ?)""", (self.cassa, ORA))
            r = resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), "2026-11")
        self.assertEqual([(x["titolo"], x["ricorrente"]) for x in r["da_fare"]], [("Bonifico PAC", True)])

    def test_rotta(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with db.apri() as con:
            self.prepara(con)
        with TestClient(app, base_url="http://localhost") as c:
            ok = c.get("/api/v2/resoconto?perimetro=tutto&mese=2026-11")
            errore = c.get("/api/v2/resoconto?mese=abc")
        self.assertEqual(ok.status_code, 200, ok.text)
        self.assertEqual(ok.json()["mese"], "2026-11")
        self.assertEqual(errore.status_code, 422)

    def test_cifre_del_mese_prima(self):
        r = self.calcola("2026-11")
        mp = r["mese_prima"]
        self.assertEqual((mp["mese"], mp["nome"], mp["parziale"]), ("2026-10", "ottobre 2026", True))  # dati dal 3/10
        self.assertEqual(mp["variazione"]["versati"], 5000)
        self.assertEqual(mp["variazione"]["finale"], r["variazione"]["iniziale"])
        self.assertEqual((mp["acquisti"], mp["entrate"], mp["uscite"]), (1000, 5000, 0))

    def test_mese_in_corso_confronta_il_mese_chiuso(self):
        mp = self.calcola("2026-12")["mese_prima"]
        self.assertEqual((mp["mese"], mp["parziale"], mp["acquisti"]), ("2026-11", False, 600))
        self.assertEqual(mp["variazione"]["differenza"], 1205)

    def test_primo_mese_senza_mese_prima(self):
        self.assertIsNone(self.calcola("2026-10")["mese_prima"])
