"""Test del P/E dei concorrenti calcolato come quello del titolo (prezzo ÷ utile atteso dell'anno di riferimento) e delle
stime sui ricavi per un titolo in perdita (senza Internet)."""
import asyncio
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx

from app import db
from app.titoli import aggiornamento_giornaliero, stime
from app.config import cfg
from app.fornitori.yahoo import Yahoo, leggi_stime

OGGI = date(2026, 11, 19)


def risposta(prezzo, capitalizzazione, righe, azioni=None, forward_pe=None, moneta="USD", moneta_conti="USD"):
    """Un quoteSummary di Yahoo con tutti i blocchi: righe = (periodo, fine, utile, analisti_utile, ricavi, analisti_ricavi)."""
    trend = [{"period": p, "endDate": f, "earningsEstimate": {"avg": {"raw": u}, "numberOfAnalysts": {"raw": a}},
              "revenueEstimate": {"avg": {"raw": rv}, "numberOfAnalysts": {"raw": ar}}} for p, f, u, a, rv, ar in righe]
    dettaglio = {"marketCap": {"raw": capitalizzazione}}
    if forward_pe is not None:
        dettaglio["forwardPE"] = {"raw": forward_pe}
    blocchi = {"summaryDetail": dettaglio, "price": {"regularMarketPrice": {"raw": prezzo}, "currency": moneta},
               "financialData": {"financialCurrency": moneta_conti}, "earningsTrend": {"trend": trend}}
    if azioni is not None:
        blocchi["defaultKeyStatistics"] = {"sharesOutstanding": {"raw": azioni}}
    return {"quoteSummary": {"error": None, "result": [blocchi]}}


def yahoo_finto(dati):
    def gestore(r: httpx.Request) -> httpx.Response:
        url = str(r.url)
        if "getcrumb" in url:
            return httpx.Response(200, text="chiavino")
        if "/finance/timeseries/" in url:
            return httpx.Response(200, json={"timeseries": {"result": []}})
        if "quoteSummary/" in url:
            simbolo = url.split("quoteSummary/")[1].split("?")[0]
            if simbolo not in dati:
                return httpx.Response(404, text="{}")
            return httpx.Response(200, json=dati[simbolo])
        return httpx.Response(404, text="")
    return Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)))


class TestLetturaStime(unittest.TestCase):
    def test_analisti_dei_ricavi_e_azioni(self):
        d = risposta(15.0, 6.5e9, [("0y", "2027-06-30", -2.10, 2, 2.8e9, 18)], azioni=500000000)
        s = leggi_stime("ZETX", d)
        self.assertEqual((s.periodi["0y"].analisti, s.periodi["0y"].analisti_ricavi), (2, 18))
        self.assertEqual(s.azioni, Decimal("500000000"))

    def test_senza_azioni_e_senza_analisti_dei_ricavi(self):
        d = {"quoteSummary": {"error": None, "result": [{"earningsTrend": {"trend": [
            {"period": "0y", "endDate": "2027-06-30", "earningsEstimate": {"avg": {"raw": 1.0}, "numberOfAnalysts": {"raw": 5}}}]}}]}}
        s = leggi_stime("X", d)
        self.assertEqual((s.periodi["0y"].analisti_ricavi, s.azioni), (0, None))


class TestDatiDiMercato(unittest.TestCase):
    def test_pe_su_utile_dello_stesso_anno_di_riferimento_non_su_quello_di_yahoo(self):
        # DDXX ha l'anno fiscale ad agosto: il 2027 finisce tra 9 mesi, quindi è l'anno di riferimento (utile 17,69).
        # Il «forwardPE» di Yahoo (11,6) è calcolato sull'anno dopo (22,17): non confrontabile con quello di Beta.
        d = risposta(257.28, 26.5e9, [("0y", "2027-08-31", 17.69175, 9, 4.48e10, 7), ("+1y", "2028-08-31", 22.16809, 9, 5.2e10, 7)],
                     forward_pe=11.6)
        m = asyncio.run(yahoo_finto({"DDXX": d}).dati_di_mercato("DDXX", OGGI))
        self.assertAlmostEqual(float(m.pe), 257.28 / 17.69175, places=4)
        self.assertAlmostEqual(float(m.ps), 26.5e9 / 4.48e10, places=4)
        self.assertEqual(m.fine_anno, date(2027, 8, 31))

    def test_in_perdita_niente_pe_ma_ps_e_azioni(self):
        d = risposta(15.435, 6.55e9, [("0y", "2027-06-30", -2.10, 2, 2.8e9, 18)], forward_pe=57.0)
        m = asyncio.run(yahoo_finto({"ZETX": d}).dati_di_mercato("ZETX", OGGI))
        self.assertIsNone(m.pe)                                         # il forwardPE di Yahoo (57) guarda un altro anno: non si usa
        self.assertAlmostEqual(float(m.ps), 6.55e9 / 2.8e9, places=4)
        self.assertAlmostEqual(float(m.azioni), 6.55e9 / 15.435, places=0)

    def test_ricavi_in_altra_valuta_niente_ps(self):
        d = risposta(367.8, 1.9e12, [("0y", "2027-12-31", 17.5, 11, 5.58e12, 40)], moneta="USD", moneta_conti="TWD")
        m = asyncio.run(yahoo_finto({"TSM": d}).dati_di_mercato("TSM", OGGI))
        self.assertIsNone(m.ps)
        self.assertAlmostEqual(float(m.pe), 367.8 / 17.5, places=3)

    def test_senza_stime_si_ripiega_su_forward_pe(self):
        d = {"quoteSummary": {"error": None, "result": [{"summaryDetail": {"forwardPE": {"raw": 12.5}, "marketCap": {"raw": 1e9}}}]}}
        m = asyncio.run(yahoo_finto({"X": d}).dati_di_mercato("X", OGGI))
        self.assertEqual(m.pe, Decimal("12.5"))


# ZETX (in perdita) con tre concorrenti; ricavi 2,4 mld su 400 mln di azioni = 6 per azione.
DATI = {
    "ZETX": risposta(15.0, 6.0e9, [("0q", "2026-12-31", -0.4, 2, 5e8, 15), ("0y", "2027-06-30", -1.6, 2, 2.4e9, 18)], azioni=400e6),
    "AAA": risposta(10.0, 4e9, [("0y", "2027-12-31", -1.0, 3, 1.0e9, 10)]),       # P/S 4
    "BBB": risposta(10.0, 6e9, [("0y", "2027-12-31", -1.0, 3, 2.0e9, 10)]),       # P/S 3
    "CCC": risposta(10.0, 10e9, [("0y", "2027-12-31", -1.0, 3, 2.0e9, 10)]),      # P/S 5
}


class TestZetxAutomatico(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self._vecchio = cfg.percorso_db
        cfg.percorso_db = Path(self._cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, simbolo, fonte, valuta, creato_il)
                           VALUES (1, 'azione', 'ZETX', 'ZETX', 'ZETX', 'finnhub', 'USD', '2026-11-01')""")
            con.execute("""INSERT INTO valore_equo (strumento_id, base, multiplo_basso, multiplo_alto, data)
                           VALUES (1, '5.60', '2.6', '5.2', '2026-11-15')""")

    def tearDown(self):
        cfg.percorso_db = self._vecchio
        self._cartella.cleanup()

    def test_la_scheda_mostra_gli_analisti_dei_ricavi(self):
        asyncio.run(aggiornamento_giornaliero.aggiorna_tutto(yahoo_finto(DATI), OGGI, db.apri))
        with db.apri() as con:
            v = stime.per_strumento(con, OGGI)[1]
        self.assertEqual((v["analisti"], v["analisti_su"], v["fiducia"]), (18, "ricavi", "media"))


if __name__ == "__main__":
    unittest.main()
