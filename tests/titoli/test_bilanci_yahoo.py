"""Test dei bilanci di Yahoo per i titoli non USA (app/titoli/bilanci_yahoo.py e il ramo Yahoo di /api/controllo): niente Internet.

I numeri di `dati_sap()` sono copiati da una lettura vera di SAP.DE (21/11/2026, in milioni di euro): servono a controllare
che la somma dei 4 trimestri coincida con il «trailing» di Yahoo (39.387) e che la crescita non mescoli 12 mesi e anno fiscale."""
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.fornitori import ErroreFornitore
from app.fornitori.yahoo import Stime, StimaPeriodo
from app.titoli import bilanci_yahoo, controllo

MLN = 1_000_000


def punti(*coppie):
    return [{"fine": f, "valore": v * MLN} for f, v in coppie]


def dati_sap(salta_trimestre=None, valuta="EUR"):
    """SAP.DE: 3 anni fiscali e 5 trimestri (l'ultimo a fine settembre 2026). `salta_trimestre` toglie un trimestre dai ricavi."""
    ricavi_q = [("2025-09-30", 9076), ("2025-12-31", 9684), ("2026-03-31", 9555), ("2026-06-30", 9878), ("2026-09-30", 10270)]
    if salta_trimestre:
        ricavi_q = [x for x in ricavi_q if x[0] != salta_trimestre]
    return {"valuta": valuta, "serie": {
        "annualTotalRevenue": punti(("2023-12-31", 31207), ("2024-12-31", 34176), ("2025-12-31", 36800)),
        "quarterlyTotalRevenue": punti(*ricavi_q),
        "annualNetIncome": punti(("2023-12-31", 6139), ("2024-12-31", 3124), ("2025-12-31", 7161)),
        "quarterlyNetIncome": punti(("2025-09-30", 2004), ("2025-12-31", 1680), ("2026-03-31", 1932), ("2026-06-30", 2180), ("2026-09-30", 2249)),
        "annualOperatingIncome": punti(("2023-12-31", 6014), ("2024-12-31", 7808), ("2025-12-31", 9620)),
        "quarterlyOperatingIncome": punti(("2026-03-31", 2752), ("2026-06-30", 2651), ("2026-09-30", 2927), ("2025-12-31", 2300), ("2025-09-30", 2500)),
        "annualOperatingCashFlow": punti(("2025-12-31", 9156)),
        "quarterlyOperatingCashFlow": punti(("2025-09-30", 1502), ("2025-12-31", 1297), ("2026-03-31", 3512), ("2026-06-30", 3154), ("2026-09-30", 1920)),
        "annualCapitalExpenditure": punti(("2025-12-31", -739)),
        "quarterlyCapitalExpenditure": punti(("2025-12-31", -170), ("2026-03-31", -238), ("2026-06-30", -116), ("2026-09-30", -167)),
        "quarterlyTotalDebt": punti(("2026-06-30", 10507), ("2026-09-30", 10588)),
        "quarterlyCashAndCashEquivalents": punti(("2026-06-30", 10511), ("2026-09-30", 9364)),
        # le azioni diluite saltano il trimestre del 30/09/2025 (un buco vero di Yahoo): il confronto con l'anno prima non c'è
        "quarterlyDilutedAverageShares": punti(("2025-06-30", 1175), ("2025-12-31", 1172), ("2026-03-31", 1168), ("2026-06-30", 1158), ("2026-09-30", 1157)),
        "quarterlyOrdinarySharesNumber": punti(("2026-06-30", 1154), ("2026-09-30", 1154)),
        "annualDilutedEPS": [{"fine": "2024-12-31", "valore": 2.65}, {"fine": "2025-12-31", "valore": 6.10}],
        "quarterlyDilutedEPS": [{"fine": f, "valore": v} for f, v in (("2025-12-31", 1.57), ("2026-03-31", 1.65), ("2026-06-30", 1.88), ("2026-09-30", 1.94))],
    }}


class TestUltimi12Mesi(unittest.TestCase):
    def test_i_ricavi_sono_la_somma_di_quattro_trimestri_e_coincidono_con_il_trailing_di_yahoo(self):
        t = bilanci_yahoo.ultimi_12_mesi(dati_sap())
        self.assertEqual(t["fine"], "2026-09-30")
        self.assertEqual(t["ricavi"], (9684 + 9555 + 9878 + 10270) * MLN)       # 39.387: lo stesso del «trailingTotalRevenue»
        self.assertEqual(t["tipo"], "ttm")
        self.assertEqual(t["valuta"], "EUR")

    def test_senza_i_12_mesi_dell_anno_prima_la_crescita_e_tutta_su_anni_fiscali(self):
        t = bilanci_yahoo.ultimi_12_mesi(dati_sap())
        self.assertEqual(t["base"], "anno_fiscale")
        self.assertIsNone(t["ricavi_prima"])                                       # nessun «12 mesi dell'anno prima» mescolato
        ora, prima = t["confronto"]["ricavi"]
        self.assertEqual((ora, prima), (36800 * MLN, 34176 * MLN))                 # +7,7%, non +15% (12 mesi contro anno fiscale)
        self.assertAlmostEqual(controllo.crescita_pct(ora, prima), 7.68, places=1)
        self.assertEqual(t["confronto"]["utile_netto"], (7161 * MLN, 3124 * MLN))  # stessa base anche per l'utile
        self.assertEqual(t["fine_anno_fiscale"], "2025-12-31")

    def test_se_l_ultimo_periodo_e_un_anno_fiscale_si_confrontano_i_12_mesi(self):
        dati = dati_sap()
        for k in list(dati["serie"]):
            if k.startswith("quarterly"):
                dati["serie"][k] = [p for p in dati["serie"][k] if p["fine"] <= "2025-12-31"]
        t = bilanci_yahoo.ultimi_12_mesi(dati)
        self.assertEqual(t["fine"], "2025-12-31")
        self.assertEqual(t["tipo"], "annuale")
        self.assertEqual(t["base"], "ttm")
        self.assertEqual(t["ricavi_prima"], 34176 * MLN)
        self.assertEqual(t["confronto"]["ricavi"], (36800 * MLN, 34176 * MLN))

    def test_un_trimestre_mancante_non_si_riempie(self):
        t = bilanci_yahoo.ultimi_12_mesi(dati_sap(salta_trimestre="2026-03-31"))
        # senza il trimestre di marzo non ci sono 4 trimestri di fila fino a settembre 2026: si torna all'ultimo anno fiscale intero
        self.assertEqual(t["fine"], "2025-12-31")
        self.assertEqual(t["tipo"], "annuale")
        self.assertEqual(t["ricavi"], 36800 * MLN)

    def test_senza_ricavi_non_c_e_niente(self):
        self.assertIsNone(bilanci_yahoo.ultimi_12_mesi({"valuta": "EUR", "serie": {"annualNetIncome": punti(("2025-12-31", 10))}}))
        self.assertIsNone(bilanci_yahoo.ultimi_12_mesi(None))

    def test_saldi_e_azioni(self):
        t = bilanci_yahoo.ultimi_12_mesi(dati_sap())
        self.assertEqual(t["debito"], 10588 * MLN)
        self.assertEqual(t["cassa"], 9364 * MLN)
        self.assertEqual(t["azioni"], 1154 * MLN)
        self.assertEqual(t["classi_azioni"], 1)
        self.assertEqual(t["azioni_diluite"], 1157 * MLN)
        self.assertIsNone(t["azioni_diluite_prima"])                               # il buco di Yahoo: nessun confronto, nessuna stima

    def test_utile_per_azione_e_trimestre(self):
        dati = dati_sap()
        t = bilanci_yahoo.ultimi_12_mesi(dati)
        eps = bilanci_yahoo.utile_per_azione(dati, t)
        self.assertAlmostEqual(eps["eps"], 1.57 + 1.65 + 1.88 + 1.94)
        self.assertAlmostEqual(eps["crescita_pct"], (6.10 / 2.65 - 1) * 100)       # anno fiscale contro anno fiscale, come i ricavi
        q = bilanci_yahoo.ricavi_trimestre(dati, t)
        self.assertEqual(q["utile"], 10270 * MLN)
        self.assertEqual(q["utile_anno_prima"], 9076 * MLN)                        # lo stesso trimestre dell'anno prima c'è
