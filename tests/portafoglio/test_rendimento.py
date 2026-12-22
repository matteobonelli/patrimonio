"""Test del rendimento delle posizioni (XIRR, confronto con il benchmark, netto se vendessi oggi)."""
import asyncio
import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace
from decimal import Decimal
from pathlib import Path

from app import db
from app.portafoglio import rendimento
from app.config import cfg


class TestXirr(unittest.TestCase):
    def test_un_anno_al_dieci_per_cento(self):
        t = rendimento.xirr([(date(2025, 1, 1), -1000.0), (date(2026, 1, 1), 1100.0)])
        self.assertAlmostEqual(t, 0.10, places=4)

    def test_due_versamenti(self):
        # 1000 all'inizio, 1000 dopo sei mesi, 2200 dopo un anno: più del 10% annuo perché il secondo versamento lavora meno.
        t = rendimento.xirr([(date(2025, 1, 1), -1000.0), (date(2025, 7, 2), -1000.0), (date(2026, 1, 1), 2200.0)])
        self.assertGreater(t, 0.10)
        self.assertLess(t, 0.25)

    def test_perdita_e_casi_impossibili(self):
        self.assertAlmostEqual(rendimento.xirr([(date(2025, 1, 1), -100.0), (date(2026, 1, 1), 80.0)]), -0.20, places=4)
        self.assertIsNone(rendimento.xirr([(date(2025, 1, 1), -100.0)]))          # nessun rientro
        self.assertIsNone(rendimento.xirr([(date(2025, 1, 1), 100.0), (date(2026, 1, 1), 50.0)]))


class TestPrezzoFinaleDelBenchmark(unittest.TestCase):
    """Se Yahoo non ha ancora la chiusura dell'ultima seduta, il benchmark finisce con l'ultimo prezzo (non con la chiusura vecchia)."""

    def chiedi(self, chiusure, ultimo):
        from app.aggiornamenti.mercato.cambi import CambiMercato
        from app.fornitori import Quotazione

        class Yahoo:
            attivo = True

            async def chiusure(self, simbolo, dal, al):
                return dict(chiusure)

            async def dettagli(self, simbolo):
                return SimpleNamespace(quotazione=Quotazione(prezzo=Decimal(ultimo[1]), ora=ultimo[0]))

        finto = SimpleNamespace(yahoo=Yahoo(), _benchmark=None)
        return asyncio.run(CambiMercato.prezzi_benchmark(finto, date(2026, 10, 12)))[0]

    def test_aggiunge_il_prezzo_se_manca_la_chiusura_piu_recente(self):
        from app.util import oggi
        giorno = datetime.combine(oggi(), datetime.min.time(), timezone.utc)
        ieri = (oggi() - timedelta(days=1)).isoformat()
        prezzi = self.chiedi({ieri: Decimal("164.86")}, (giorno, "159.62"))
        self.assertEqual(prezzi[oggi().isoformat()], Decimal("159.62"))
        self.assertEqual(prezzi[ieri], Decimal("164.86"))

    def test_non_tocca_una_chiusura_gia_presente(self):
        from app.util import oggi
        giorno = datetime.combine(oggi(), datetime.min.time(), timezone.utc)
        prezzi = self.chiedi({oggi().isoformat(): Decimal("159.34")}, (giorno, "159.62"))
        self.assertEqual(prezzi[oggi().isoformat()], Decimal("159.34"))


class TestBenchmark(unittest.TestCase):
    PREZZI = {"2026-01-02": Decimal("100"), "2026-01-05": Decimal("110"), "2026-02-02": Decimal("121")}

    def test_stessi_importi_nel_benchmark(self):
        # 1000 il 2/1 (10 quote a 100) e 1100 il 5/1 (10 quote a 110): 20 quote × 121 = 2420 su 2100 investiti.
        flussi = [(date(2026, 1, 2), 1000.0), (date(2026, 1, 5), 1100.0)]
        r = rendimento.replica_benchmark(flussi, self.PREZZI, date(2026, 2, 3))
        self.assertAlmostEqual(r["valore"], 2420.0)
        self.assertAlmostEqual(r["guadagno"], 320.0)

    def test_il_fine_settimana_vale_l_ultima_chiusura(self):
        r = rendimento.replica_benchmark([(date(2026, 1, 4), 1100.0)], self.PREZZI, date(2026, 2, 2))   # domenica → prezzo del 2/1
        self.assertAlmostEqual(r["valore"], 1100 / 100 * 121)

    def test_prezzi_mancanti(self):
        self.assertIsNone(rendimento.replica_benchmark([(date(2025, 6, 1), 100.0)], self.PREZZI, date(2026, 2, 2)))


class TestPerPosizione(unittest.TestCase):
    def setUp(self):
        from app.portafoglio import regole
        self.imp = {k: Decimal(p) for k, (_, p, _) in regole.IMPOSTAZIONI.items()}
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            for ident, classe, nome in ((1, "etf", "ETF globale"), (2, "cripto", "Bitcoin"), (3, "azione", "Chiusa")):
                con.execute("""INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il)
                               VALUES (?, ?, ?, 'yahoo', 'EUR', 'x')""", (ident, classe, nome))
            for ident, giorno, q, prezzo in ((1, "2025-11-17", "10", "100"), (2, "2026-06-01", "8", "100")):
                con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                               VALUES (?, 'acquisto', ?, ?, ?, 'EUR', 'x')""", (ident, giorno, q, prezzo))
        self.posizioni = [
            {"id": 1, "nome": "ETF globale", "classe": "etf", "chiusa": False, "valore_eur": 1100.0, "costo_eur": 1000.0},
            {"id": 2, "nome": "Bitcoin", "classe": "cripto", "chiusa": False, "valore_eur": 1000.0, "costo_eur": 800.0},
            {"id": 3, "nome": "Chiusa", "classe": "azione", "chiusa": True, "valore_eur": None, "costo_eur": 0.0},
        ]

    def tearDown(self):
        self.cartella.cleanup()

    def calcola(self, benchmark):
        with db.apri() as con:
            return {r["id"]: r for r in rendimento.per_posizione(con, self.posizioni, benchmark, self.imp, date(2026, 11, 17))}

    def test_etf_oltre_un_anno(self):
        r = self.calcola({"2025-11-17": Decimal("100"), "2026-11-17": Decimal("105")})
        self.assertEqual(sorted(r), [1, 2])                                    # la posizione chiusa non compare
        etf = r[1]
        self.assertEqual((etf["investito"], etf["valore"], etf["guadagno"], etf["guadagno_pct"]), (1000.0, 1100.0, 100.0, 10.0))
        self.assertAlmostEqual(etf["annuo_pct"], 10.0, places=1)
        self.assertEqual((etf["benchmark"]["guadagno"], etf["benchmark"]["differenza"]), (50.0, 50.0))
        self.assertAlmostEqual(etf["benchmark"]["annuo_pct"], 5.0, places=1)
        # Vendendo oggi: imposta 26% su 100, nessuno spread sui titoli, 1 € di commissione.
        self.assertEqual(etf["vendita"], {"imposta": 26.0, "spread": 0.0, "spread_pct": 0.0, "commissione": 1.0, "netto": 1073.0})

    def test_cripto_con_spread_e_senza_annualizzazione(self):
        c = self.calcola({"2026-06-01": Decimal("100"), "2026-11-17": Decimal("110")})[2]
        self.assertIsNone(c["annuo_pct"])                                      # meno di un anno
        self.assertEqual(c["benchmark"]["guadagno"], 80.0)                    # 8 quote: 100 → 110
        # Imposta 33% su 200 = 66, spread 0,8% su 1000 = 8, commissione 1.
        self.assertEqual(c["vendita"], {"imposta": 66.0, "spread": 8.0, "spread_pct": 0.8, "commissione": 1.0, "netto": 925.0})

    def test_lo_stesso_etf_del_benchmark_non_si_confronta_con_se_stesso(self):
        self.posizioni[0]["simbolo"] = rendimento.BENCHMARK["simbolo"]
        etf = self.calcola({"2025-11-17": Decimal("100"), "2026-11-17": Decimal("105")})[1]
        self.assertIsNone(etf["benchmark"])
        self.assertTrue(etf["e_il_benchmark"])
        self.assertEqual(etf["guadagno"], 100.0)

    def test_senza_benchmark_resta_il_resto(self):
        r = self.calcola(None)
        self.assertIsNone(r[1]["benchmark"])
        self.assertEqual(r[1]["guadagno"], 100.0)

    def test_vendita_gia_fatta_conta_nel_guadagno(self):
        with db.apri() as con:
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'vendita', '2026-03-01', '2', '120', 'EUR', 'x')""")
        self.posizioni[0].update(valore_eur=880.0, costo_eur=800.0)            # restano 8 quote
        etf = self.calcola(None)[1]
        self.assertEqual((etf["investito"], etf["guadagno"]), (760.0, 120.0))   # 1000 messi − 240 incassati; 880 − 760


if __name__ == "__main__":
    unittest.main()
