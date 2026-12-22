"""Test di rischio e confronto della parte investita (app/contabilita/rischio.py)."""
import math
from datetime import date, timedelta
from decimal import Decimal

from app import db
from app.contabilita import motore, rischio, struttura

from .test_motore import BaseDb


class TestRischio(BaseDb):
    def prepara(self, con, prezzi_a, prezzi_b=None, *, giorni=30):
        """Comparto con cassa, acquisto di 10 «A» a 100 il primo giorno; prezzi giornalieri di A (e B)."""
        self.cassa = self.conto(con, "Banca")
        self.cid = self.comparto(con, "Broker", self.cassa)
        self.a = self.strumento(con, "A")
        self.b = self.strumento(con, "B")
        self.movimento(con, self.cassa, "2026-01-01", "5000", natura="versamento")
        inizio = date(2026, 1, 1)
        for i in range(giorni):
            g = (inizio + timedelta(days=i)).isoformat()
            self.prezzo(con, self.a, g, str(prezzi_a(i)))
            self.prezzo(con, self.b, g, str((prezzi_b or (lambda i: 50))(i)))
        self.operazione(con, self.a, "acquisto", "2026-01-01", "10", "100", self.cid, cassa=self.cassa)
        return motore.Archivio(con, oggi=inizio + timedelta(days=giorni - 1))

    def test_calo_massimo_e_recupero(self):
        andamento = [100, 110, 120, 90, 100, 130] + [130] * 24
        with db.apri() as con:
            a = self.prepara(con, lambda i: andamento[i])
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {})
        calo = r["rischio"]["calo_massimo"]
        self.assertAlmostEqual(calo["valore"], -25.0, places=2)        # da 120 a 90
        self.assertEqual((calo["dal"], calo["al"], calo["recuperato_il"]), ("2026-01-03", "2026-01-04", "2026-01-06"))
        self.assertEqual(r["rischio"]["calo_attuale"], 0)
        self.assertTrue(r["rischio"]["storia_breve"])

    def test_la_cassa_non_entra(self):
        """La liquidità non pesa: con il prezzo fermo il rendimento è nullo e il valore investito è 1000."""
        with db.apri() as con:
            a = self.prepara(con, lambda i: 100)
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {})
        self.assertEqual(r["punti"][-1]["investito"], 1000)
        self.assertEqual(r["rischio"]["volatilita"], 0)
        self.assertIsNone(r["rischio"]["calo_massimo"])

    def test_volatilita_solo_giorni_di_borsa(self):
        """Prezzo che sale del 1% ogni giorno di calendario: il lunedì porta i tre giorni del fine settimana."""
        with db.apri() as con:
            a = self.prepara(con, lambda i: round(100 * 1.01 ** i, 6), giorni=40)
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {})
        borsa = rischio._rendimenti_di_borsa(
            [date(2026, 1, 1) + timedelta(days=i) for i in range(40)],
            [1.0] + [1.01] * 39)
        self.assertTrue(all(g.weekday() < 5 for g, _ in borsa))
        self.assertTrue(any(abs(x - (1.01 ** 3 - 1)) < 1e-9 for _, x in borsa))
        self.assertEqual(r["rischio"]["rendimenti_di_borsa"], len(borsa))
        self.assertGreater(r["rischio"]["volatilita"], 0)

    def test_volatilita_assente_con_pochi_giorni(self):
        with db.apri() as con:
            a = self.prepara(con, lambda i: 100 + i, giorni=10)
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {})
        self.assertIsNone(r["rischio"]["volatilita"])

    def test_riferimento_stessi_importi(self):
        """Riferimento 50/50 su A e B: i 1000 € del primo giorno vanno metà e metà, poi corrono coi prezzi."""
        with db.apri() as con:
            a = self.prepara(con, lambda i: 100 if i < 10 else 120, lambda i: 50 if i < 10 else 40)
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {self.a: Decimal(50), self.b: Decimal(50)})
        c = r["confronto"]
        self.assertEqual(c["valore"], 1200)                              # 10 A a 120
        self.assertEqual(c["riferimento"], 1000)                         # 5 A a 120 + 10 B a 40
        self.assertEqual(c["differenza"], 200)
        self.assertAlmostEqual(c["differenza_pct"], 20.0, places=4)

    def test_vendita_toglie_in_proporzione(self):
        with db.apri() as con:
            a = self.prepara(con, lambda i: 100)
            self.operazione(con, self.a, "vendita", "2026-01-05", "4", "100", self.cid, cassa=self.cassa)
            a = motore.Archivio(con, oggi=date(2026, 1, 30))
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {self.a: Decimal(50), self.b: Decimal(50)})
        self.assertEqual(r["confronto"]["riferimento"], 600)
        self.assertEqual(r["confronto"]["differenza"], 0)

    def test_senza_obiettivi_nessun_confronto(self):
        with db.apri() as con:
            a = self.prepara(con, lambda i: 100)
            r = rischio.calcola(a, struttura.perimetro(con, "tutto"), {})
        self.assertIsNone(r["confronto"])
        self.assertTrue(all(p["riferimento"] is None for p in r["punti"]))

    def test_rotta(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with db.apri() as con:
            self.prepara(con, lambda i: 100)
        with TestClient(app, base_url="http://localhost") as c:
            risposta = c.get("/api/v2/rischio?perimetro=tutto")
        self.assertEqual(risposta.status_code, 200)
        self.assertIn("rischio", risposta.json())
