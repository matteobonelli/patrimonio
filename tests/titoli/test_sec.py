"""Test di SEC EDGAR: fornitore, ultimi 12 mesi (senza Internet).

I dati sono di una società inventata, nella stessa forma dei «company facts» veri: periodi con inizio e fine, un deposito
per ogni modulo, e il fatto che i moduli trimestrali (10-Q) riportano i flussi solo da inizio anno."""
import asyncio
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient

from app import db
from app.titoli import bilanci_sec
from app.config import cfg
from app.fornitori import ErroreFornitore, Quotazione
from app.fornitori.sec import Sec

MLN = 1_000_000
OGGI = date(2026, 11, 18)


def f(inizio, fine, valore, forma="10-Q", depositato="2026-11-05"):
    return {"inizio": inizio, "fine": fine, "valore": valore, "forma": forma, "depositato": depositato}


def flusso(anno24, anno25, ytd26, ytd25, ytd24):
    """Un flusso: anno fiscale 2024 e 2025 (10-K) e i primi nove mesi del 2024, 2025 e 2026 (10-Q), in milioni."""
    return [f("2024-01-01", "2024-12-31", anno24 * MLN, "10-K", "2025-02-20"),
            f("2025-01-01", "2025-12-31", anno25 * MLN, "10-K", "2026-02-20"),
            f("2024-01-01", "2024-09-30", ytd24 * MLN, "10-Q", "2024-11-05"),
            f("2025-01-01", "2025-09-30", ytd25 * MLN, "10-Q", "2025-11-05"),
            f("2026-01-01", "2026-09-30", ytd26 * MLN)]


def saldo(fine, valore, depositato="2026-11-05", forma="10-Q"):
    return {"inizio": None, "fine": fine, "valore": valore * MLN, "forma": forma, "depositato": depositato}


def fatti_di_prova():
    """Ricavi: ultimi 12 mesi 1200 (1000 + 900 − 700), un anno prima 950 (800 + 700 − 550): crescita 26,3%."""
    return {"cik": 1234, "nome": "Alfa Spa", "serie": {
        "Revenues": flusso(800, 1000, 900, 700, 550),
        "NetCashProvidedByUsedInOperatingActivities": flusso(400, 500, 400, 300, 280),     # ultimi 12 mesi 600
        "PaymentsToAcquirePropertyPlantAndEquipment": flusso(150, 200, 150, 100, 90),      # 250 → flusso libero 350
        "ShareBasedCompensation": flusso(15, 20, 18, 14, 11),                                # 24
        "OperatingIncomeLoss": flusso(60, 100, 120, 70, 40),                                 # 150
        "DepreciationDepletionAndAmortization": flusso(35, 40, 33, 28, 25),                  # 45 → EBITDA 195
        "LongTermDebt": [saldo("2026-09-30", 1000), saldo("2025-12-31", 900, "2026-02-20", "10-K")],
        "CashAndCashEquivalentsAtCarryingValue": [saldo("2026-09-30", 400)],                 # debito netto 600
        "WeightedAverageNumberOfDilutedSharesOutstanding": [
            f("2026-07-01", "2026-09-30", 110 * MLN), f("2026-01-01", "2026-09-30", 108 * MLN),
            f("2025-07-01", "2025-09-30", 100 * MLN, "10-Q", "2025-11-05"), f("2025-01-01", "2025-09-30", 99 * MLN, "10-Q", "2025-11-05")],
        "dei:EntityCommonStockSharesOutstanding": [saldo("2026-10-31", 112)]}}


class TestUltimi12Mesi(unittest.TestCase):
    def setUp(self):
        self.t = bilanci_sec.ultimi_12_mesi(fatti_di_prova())

    def test_ricostruisce_gli_ultimi_dodici_mesi(self):
        t = self.t
        self.assertEqual((t["fine"], t["tipo"]), ("2026-09-30", "ttm"))
        self.assertEqual((t["ricavi"], t["ricavi_prima"]), (1200 * MLN, 950 * MLN))
        self.assertEqual((t["operativo"], t["investimenti"], t["sbc"]), (600 * MLN, 250 * MLN, 24 * MLN))
        self.assertEqual((t["utile_operativo"], t["ammortamenti"]), (150 * MLN, 45 * MLN))
        self.assertEqual((t["debito"], t["cassa"]), (1000 * MLN, 400 * MLN))
        self.assertEqual((t["azioni_diluite"], t["azioni_diluite_prima"], t["azioni"]), (110 * MLN, 100 * MLN, 112 * MLN))

    def test_se_l_ultimo_modulo_e_annuale_vale_l_anno_fiscale(self):
        solo_anni = {"serie": {"Revenues": [f("2025-01-01", "2025-12-31", 1000 * MLN, "10-K", "2026-02-20"),
                                            f("2024-01-01", "2024-12-31", 800 * MLN, "10-K", "2025-02-20")]}}
        t = bilanci_sec.ultimi_12_mesi(solo_anni)
        self.assertEqual((t["fine"], t["tipo"], t["ricavi"], t["ricavi_prima"]), ("2025-12-31", "annuale", 1000 * MLN, 800 * MLN))

    def test_senza_il_periodo_dell_anno_prima_si_torna_all_ultimo_calcolabile(self):
        """Mancano i nove mesi del 2025: gli ultimi 12 mesi al 30/9/2026 non si possono calcolare, ci si ferma al 2025."""
        ricavi = [x for x in fatti_di_prova()["serie"]["Revenues"] if (x["inizio"], x["fine"]) != ("2025-01-01", "2025-09-30")]
        t = bilanci_sec.ultimi_12_mesi({"serie": {"Revenues": ricavi}})
        self.assertEqual((t["fine"], t["tipo"], t["ricavi"]), ("2025-12-31", "annuale", 1000 * MLN))

    def test_un_nome_abbandonato_anni_fa_non_vince_sul_nome_attuale(self):
        """Caso vero (Delta): «Revenues» ha dati solo fino al 2018, poi l'azienda usa un altro nome. Deve valere il più recente."""
        fatti = fatti_di_prova()
        fatti["serie"]["RevenueFromContractWithCustomerExcludingAssessedTax"] = fatti["serie"]["Revenues"]
        fatti["serie"]["Revenues"] = [f("2017-07-01", "2018-06-30", 5 * MLN, "10-K", "2018-08-20"),
                                      f("2016-07-01", "2017-06-30", 4 * MLN, "10-K", "2017-08-20")]
        t = bilanci_sec.ultimi_12_mesi(fatti)
        self.assertEqual((t["fine"], t["ricavi"], t["ricavi_prima"]), ("2026-09-30", 1200 * MLN, 950 * MLN))

    def test_un_concetto_mancante_resta_vuoto(self):
        fatti = fatti_di_prova()
        for nome in ("LongTermDebt", "ShareBasedCompensation"):
            del fatti["serie"][nome]
        t = bilanci_sec.ultimi_12_mesi(fatti)
        self.assertIsNone(t["debito"])
        self.assertIsNone(t["sbc"])

    def test_il_deposito_piu_recente_vale_per_lo_stesso_periodo(self):
        fatti = fatti_di_prova()
        fatti["serie"]["Revenues"].append(f("2026-01-01", "2026-09-30", 910 * MLN, "10-Q/A", "2026-12-01"))
        self.assertEqual(bilanci_sec.ultimi_12_mesi(fatti)["ricavi"], 1210 * MLN)

    def test_con_piu_classi_di_azioni_si_sommano(self):
        fatti = fatti_di_prova()
        fatti["serie"]["dei:EntityCommonStockSharesOutstanding"] = [saldo("2026-10-31", 80), saldo("2026-10-31", 32)]
        t = bilanci_sec.ultimi_12_mesi(fatti)
        self.assertEqual((t["azioni"], t["classi_azioni"]), (112 * MLN, 2))

    def test_senza_ricavi_ne_flusso_di_cassa_non_c_e_nulla_da_calcolare(self):
        self.assertIsNone(bilanci_sec.ultimi_12_mesi({"serie": {"LongTermDebt": [saldo("2026-09-30", 1)]}}))
        self.assertIsNone(bilanci_sec.ultimi_12_mesi({"serie": {}}))


def voce_sec(inizio, fine, valore, forma="10-Q", depositato="2026-11-05"):
    v = {"end": fine, "val": valore, "form": forma, "filed": depositato}
    if inizio:
        v["start"] = inizio
    return v


FATTI_SEC = {"facts": {
    "us-gaap": {"Revenues": {"units": {"USD": [voce_sec("2025-01-01", "2025-12-31", 1000, "10-K"), voce_sec("2025-01-01", "2025-09-30", 700),
                                                voce_sec("2025-01-01", "2025-09-30", 1, "8-K"),         # modulo non ammesso: scartato
                                                {"end": "2025-09-30", "val": None, "form": "10-Q"}]}},   # senza valore: scartato
                "NonServe": {"units": {"USD": [voce_sec("2025-01-01", "2025-12-31", 5, "10-K")]}}},
    "dei": {"EntityCommonStockSharesOutstanding": {"units": {"shares": [voce_sec(None, "2026-10-31", 112)]}}}}}


def cliente(risposte, richieste=None):
    def gestore(richiesta: httpx.Request) -> httpx.Response:
        if richieste is not None:
            richieste.append(richiesta)
        stato, corpo = risposte.get(richiesta.url.path, (404, {}))
        return httpx.Response(stato, json=corpo)
    return httpx.AsyncClient(transport=httpx.MockTransport(gestore))


ELENCO = {"0": {"cik_str": 1234, "ticker": "AAA", "title": "Alfa Spa"}, "1": {"cik_str": 99, "ticker": "BRK-B", "title": "Berk"}}
PERCORSI = {"/files/company_tickers.json": (200, ELENCO), "/api/xbrl/companyfacts/CIK0000001234.json": (200, FATTI_SEC)}


class TestFornitore(unittest.TestCase):
    def test_trova_la_societa_e_filtra_i_fatti(self):
        richieste = []
        sec = Sec(cliente(PERCORSI, richieste), "")
        r = asyncio.run(sec.fatti("aaa", ("Revenues",)))
        self.assertEqual((r["cik"], r["nome"]), (1234, "Alfa Spa"))
        self.assertEqual(sorted(r["serie"]), ["Revenues", "dei:EntityCommonStockSharesOutstanding"])    # NonServe non c'è
        self.assertEqual([x["forma"] for x in r["serie"]["Revenues"]], ["10-K", "10-Q"])               # 8-K e senza valore scartati
        self.assertIsNone(r["serie"]["dei:EntityCommonStockSharesOutstanding"][0]["inizio"])
        # Intestazione dichiarata e generica: nessun dato personale.
        self.assertTrue(all(q.headers["user-agent"].startswith("patrimonio-locale") for q in richieste))

    def test_l_intestazione_si_puo_cambiare(self):
        richieste = []
        asyncio.run(Sec(cliente(PERCORSI, richieste), "  app-mia contatto  ").fatti("AAA", ("Revenues",)))
        self.assertEqual(richieste[0].headers["user-agent"], "app-mia contatto")

    def test_il_ticker_con_il_punto_si_cerca_con_il_trattino(self):
        sec = Sec(cliente({"/files/company_tickers.json": (200, ELENCO)}), "")
        self.assertEqual(asyncio.run(sec._societa("BRK.B")), (99, "Berk"))

    def test_societa_sconosciuta_o_senza_us_gaap_o_senza_pagina(self):
        self.assertIsNone(asyncio.run(Sec(cliente(PERCORSI), "").fatti("ZZZ", ("Revenues",))))
        estera = {"/files/company_tickers.json": (200, ELENCO),
                  "/api/xbrl/companyfacts/CIK0000001234.json": (200, {"facts": {"ifrs-full": {}}})}
        self.assertIsNone(asyncio.run(Sec(cliente(estera), "").fatti("AAA", ("Revenues",))))
        senza_pagina = {"/files/company_tickers.json": (200, ELENCO)}              # la pagina dei fatti dà 404
        self.assertIsNone(asyncio.run(Sec(cliente(senza_pagina), "").fatti("AAA", ("Revenues",))))

    def test_gli_errori_di_rete_sono_errori_del_fornitore(self):
        giu = {"/files/company_tickers.json": (503, {})}
        with self.assertRaises(ErroreFornitore):
            asyncio.run(Sec(cliente(giu), "").fatti("AAA", ("Revenues",)))

    def test_l_elenco_dei_ticker_si_scarica_una_volta_sola(self):
        richieste = []

        async def due_volte():
            sec = Sec(cliente(PERCORSI, richieste), "")
            await sec.fatti("AAA", ("Revenues",))
            await sec._societa("AAA")
        asyncio.run(due_volte())
        self.assertEqual(sum(1 for q in richieste if q.url.path == "/files/company_tickers.json"), 1)


if __name__ == "__main__":
    unittest.main()
