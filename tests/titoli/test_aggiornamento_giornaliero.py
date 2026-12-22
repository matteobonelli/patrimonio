"""Test dell'aggiornamento giornaliero delle stime degli analisti (senza Internet)."""
import asyncio
import tempfile
import unittest
from datetime import date
from pathlib import Path

import httpx

from app import db
from app.titoli import aggiornamento_giornaliero, stime
from app.config import cfg
from app.fornitori.yahoo import Yahoo

OGGI = date(2026, 11, 19)


def yahoo_finto(dati_per_simbolo, serie_per_simbolo):
    """Yahoo finto: per ogni simbolo (P/E atteso, capitalizzazione), la serie dei P/E, le stime annue e il trimestre."""
    def gestore(r: httpx.Request) -> httpx.Response:
        url = str(r.url)
        if "getcrumb" in url:
            return httpx.Response(200, text="chiavino")
        if "/finance/timeseries/" in url:
            simbolo = url.split("/finance/timeseries/")[1].split("?")[0]
            punti = [{"asOfDate": g, "reportedValue": {"raw": v}} for g, v in serie_per_simbolo.get(simbolo, [])]
            return httpx.Response(200, json={"timeseries": {"result": [{"quarterlyForwardPeRatio": punti}]}})
        if "quoteSummary/" in url:
            simbolo = url.split("quoteSummary/")[1].split("?")[0]
            if simbolo not in dati_per_simbolo:
                return httpx.Response(404, text="{}")
            pe, cap, utile, trimestre = dati_per_simbolo[simbolo]
            dettaglio = {}
            if pe is not None:
                dettaglio["forwardPE"] = {"raw": pe}
            if cap is not None:
                dettaglio["marketCap"] = {"raw": cap}
            if "earningsTrend" in url:
                righe = [{"period": "0q", "endDate": trimestre, "earningsEstimate": {"avg": {"raw": 3.0}, "numberOfAnalysts": {"raw": 9}}},
                         {"period": "+1y", "endDate": "2027-12-31", "earningsEstimate": {"avg": {"raw": utile}, "numberOfAnalysts": {"raw": 12}},
                          "revenueEstimate": {"avg": {"raw": 1e9}}}]
                return httpx.Response(200, json={"quoteSummary": {"error": None, "result": [{"earningsTrend": {"trend": righe},
                                                                                              "summaryDetail": dettaglio}]}})
            return httpx.Response(200, json={"quoteSummary": {"error": None, "result": [{"summaryDetail": dettaglio}]}})
        return httpx.Response(404, text="")
    return Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)))


SERIE = [("2025-09-30", 20.0), ("2025-12-31", 22.0), ("2026-03-31", 24.0), ("2026-06-30", 26.0), ("2026-09-30", 28.0)]     # media 24
DATI = {"ALFX": (11.0, 4e9, 32.66, "2026-12-31"), "DDXX": (11.2, 5e9, 0, ""), "EEXX": (9.5, 8e9, 0, ""), "FFXX": (8.0, 2e9, 0, "")}


def prepara():
    with db.apri() as con:
        con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, simbolo, fonte, valuta, creato_il)
                       VALUES (1, 'azione', 'Beta', 'ALFX', 'ALFX', 'finnhub', 'USD', '2026-11-01')""")


class TestGiornaliero(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self._vecchio = cfg.percorso_db
        cfg.percorso_db = Path(self._cartella.name) / "prova.db"
        db.inizializza()
        prepara()

    def tearDown(self):
        cfg.percorso_db = self._vecchio
        self._cartella.cleanup()

    def esegui(self, giorno=OGGI, dati=None):
        yahoo = yahoo_finto(DATI if dati is None else dati, {"ALFX": SERIE})
        return asyncio.run(aggiornamento_giornaliero.aggiorna_tutto(yahoo, giorno, db.apri))

    def test_salva_le_stime(self):
        esito = self.esegui()
        self.assertEqual(esito, {"stime": esito["stime"]})                 # niente più multipli proposti
        self.assertEqual(esito["stime"]["errori"], [])
        with db.apri() as con:
            self.assertEqual(stime.per_strumento(con, OGGI)[1]["utile"], 32.66)

    def test_non_ricalcola_le_vecchie_forchette(self):
        with db.apri() as con:
            con.execute("""INSERT INTO valore_equo (strumento_id, base, multiplo_basso, multiplo_alto, data)
                           VALUES (1, '21.50', '18', '25', '2026-01-01')""")
        self.esegui()
        with db.apri() as con:
            self.assertEqual(tuple(con.execute("SELECT base, multiplo_basso, multiplo_alto FROM valore_equo").fetchone()), ("21.50", "18", "25"))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM valore_equo_storico").fetchone()[0], 0)

    def test_errore_di_yahoo_non_cancella_le_stime_salvate(self):
        self.esegui()
        esito = self.esegui(date(2026, 11, 28), {})                   # Yahoo non conosce più nessun simbolo
        self.assertTrue(esito["stime"]["errori"])
        with db.apri() as con:
            self.assertEqual(stime.per_strumento(con, OGGI)[1]["utile"], 32.66)


if __name__ == "__main__":
    unittest.main()
