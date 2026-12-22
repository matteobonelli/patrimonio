"""Test delle formule del PEG e del valore teorico, e della lettura di target e crescita da Yahoo (senza Internet).

Il caso Beta (ALFX) usa i numeri indicativi come dati di prova, non come valori scritti nell'app."""
import unittest
from decimal import Decimal

from app.fornitori.yahoo import leggi_stime
from app.titoli import peg_valore_teorico as p

# Beta: dati indicativi di prova
PREZZO, EPS_2026, EPS_2027, EPS_2030 = 302.70, 17.36, 32.66, 70.16


class TestFormuleALFX(unittest.TestCase):
    def test_pe_forward(self):
        self.assertAlmostEqual(p.pe_forward(PREZZO, EPS_2027), 9.27, places=2)

    def test_crescita_annuale(self):
        self.assertAlmostEqual(p.crescita_annuale_pct(EPS_2027, EPS_2026), 88.13, places=2)

    def test_peg_annuale(self):
        pe = p.pe_forward(PREZZO, EPS_2027)
        self.assertAlmostEqual(p.peg(pe, p.crescita_annuale_pct(EPS_2027, EPS_2026)), 0.105, places=3)

    def test_cagr_2027_2030(self):
        self.assertAlmostEqual(p.cagr_pct(EPS_2027, EPS_2030, 3), 29.03, places=2)

    def test_peg_pluriennale(self):
        pe = p.pe_forward(PREZZO, EPS_2027)
        self.assertAlmostEqual(p.peg(pe, p.cagr_pct(EPS_2027, EPS_2030, 3)), 0.319, places=3)

    def test_valore_teorico_con_peg_esemplificativo_070(self):
        cagr = p.cagr_pct(EPS_2027, EPS_2030, 3)
        self.assertAlmostEqual(p.valore_teorico(EPS_2027, cagr, 0.70), 663.69, delta=0.15)

    def test_simulazione_peg_1_e_separata_dal_valore_teorico(self):
        cagr = p.cagr_pct(EPS_2027, EPS_2030, 3)
        self.assertAlmostEqual(p.simulazione_peg_1(EPS_2027, cagr), EPS_2027 * cagr, places=6)

    def test_potenziale_rispetto_al_prezzo(self):
        self.assertAlmostEqual(p.potenziale_pct(663.69, PREZZO), 119.25, places=1)
        self.assertAlmostEqual(p.potenziale_pct(100.0, 200.0), -50.0)
        self.assertIsNone(p.potenziale_pct(100.0, 0))


class TestPercentuali(unittest.TestCase):
    def test_da_decimale_a_percentuale(self):
        self.assertAlmostEqual(p.decimale_in_pct(0.2903), 29.03)
        self.assertAlmostEqual(p.decimale_in_pct(0.8813), 88.13)
        self.assertIsNone(p.decimale_in_pct(None))

    def test_una_crescita_gia_in_percentuale_non_si_moltiplica_ancora(self):
        # la crescita 88,16 non deve mai diventare 8813: il PEG deve restare 0,105, non 0,00105
        pe = p.pe_forward(PREZZO, EPS_2027)
        self.assertAlmostEqual(p.peg(pe, 88.13), 0.105, places=3)
        self.assertNotAlmostEqual(p.peg(pe, p.decimale_in_pct(88.13)), 0.105, places=3)


class TestDatiMancantiENegativi(unittest.TestCase):
    def test_eps_nullo_o_negativo_pe_non_significativo(self):
        for eps in (None, 0, -1.5):
            with self.subTest(eps=eps):
                self.assertIsNone(p.pe_forward(PREZZO, eps))

    def test_crescita_con_base_o_risultato_non_positivi(self):
        self.assertIsNone(p.crescita_annuale_pct(2.0, 0))
        self.assertIsNone(p.crescita_annuale_pct(2.0, -1.0))
        self.assertIsNone(p.crescita_annuale_pct(-2.0, 1.0))
        self.assertIsNone(p.crescita_annuale_pct(1.0, 2.0))          # utile in calo: crescita negativa
        self.assertIsNone(p.crescita_annuale_pct(None, 2.0))

    def test_cagr_non_valido(self):
        self.assertIsNone(p.cagr_pct(0, 10, 3))
        self.assertIsNone(p.cagr_pct(10, -5, 3))
        self.assertIsNone(p.cagr_pct(10, 20, 0))
        self.assertIsNone(p.cagr_pct(20, 10, 3))                      # in calo
        self.assertIsNone(p.cagr_pct(None, 10, 3))

    def test_peg_non_significativo(self):
        for pe, g in ((None, 10), (9.0, None), (-9.0, 10), (9.0, 0), (9.0, -3)):
            with self.subTest(pe=pe, g=g):
                self.assertIsNone(p.peg(pe, g))

    def test_valore_teorico_senza_dati_non_si_inventa(self):
        self.assertIsNone(p.valore_teorico(EPS_2027, 29.0, None))     # manca il PEG dei comparabili
        self.assertIsNone(p.valore_teorico(EPS_2027, None, 0.7))
        self.assertIsNone(p.valore_teorico(None, 29.0, 0.7))
        self.assertIsNone(p.valore_teorico(-1.0, 29.0, 0.7))
        self.assertIsNone(p.valore_teorico(EPS_2027, 29.0, 0))

    def test_mediana_peg_dei_comparabili(self):
        self.assertAlmostEqual(p.peg_mediano([0.5, 1.5, 1.0]), 1.0)
        self.assertAlmostEqual(p.peg_mediano([0.5, None, -2.0, 1.5]), 1.0)   # scartati mancanti e non positivi
        self.assertIsNone(p.peg_mediano([None, -1.0]))
        self.assertIsNone(p.peg_mediano([]))


class TestGerarchiaCrescita(unittest.TestCase):
    def test_prima_la_crescita_a_5_anni_degli_analisti(self):
        r = p.crescita_pluriennale(25.0, {2027: 32.66, 2030: 70.16}, 2027)
        self.assertEqual(r, {"pct": 25.0, "anni": 5, "origine": "analisti_5_anni"})

    def test_poi_il_cagr_dalle_stime_pluriennali(self):
        r = p.crescita_pluriennale(None, {2027: 32.66, 2030: 70.16}, 2027)
        self.assertEqual(r["origine"], "cagr_eps")
        self.assertEqual(r["anni"], 3)
        self.assertAlmostEqual(r["pct"], 29.03, places=2)

    def test_con_un_solo_anno_di_distanza_non_e_pluriennale(self):
        self.assertIsNone(p.crescita_pluriennale(None, {2026: 17.36, 2027: 32.66}, 2026))

    def test_senza_niente_nessun_valore(self):
        self.assertIsNone(p.crescita_pluriennale(None, None, None))
        self.assertIsNone(p.crescita_pluriennale(-5.0, {}, 2027))     # crescita 5 anni negativa: non utilizzabile


def _cifra(v, interi=False):
    return {"raw": v, "fmt": str(v)}


def risposta_yahoo(con_5y=False, con_obiettivi=True):
    trend = [
        {"period": "0y", "endDate": "2026-12-31", "growth": _cifra(0.9126),
         "earningsEstimate": {"avg": _cifra(17.36), "numberOfAnalysts": _cifra(22)}, "revenueEstimate": {}},
        {"period": "+1y", "endDate": "2027-12-31", "growth": _cifra(0.9271),
         "earningsEstimate": {"avg": _cifra(32.66), "numberOfAnalysts": _cifra(9)}, "revenueEstimate": {}},
    ]
    if con_5y:
        trend.append({"period": "+5y", "endDate": None, "growth": _cifra(0.2903), "earningsEstimate": {}, "revenueEstimate": {}})
    risultato = {"earningsTrend": {"trend": trend}, "defaultKeyStatistics": {}}
    if con_obiettivi:
        risultato["financialData"] = {"targetMeanPrice": _cifra(456.17), "targetMedianPrice": _cifra(451.5),
                                      "targetHighPrice": _cifra(535.0), "targetLowPrice": _cifra(340.0),
                                      "numberOfAnalystOpinions": _cifra(18)}
    return {"quoteSummary": {"result": [risultato], "error": None}}


class TestLetturaYahoo(unittest.TestCase):
    def test_target_degli_analisti(self):
        o = leggi_stime("ALFX", risposta_yahoo()).obiettivi
        self.assertEqual((o.media, o.mediana, o.minimo, o.massimo, o.analisti),
                         (Decimal("456.17"), Decimal("451.5"), Decimal("340.0"), Decimal("535.0"), 18))

    def test_senza_financial_data_niente_obiettivi_e_niente_errore(self):
        s = leggi_stime("ALFX", risposta_yahoo(con_obiettivi=False))
        self.assertIsNone(s.obiettivi)
        self.assertIn("+1y", s.periodi)

    def test_crescita_a_5_anni_resta_in_decimale_e_si_converte_una_volta(self):
        s = leggi_stime("ALFX", risposta_yahoo(con_5y=True))
        self.assertEqual(s.crescita_5_anni_decimale, Decimal("0.2903"))
        self.assertAlmostEqual(float(p.decimale_in_pct(s.crescita_5_anni_decimale)), 29.03, places=2)

    def test_senza_periodo_5y_la_crescita_manca(self):
        self.assertIsNone(leggi_stime("ALFX", risposta_yahoo()).crescita_5_anni_decimale)


STIMA_ALFX = {"utile_0y": EPS_2026, "utile_1y": EPS_2027, "eps_per_anno": {2026: EPS_2026, 2027: EPS_2027}, "crescita_5_anni_pct": None,
             "analisti_1y": 9, "giorno": "2026-11-21",
             "obiettivi": {"media": 456.17, "mediana": 451.5, "minimo": 340.0, "massimo": 535.0, "analisti": 18}}


class TestBloccoValutazione(unittest.TestCase):
    def test_solo_yahoo_per_cls_mostra_il_peg_annuale_ma_non_il_valore_equo(self):
        b = p.valutazione(PREZZO, STIMA_ALFX)
        self.assertEqual(b["metodo"], "solo_peg_annuale")
        self.assertAlmostEqual(b["pe_forward"], 9.27, places=2)
        self.assertAlmostEqual(b["peg_annuale"], 0.105, places=3)
        self.assertIsNone(b["crescita_usata"])
        self.assertIsNone(b["peg_pluriennale"])
        self.assertIsNone(b["valore_teorico"])
        self.assertIn("comparabili", b["motivo"])

    def test_con_eps_2030_e_peg_dei_comparabili_si_ottiene_il_valore_teorico(self):
        stima = {**STIMA_ALFX, "eps_per_anno": {2026: EPS_2026, 2027: EPS_2027, 2030: EPS_2030}}
        b = p.valutazione(PREZZO, stima, peg_comparabili=[0.70, 0.70, 0.70])
        self.assertEqual(b["metodo"], "peg_comparabili")
        self.assertEqual(b["crescita_usata"]["anni"], 3)
        self.assertAlmostEqual(b["peg_pluriennale"], 0.319, places=3)
        self.assertAlmostEqual(b["valore_teorico"], 663.69, delta=0.15)
        self.assertAlmostEqual(b["pe_implicito"], 663.69 / EPS_2027, delta=0.01)

    def test_crescita_a_5_anni_in_percentuale_ha_la_precedenza(self):
        b = p.valutazione(PREZZO, {**STIMA_ALFX, "crescita_5_anni_pct": 25.0}, peg_comparabili=[1.0])
        self.assertEqual(b["crescita_usata"], {"pct": 25.0, "anni": 5, "origine": "analisti_5_anni"})
        self.assertAlmostEqual(b["valore_teorico"], EPS_2027 * 25.0 * 1.0)

    def test_target_degli_analisti_con_potenziale(self):
        t = p.valutazione(PREZZO, STIMA_ALFX)["target_analisti"]
        self.assertAlmostEqual(t["media"]["potenziale_pct"], (456.17 / PREZZO - 1) * 100)
        self.assertEqual(t["analisti"], 18)

    def test_eps_negativo_peg_non_significativo(self):
        b = p.valutazione(PREZZO, {**STIMA_ALFX, "utile_1y": -1.0})
        self.assertEqual(b["metodo"], "non_disponibile")
        self.assertIsNone(b["pe_forward"])
        self.assertIsNone(b["peg_annuale"])

    def test_senza_stime_nessun_numero_inventato(self):
        b = p.valutazione(PREZZO, None)
        self.assertEqual(b["metodo"], "non_disponibile")
        self.assertIsNone(b["target_analisti"])
        self.assertIsNone(b["valore_teorico"])

    def test_pe_anomalo_rispetto_ai_comparabili(self):
        self.assertIn("più alto", p.pe_anomalo(40.0, [10, 12, 15]))
        self.assertIn("più basso", p.pe_anomalo(5.0, [10, 12, 15]))
        self.assertIsNone(p.pe_anomalo(12.0, [10, 12, 15]))
        self.assertIsNone(p.pe_anomalo(40.0, [10, 12]))          # pochi comparabili: nessun giudizio


# comparabili di prova (prezzo, utile corrente, utile prossimo): P/E forward 10, 12, 15
COMP = [{"simbolo": "A", "prezzo": 100.0, "utile_0y": 8.0, "utile_1y": 10.0},
        {"simbolo": "B", "prezzo": 120.0, "utile_0y": 8.0, "utile_1y": 10.0},
        {"simbolo": "C", "prezzo": 150.0, "utile_0y": 8.0, "utile_1y": 10.0}]


class TestComparabili(unittest.TestCase):
    def test_riga_comparabile(self):
        r = p.riga_comparabile(COMP[0])
        self.assertAlmostEqual(r["pe_forward"], 10.0)
        self.assertAlmostEqual(r["peg_annuale"], 10.0 / 25.0)         # crescita (10/8 − 1) = 25%

    def test_comparabile_con_utile_negativo_non_significativo(self):
        r = p.riga_comparabile({"simbolo": "X", "prezzo": 50.0, "utile_0y": -1.0, "utile_1y": -0.5})
        self.assertIsNone(r["pe_forward"])
        self.assertIsNone(r["peg_annuale"])

    def test_valutazione_relativa_e_metodo_distinto(self):
        b = p.valutazione(PREZZO, {**STIMA_ALFX, "comparabili": COMP})
        self.assertEqual(b["metodo"], "relativo_pe")
        self.assertAlmostEqual(b["pe_mediano_comparabili"], 12.0)
        self.assertAlmostEqual(b["valore_relativo"], EPS_2027 * 12.0)
        self.assertIsNone(b["valore_teorico"])                         # il valore teorico a PEG non si inventa
        self.assertIsNone(b["peg_mediano_comparabili"])                # il PEG annuale dei simili non diventa PEG mediano

    def test_con_meno_di_tre_comparabili_niente_valutazione_relativa(self):
        b = p.valutazione(PREZZO, {**STIMA_ALFX, "comparabili": COMP[:2]})
        self.assertEqual(b["metodo"], "solo_peg_annuale")
        self.assertIsNone(b["valore_relativo"])

    def test_il_metodo_a_peg_ha_la_precedenza_sul_relativo(self):
        stima = {**STIMA_ALFX, "eps_per_anno": {2026: EPS_2026, 2027: EPS_2027, 2030: EPS_2030}, "comparabili": COMP}
        b = p.valutazione(PREZZO, stima, peg_comparabili=[0.7, 0.7, 0.7])
        self.assertEqual(b["metodo"], "peg_comparabili")
        self.assertAlmostEqual(b["pe_implicito"], 29.03 * 0.7, places=1)
        self.assertIn("più alto", b["avviso_pe"])                        # P/E implicito ~20 sopra tutti i comparabili (10-15): segnalato


if __name__ == "__main__":
    unittest.main()
