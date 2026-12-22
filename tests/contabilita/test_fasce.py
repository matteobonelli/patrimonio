"""Test delle zone del ribilanciamento: verde, gialla e rossa, con PIC, vendita e versamento alternativo."""
import unittest
from decimal import Decimal as D

from app.contabilita.ribilancia import soglie, zona

# la regola dell'utente per le criptovalute: obiettivo 5%, verde 3-8%, rossa sotto 2% o sopra 10%
CRIPTO = {"rossa_min": D("2"), "verde_min": D("3"), "verde_max": D("8"), "rossa_max": D("10")}
TOTALE = D("25000")


def z(pct, limiti=CRIPTO, obiettivo=D("5")):
    return zona(D(pct), limiti, obiettivo, TOTALE * D(pct) / 100, TOTALE)


class TestZone(unittest.TestCase):
    def test_verde(self):
        for pct in ("3", "5", "8"):                                   # i bordi della verde sono verdi
            self.assertEqual(z(pct), {"zona": "verde", "lato": None, "indicazione": "pac_normale"}, pct)

    def test_gialla(self):
        self.assertEqual(z("2.5"), {"zona": "gialla", "lato": "sotto", "indicazione": "pac_indirizzato"})
        self.assertEqual(z("2"), {"zona": "gialla", "lato": "sotto", "indicazione": "pac_indirizzato"})   # bordo rosso: ancora gialla
        self.assertEqual(z("9"), {"zona": "gialla", "lato": "sopra", "indicazione": "sospendi_acquisti"})
        self.assertEqual(z("10")["zona"], "gialla")

    def test_rossa_sotto_pic(self):
        r = z("1.6")                                                  # 400 € su 25.000: servono x con (400+x)/(25000+x) = 5%
        self.assertEqual((r["zona"], r["lato"], r["indicazione"]), ("rossa", "sotto", "pic"))
        self.assertAlmostEqual(r["importo"], (1250 - 400) / 0.95, places=1)       # circa 894,74 €

    def test_rossa_sopra_vendi_e_alternativa(self):
        r = z("12")                                                   # 3.000 € su 25.000
        self.assertEqual((r["zona"], r["lato"], r["indicazione"]), ("rossa", "sopra", "vendi"))
        self.assertAlmostEqual(r["importo"], 3000 - 1250, places=2)                # si vendono 1.750 €
        self.assertAlmostEqual(r["versamento_alternativo"], 3000 / 0.05 - 25000, places=2)   # 35.000 € da versare altrove

    def test_limiti_mancanti(self):
        self.assertIsNone(z("5", limiti=None))
        self.assertIsNone(z("5", limiti={"rossa_min": None, "verde_min": None, "verde_max": None, "rossa_max": None}))
        solo_tetto = {"rossa_min": None, "verde_min": None, "verde_max": None, "rossa_max": D("10")}
        self.assertEqual(z("9", limiti=solo_tetto)["zona"], "verde")
        self.assertEqual(z("11", limiti=solo_tetto)["indicazione"], "vendi")
        senza_rossa = {"rossa_min": None, "verde_min": D("3"), "verde_max": D("8"), "rossa_max": None}
        self.assertEqual(z("0.5", limiti=senza_rossa)["zona"], "gialla")         # senza rossa non si arriva mai al rosso
        self.assertEqual(z("40", limiti=senza_rossa)["zona"], "gialla")

    def test_obiettivo_zero(self):
        r = z("1", obiettivo=D("0"))                                  # classe senza obiettivo: niente importi impossibili
        self.assertEqual(r["indicazione"], "pic")
        self.assertIsNone(r["importo"])
        r = z("12", obiettivo=D("0"))
        self.assertEqual(r["importo"], 3000.0)                        # vendere tutto
        self.assertIsNone(r["versamento_alternativo"])


AZIONI = {"rossa_min": D("60"), "verde_min": D("65"), "verde_max": D("75"), "rossa_max": D("80")}


class TestSoglie(unittest.TestCase):
    def test_azioni_al_70(self):
        s = soglie(D("7000"), D("10000"), AZIONI)                    # 70% di azioni, il resto fermo
        self.assertAlmostEqual(s["verde_min"], -20.4, places=1)       # 0,7(1+x) / (0,7(1+x)+0,3) = 65%
        self.assertAlmostEqual(s["rossa_min"], -35.7, places=1)
        self.assertAlmostEqual(s["verde_max"], 28.6, places=1)
        self.assertAlmostEqual(s["rossa_max"], 71.4, places=1)

    def test_casi_limite(self):
        self.assertIsNone(soglie(D("7000"), D("10000"), None))
        self.assertEqual(soglie(D("0"), D("10000"), AZIONI), dict.fromkeys(AZIONI))   # classe vuota: nessuna soglia
        tutto = soglie(D("10000"), D("10000"), {"rossa_min": D("0"), "verde_min": D("90"), "verde_max": D("100"), "rossa_max": None})
        self.assertEqual(tutto, {"rossa_min": -100.0, "verde_min": None, "verde_max": None, "rossa_max": None})


if __name__ == "__main__":
    unittest.main()
