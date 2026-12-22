"""Test delle stime degli analisti: fiducia, scarto dalla forchetta salvata, salvataggio, aggiornamento e API (senza Internet)."""
import asyncio
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx

from app import db
from app.titoli import stime
from app.config import cfg
from app.fornitori.yahoo import Yahoo

OGGI = date(2026, 11, 19)
JSON = {"Content-Type": "application/json"}


def riga(utile, analisti=10, giorno="2026-11-19", ricavi="", periodo="+1y", fine="2027-12-31", analisti_ricavi=0, azioni=""):
    return {"periodo": periodo, "fine": fine, "giorno": giorno, "utile": utile, "ricavi": ricavi, "analisti": analisti,
            "analisti_ricavi": analisti_ricavi, "azioni": azioni}


class TestFiducia(unittest.TestCase):
    def test_gradini_dal_numero_di_analisti(self):
        for analisti, atteso in ((25, "alta"), (10, "alta"), (9, "media"), (3, "media"), (2, "bassa"), (0, "bassa")):
            with self.subTest(analisti=analisti):
                self.assertEqual(stime.fiducia(analisti, Decimal("5")), atteso)

    def test_in_perdita_si_contano_gli_analisti_dei_ricavi_e_non_si_supera_media(self):
        for utile in (None, Decimal("0"), Decimal("-2.10")):
            with self.subTest(utile=utile):
                self.assertEqual(stime.fiducia(30, utile), "bassa")                       # nessun analista dei ricavi
                self.assertEqual(stime.fiducia(2, utile, analisti_ricavi=18), "media")    # ZETX: 18 sui ricavi, 2 sull'utile
                self.assertEqual(stime.fiducia(2, utile, analisti_ricavi=2), "bassa")


class TestValutazione(unittest.TestCase):
    def test_scarto_dalla_stima_salvata(self):
        # Delta: forchetta su 13,40 $, consenso oggi 14,78 $ (+10,3%): da rivedere.
        v = stime.valuta(riga("14.7802", 25, fine="2027-06-30", periodo="0y"), "13.40", OGGI)
        self.assertEqual((v["fiducia"], v["da_rivedere"], v["variazione_pct"]), ("alta", True, 10.3))
        # Beta: 32,25 contro 32,66 (+1,3%): a posto.
        v = stime.valuta(riga("32.65896", 9), "32.25", OGGI)
        self.assertEqual((v["fiducia"], v["da_rivedere"], v["variazione_pct"]), ("media", False, 1.3))

    def test_calo_oltre_la_soglia_conta_come_scarto(self):
        self.assertTrue(stime.valuta(riga("8"), "10", OGGI)["da_rivedere"])           # -20%
        self.assertFalse(stime.valuta(riga("9.5"), "10", OGGI)["da_rivedere"])        # -5%

    def test_senza_forchetta_o_in_perdita_non_si_confronta(self):
        sconosciuta = stime.valuta(riga("312.00", 21), None, OGGI)
        self.assertEqual((sconosciuta["variazione_pct"], sconosciuta["da_rivedere"]), (None, False))
        perdita = stime.valuta(riga("-2.10", 2, ricavi="2800000000"), "6.9", OGGI)      # senza analisti dei ricavi né azioni
        self.assertEqual((perdita["fiducia"], perdita["da_rivedere"], perdita["ricavi"]), ("bassa", False, 2800000000.0))
        self.assertTrue(perdita["note"])

    def test_titolo_in_perdita_conta_gli_analisti_dei_ricavi_e_confronta_i_ricavi_per_azione(self):
        # ZETX: 2 analisti sull'utile, 18 sui ricavi; 2,8 mld di ricavi su 500 mln di azioni = 5,60 per azione.
        v = stime.valuta(riga("-2.10", 2, ricavi="2800000000", analisti_ricavi=18, azioni="500000000"), "5.60", OGGI)
        self.assertEqual((v["analisti"], v["analisti_su"], v["fiducia"]), (18, "ricavi", "media"))
        self.assertEqual((v["variazione_pct"], v["da_rivedere"]), (0.0, False))
        piu_alti = stime.valuta(riga("-2.10", 2, ricavi="3500000000", analisti_ricavi=18, azioni="500000000"), "5.60", OGGI)
        self.assertTrue(piu_alti["da_rivedere"])                                           # +25%
        con_utile = stime.valuta(riga("5", 12, analisti_ricavi=3), None, OGGI)
        self.assertEqual((con_utile["analisti"], con_utile["analisti_su"]), (12, "utile"))

    def test_stima_vecchia(self):
        self.assertFalse(stime.valuta(riga("5", giorno="2026-11-12"), None, OGGI)["vecchia"])     # 7 giorni: ancora buona
        v = stime.valuta(riga("5", giorno="2026-11-11"), None, OGGI)
        self.assertTrue(v["vecchia"])
        self.assertTrue(v["note"])
        self.assertIsNone(stime.valuta(None, "5", OGGI))


def yahoo_finto(trend_per_simbolo: dict, bloccato: bool = False):
    """Yahoo con risposte simulate: ogni simbolo ha la sua lista di righe (periodo, fine, utile, analisti, ricavi)."""
    def gestore(r: httpx.Request) -> httpx.Response:
        url = str(r.url)
        if "getcrumb" in url:
            return httpx.Response(200, text="chiavino")
        if "quoteSummary/" in url:
            if bloccato:
                return httpx.Response(429, text="{}")
            simbolo = url.split("quoteSummary/")[1].split("?")[0]
            if simbolo not in trend_per_simbolo:
                return httpx.Response(404, text="{}")
            righe = [{"period": p, "endDate": f, "earningsEstimate": {"avg": {"raw": u}, "numberOfAnalysts": {"raw": a}},
                      "revenueEstimate": {"avg": {"raw": rv}}} for p, f, u, a, rv in trend_per_simbolo[simbolo]]
            return httpx.Response(200, json={"quoteSummary": {"error": None, "result": [{"earningsTrend": {"trend": righe}}]}})
        return httpx.Response(404, text="")
    return Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)))


DATI = {
    "ALFX": [("0y", "2026-12-31", 17.36, 22, 2.1e10), ("+1y", "2027-12-31", 32.66, 9, 4.0e10)],
    "BETX": [("0y", "2027-06-30", 14.80, 25, 1.1e10)],
    "ZETX": [("0y", "2027-06-30", -2.10, 2, 2.8e9)],
}


class TestAggiornamento(unittest.TestCase):
    def setUp(self):
        self._cartella = tempfile.TemporaryDirectory()
        self._vecchio = cfg.percorso_db
        cfg.percorso_db = Path(self._cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            for ident, nome, simbolo, classe in ((1, "Beta", "ALFX", "azione"), (2, "Delta", "BETX", "azione"),
                                                 (3, "ZETX", "ZETX", "azione"), (4, "ETF mondo", "MNDO.DE", "etf"),
                                                 (5, "Sconosciuta", "NOSUCH", "azione")):
                con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, simbolo, fonte, valuta, creato_il)
                               VALUES (?, ?, ?, ?, ?, 'finnhub', 'USD', '2026-11-01')""", (ident, classe, nome, simbolo, simbolo, ))
            con.execute("""INSERT INTO valore_equo (strumento_id, base, multiplo_basso, multiplo_alto, data)
                           VALUES (2, '12.00', '18.0', '22', '2026-11-15')""")

    def tearDown(self):
        cfg.percorso_db = self._vecchio
        self._cartella.cleanup()

    def test_aggiorna_salva_e_segnala_gli_errori_senza_fermarsi(self):
        with db.apri() as con:
            esito = asyncio.run(stime.aggiorna(con, yahoo_finto(DATI), OGGI))
            salvate = stime.per_strumento(con, OGGI)
        self.assertEqual(sorted(esito["aggiornati"]), ["Beta", "Delta", "ZETX"])
        self.assertEqual([e["nome"] for e in esito["errori"]], ["Sconosciuta"])        # l'ETF non è un'azione: nemmeno provato
        self.assertEqual(salvate[1]["utile"], 32.66)                                   # anno solare: si usa il 2027
        self.assertEqual((salvate[2]["fiducia"], salvate[2]["da_rivedere"]), ("alta", True))
        self.assertEqual((salvate[3]["fiducia"], salvate[3]["ricavi"]), ("bassa", 2.8e9))

    def test_secondo_scarico_sovrascrive(self):
        nuovi = {**DATI, "ALFX": [("+1y", "2027-12-31", 25.0, 12, 4.1e10)]}
        with db.apri() as con:
            asyncio.run(stime.aggiorna(con, yahoo_finto(DATI), OGGI))
            asyncio.run(stime.aggiorna(con, yahoo_finto(nuovi), date(2026, 11, 20)))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM stime_analisti WHERE strumento_id = 1").fetchone()[0], 1)
            self.assertEqual(stime.per_strumento(con, date(2026, 11, 20))[1]["utile"], 25.0)

    def test_errore_di_yahoo_non_cancella_la_stima_precedente(self):
        with db.apri() as con:
            asyncio.run(stime.aggiorna(con, yahoo_finto(DATI), OGGI))
            esito = asyncio.run(stime.aggiorna(con, yahoo_finto(DATI, bloccato=True), date(2026, 11, 21)))
            self.assertTrue(esito["errori"] and not esito["aggiornati"])
            salvate = stime.per_strumento(con, date(2026, 11, 21))
        self.assertEqual(salvate[1]["utile"], 32.66)                                   # resta quella di prima, ma si vede che è più vecchia
        self.assertEqual(salvate[1]["eta_giorni"], 2)

    def test_consenso_di_riferimento_evita_il_falso_allarme(self):
        # Omega: base 13,21 = consenso 16,51 meno il 20% di prudenza. Con il consenso di oggi (17,41) il confronto
        # giusto è con 16,51 (+5,4%), non con 13,21 (+31,8%).
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, simbolo, fonte, valuta, creato_il)
                           VALUES (9, 'azione', 'Omega', 'OMGX', 'OMGX', 'finnhub', 'USD', '2026-11-01')""")
            con.execute("""INSERT INTO valore_equo (strumento_id, base, multiplo_basso, multiplo_alto, data)
                           VALUES (9, '13.21', '15', '25', '2026-11-19')""")
            asyncio.run(stime.aggiorna(con, yahoo_finto({**DATI, "OMGX": [("0y", "2027-01-31", 3.5, 50, 2e11), ("+1y", "2028-01-31", 17.40528, 55, 3e11)]}), OGGI))
            senza = stime.per_strumento(con, OGGI)[9]
            self.assertEqual((senza["variazione_pct"], senza["da_rivedere"]), (31.8, True))
            con.execute("UPDATE valore_equo SET consenso_rif = '16.51' WHERE strumento_id = 9")
            con_rif = stime.per_strumento(con, OGGI)[9]
        self.assertEqual((con_rif["variazione_pct"], con_rif["da_rivedere"]), (5.4, False))

if __name__ == "__main__":
    unittest.main()
