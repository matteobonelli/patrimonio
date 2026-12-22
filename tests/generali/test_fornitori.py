"""Test dei fornitori con risposte simulate (nessuna chiamata a Internet)."""
import asyncio
import json
import unittest
from datetime import date
from decimal import Decimal

import httpx

from app.fornitori import ErroreFornitore
from app.fornitori.bce import Bce
from app.fornitori.coingecko import CoinGecko
from app.fornitori.finnhub import Finnhub
from app.fornitori.kraken import Kraken
from app.fornitori.twelvedata import TwelveData
from app.fornitori.yahoo import Yahoo


def cliente(risposte: dict):
    """Client HTTP finto: `risposte` associa un pezzo di URL a (stato, corpo)."""
    def gestore(richiesta: httpx.Request) -> httpx.Response:
        for pezzo, (stato, corpo) in risposte.items():
            if pezzo in str(richiesta.url):
                return httpx.Response(stato, text=corpo if isinstance(corpo, str) else json.dumps(corpo))
        return httpx.Response(404, text="{}")
    return httpx.AsyncClient(transport=httpx.MockTransport(gestore))


def esegui(coroutine):
    return asyncio.run(coroutine)


class TestFinnhub(unittest.TestCase):
    def test_quotazione(self):
        f = Finnhub(cliente({"/quote": (200, {"c": 261.74, "d": 2.29, "dp": 0.88, "pc": 259.45, "t": 1582641000})}), "k")
        q = esegui(f.quotazione("AAPL"))
        self.assertEqual((q.prezzo, q.chiusura_prec), (Decimal("261.74"), Decimal("259.45")))
        self.assertEqual(q.ora.year, 2020)

    def test_simbolo_sconosciuto_o_fuori_piano(self):
        zeri = Finnhub(cliente({"/quote": (200, {"c": 0, "d": None, "dp": None, "pc": 0, "t": 0})}), "k")
        self.assertIsNone(esegui(zeri.quotazione("XXXX")))
        vietato = Finnhub(cliente({"/quote": (403, {"error": "You don't have access to this resource."})}), "k")
        self.assertIsNone(esegui(vietato.quotazione("ENI.MI")))

    def test_errori(self):
        for stato, attributo in ((401, "chiave"), (429, "limite"), (502, "rete")):
            f = Finnhub(cliente({"/quote": (stato, "{}")}), "k")
            with self.assertRaises(ErroreFornitore) as ctx:
                esegui(f.quotazione("AAPL"))
            self.assertTrue(getattr(ctx.exception, attributo))
        with self.assertRaises(ErroreFornitore) as ctx:
            esegui(Finnhub(cliente({}), "").quotazione("AAPL"))
        self.assertTrue(ctx.exception.chiave)

    def test_ricerca_e_stato(self):
        f = Finnhub(cliente({
            "/search": (200, {"count": 1, "result": [{"description": "APPLE INC", "displaySymbol": "AAPL", "symbol": "AAPL", "type": "Common Stock"}]}),
            "/stock/market-status": (200, {"exchange": "US", "holiday": None, "isOpen": True, "session": "regular", "t": 1, "timezone": "America/New_York"}),
        }), "k")
        self.assertEqual(esegui(f.cerca("apple", "US"))[0]["symbol"], "AAPL")
        self.assertEqual(esegui(f.stato_mercato()), {"aperto": True, "sessione": "regular", "festivita": None})


class TestTwelveData(unittest.TestCase):
    def test_cambio(self):
        t = TwelveData(cliente({"/quote": (200, {"symbol": "EUR/USD", "datetime": "2026-11-16", "timestamp": 1794830000,
                                                  "close": "1.10520", "previous_close": "1.10100", "is_market_open": True})}), "k")
        c = esegui(t.cambio("USD"))
        self.assertEqual((c.tasso, c.chiusura_prec, c.data), (Decimal("1.10520"), Decimal("1.10100"), "2026-11-16"))
        self.assertEqual(t.usate_oggi, 1)

    def test_chiusure(self):
        t = TwelveData(cliente({"/time_series": (200, {"meta": {"symbol": "AAPL"}, "status": "ok", "values": [
            {"datetime": "2026-11-13", "close": "358.70"}, {"datetime": "2026-11-12", "close": "354.88"}]})}), "k")
        self.assertEqual(esegui(t.chiusure("AAPL", date(2026, 11, 1), date(2026, 11, 13))),
                         {"2026-11-13": Decimal("358.70"), "2026-11-12": Decimal("354.88")})

    def test_errori_nel_corpo(self):
        for codice, attributo in ((429, "limite"), (401, "chiave"), (404, "non_trovato")):
            t = TwelveData(cliente({"/quote": (200, {"code": codice, "message": "errore", "status": "error"})}), "k")
            with self.assertRaises(ErroreFornitore) as ctx:
                esegui(t.cambio("USD"))
            self.assertTrue(getattr(ctx.exception, attributo))


class TestKraken(unittest.TestCase):
    COPPIE = {"error": [], "result": {
        "XXBTZEUR": {"wsname": "XBT/EUR", "base": "XXBT", "quote": "ZEUR", "status": "online"},
        "SOLEUR": {"wsname": "SOL/EUR", "base": "SOL", "quote": "ZEUR", "status": "online"},
        "ACAEUR": {"wsname": "ACA/EUR", "base": "ACA", "quote": "ZEUR", "status": "cancel_only"},
        "XXBTZUSD": {"wsname": "XBT/USD", "base": "XXBT", "quote": "ZUSD", "status": "online"}}}

    def test_coppie_in_euro(self):
        k = Kraken(cliente({"/AssetPairs": (200, self.COPPIE)}))
        coppie = esegui(k.coppie_eur())
        self.assertEqual(set(coppie), {"BTC", "SOL"})
        self.assertEqual(coppie["BTC"]["coppia"], "XXBTZEUR")

    def test_quotazioni(self):
        k = Kraken(cliente({"/Ticker": (200, {"error": [], "result": {
            "XXBTZEUR": {"c": ["58498.40000", "0.001"], "o": "59266.40000"}}})}))
        q = esegui(k.quotazioni(["XXBTZEUR"]))["XXBTZEUR"]
        self.assertEqual((q.prezzo, q.chiusura_prec), (Decimal("58498.4"), Decimal("59266.4")))

    def test_errore_e_storico(self):
        k = Kraken(cliente({"/Ticker": (200, {"error": ["EQuery:Unknown asset pair"]})}))
        with self.assertRaises(ErroreFornitore) as ctx:
            esegui(k.quotazioni(["NIENTE"]))
        self.assertTrue(ctx.exception.non_trovato)
        k = Kraken(cliente({"/OHLC": (200, {"error": [], "result": {"XXBTZEUR": [
            [1794700800, "1", "2", "0", "59267.5", "1", "1", 1]], "last": 1}})}))
        self.assertEqual(esegui(k.chiusure("XXBTZEUR", date(2026, 11, 1))), {"2026-11-15": Decimal("59267.5")})


def grafico_yahoo(simbolo, valuta, prezzo, prec, tempi=(), chiusure=()):
    """Risposta di /v8/finance/chart come quella reale (ridotta ai campi usati)."""
    return {"chart": {"error": None, "result": [{
        "meta": {"currency": valuta, "symbol": simbolo, "exchangeName": "GER", "fullExchangeName": "XETRA",
                 "regularMarketTime": 1794846967, "gmtoffset": 3600, "exchangeTimezoneName": "Europe/Berlin",
                 "regularMarketPrice": prezzo, "chartPreviousClose": prec, "longName": "Fondo Mondo All-World UCITS ETF"},
        "timestamp": list(tempi), "indicators": {"quote": [{"close": list(chiusure)}]}}]}}


class TestYahoo(unittest.TestCase):
    def test_dettagli(self):
        y = Yahoo(cliente({"/chart/MNDO.DE": (200, grafico_yahoo("MNDO.DE", "EUR", 169.08, 169.86))}))
        d = esegui(y.dettagli("MNDO.DE"))
        self.assertEqual((d.quotazione.prezzo, d.quotazione.chiusura_prec, d.valuta), (Decimal("169.08"), Decimal("169.86"), "EUR"))
        self.assertEqual((d.borsa, d.quotazione.ora.year), ("XETRA", 2026))

    def test_pence_convertiti_in_sterline(self):
        y = Yahoo(cliente({"/chart/OROX.L": (200, grafico_yahoo("OROX.L", "GBp", 5671.0, 5954.0))}))
        d = esegui(y.dettagli("OROX.L"))
        self.assertEqual((d.valuta, d.quotazione.prezzo, d.quotazione.chiusura_prec), ("GBP", Decimal("56.71"), Decimal("59.54")))

    def test_chiusure_nel_fuso_della_borsa(self):
        # Le barre giornaliere di Xetra sono datate alle 8:00 UTC; una chiusura mancante (None) si salta.
        y = Yahoo(cliente({"/chart/MNDO.DE": (200, grafico_yahoo(
            "MNDO.DE", "EUR", 169.08, 169.86, (1794470400, 1794556800, 1794816000), (171.42, None, 169.08)))}))
        self.assertEqual(esegui(y.chiusure("MNDO.DE", date(2026, 11, 12), date(2026, 11, 14))),
                         {"2026-11-12": Decimal("171.42")})

    def test_ricerca_solo_azioni_ed_etf(self):
        y = Yahoo(cliente({"/search": (200, {"quotes": [
            {"symbol": "MNDO.DE", "quoteType": "ETF", "longname": "Fondo Mondo All-World UCITS ETF"},
            {"symbol": "IE0000000001.SG", "quoteType": "MUTUALFUND", "longname": "Fondo Mondo"},
            {"symbol": "ENI.MI", "quoteType": "EQUITY", "shortname": "Eni S.p.A."}]})}))
        self.assertEqual([r["simbolo"] for r in esegui(y.cerca("mndo"))], ["MNDO.DE", "ENI.MI"])

    def test_errori(self):
        assente = Yahoo(cliente({"/chart/": (404, {"chart": {"result": None, "error": {
            "code": "Not Found", "description": "No data found, symbol may be delisted"}}})}))
        with self.assertRaises(ErroreFornitore) as ctx:
            esegui(assente.dettagli("NIENTE.MI"))
        self.assertTrue(ctx.exception.non_trovato)
        for stato, attributo in ((429, "limite"), (401, "rete"), (503, "rete")):
            with self.assertRaises(ErroreFornitore) as ctx:
                esegui(Yahoo(cliente({"/chart/": (stato, "{}")})).dettagli("MNDO.DE"))
            self.assertTrue(getattr(ctx.exception, attributo))
            self.assertFalse(ctx.exception.chiave)       # Yahoo non ha chiavi: mai «chiave non valida»
        with self.assertRaises(ErroreFornitore):
            esegui(Yahoo(cliente({}), attivo=False).dettagli("MNDO.DE"))


def trend_yahoo(*righe):
    """Risposta di quoteSummary?modules=earningsTrend (ridotta ai campi usati): righe = (periodo, fine, utile, analisti, ricavi)."""
    def riga(periodo, fine, utile, analisti, ricavi):
        return {"period": periodo, "endDate": fine,
                "earningsEstimate": {"avg": {"raw": utile}, "numberOfAnalysts": {"raw": analisti}},
                "revenueEstimate": {"avg": {"raw": ricavi}}}
    return {"quoteSummary": {"error": None, "result": [{"earningsTrend": {"trend": [riga(*r) for r in righe]}}]}}


BETA = trend_yahoo(("0q", "2026-12-31", 3.45, 6, 6.4e9), ("+1q", "2027-03-31", 3.94, 16, 7.4e9),
                        ("0y", "2026-12-31", 17.36, 22, 2.1e10), ("+1y", "2027-12-31", 32.66, 9, 4.0e10))
GAMMA = trend_yahoo(("0y", "2027-06-30", 14.80, 25, 1.1e10), ("+1y", "2028-06-30", 22.40, 24, 1.5e10))


class TestYahooStime(unittest.TestCase):
    ACCESSO = {"fc.yahoo.com": (404, ""), "getcrumb": (200, "AbCdEf12345")}

    def test_stime_lette(self):
        y = Yahoo(cliente({**self.ACCESSO, "quoteSummary/ALFX": (200, BETA)}))
        s = esegui(y.stime("ALFX"))
        self.assertEqual(s.periodi["+1y"].utile, Decimal("32.66"))
        self.assertEqual((s.periodi["+1y"].analisti, s.periodi["+1y"].fine), (9, date(2027, 12, 31)))
        self.assertEqual(s.periodi["+1y"].ricavi, Decimal("4E+10"))

    def test_anno_di_riferimento(self):
        oggi = date(2026, 11, 19)
        beta = esegui(Yahoo(cliente({**self.ACCESSO, "quoteSummary/ALFX": (200, BETA)})).stime("ALFX"))
        # Anno solare: il 2026 finisce tra sei settimane, si usa il 2027.
        self.assertEqual(beta.anno_di_riferimento(oggi).fine, date(2027, 12, 31))
        gamma = esegui(Yahoo(cliente({**self.ACCESSO, "quoteSummary/BETX": (200, GAMMA)})).stime("BETX"))
        # Anno fiscale a giugno: quello in corso finisce tra 7 mesi, si usa quello.
        self.assertEqual(gamma.anno_di_riferimento(oggi).utile, Decimal("14.80"))
        self.assertIsNone(gamma.anno_di_riferimento(date(2028, 1, 1)))

    def test_valori_mancanti(self):
        # ZETX: pochi analisti, utile senza dato; non deve rompersi.
        d = {"quoteSummary": {"result": [{"earningsTrend": {"trend": [
            {"period": "0y", "endDate": "2027-06-30", "earningsEstimate": {}, "revenueEstimate": {"avg": {"raw": 2.4e9}}},
            {"period": "-1y", "endDate": "2026-06-30"}]}}]}}
        p = esegui(Yahoo(cliente({**self.ACCESSO, "quoteSummary/ZETX": (200, d)})).stime("ZETX")).periodi
        self.assertEqual(list(p), ["0y"])
        self.assertEqual((p["0y"].utile, p["0y"].analisti, p["0y"].ricavi), (None, 0, Decimal("2.4E+9")))

    def test_formato_cambiato_o_simbolo_sconosciuto(self):
        for corpo in ({"altro": 1}, {"quoteSummary": {"result": None, "error": {"description": "Quote not found"}}},
                      {"quoteSummary": {"result": [{"earningsTrend": {"trend": []}}]}}):
            with self.assertRaises(ErroreFornitore) as ctx:
                esegui(Yahoo(cliente({**self.ACCESSO, "quoteSummary/X": (200, corpo)})).stime("X"))
            self.assertTrue(ctx.exception.non_trovato)
        # Risposta con periodi che non conosciamo: errore di rete (riprovare più tardi), non «simbolo non trovato».
        sconosciuti = trend_yahoo(("-5y", "2020-12-31", 1, 1, 1))
        with self.assertRaises(ErroreFornitore) as ctx:
            esegui(Yahoo(cliente({**self.ACCESSO, "quoteSummary/X": (200, sconosciuti)})).stime("X"))
        self.assertTrue(ctx.exception.rete)

    def test_accesso_negato_o_spento(self):
        # Il crumb che arriva come pagina HTML (Yahoo che blocca) non va usato.
        html = Yahoo(cliente({"fc.yahoo.com": (404, ""), "getcrumb": (200, "<html>Too Many Requests</html>")}))
        with self.assertRaises(ErroreFornitore) as ctx:
            esegui(html.stime("ALFX"))
        self.assertTrue(ctx.exception.rete)
        with self.assertRaises(ErroreFornitore):
            esegui(Yahoo(cliente({}), attivo=False).stime("ALFX"))

    def test_crumb_scaduto_si_rinnova_una_volta(self):
        chiamate = {"crumb": 0, "stime": 0}

        def gestore(r: httpx.Request) -> httpx.Response:
            url = str(r.url)
            if "getcrumb" in url:
                chiamate["crumb"] += 1
                return httpx.Response(200, text=f"crumb{chiamate['crumb']}")
            if "quoteSummary" in url:
                chiamate["stime"] += 1
                if "crumb=crumb1" in url:
                    return httpx.Response(401, text="{}")
                return httpx.Response(200, json=BETA)
            return httpx.Response(404, text="")
        y = Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)))
        s = esegui(y.stime("ALFX"))
        self.assertEqual(s.periodi["+1y"].utile, Decimal("32.66"))
        self.assertEqual(chiamate, {"crumb": 2, "stime": 2})

    def test_crumb_chiesto_senza_accept_json(self):
        # Yahoo risponde 406 al crumb se la richiesta dichiara «Accept: application/json» (verificato dal vivo il 19/11/2026).
        def gestore(r: httpx.Request) -> httpx.Response:
            if "getcrumb" in str(r.url):
                return httpx.Response(406 if "json" in r.headers.get("accept", "") else 200, text="valido")
            return httpx.Response(200, json=BETA) if "quoteSummary" in str(r.url) else httpx.Response(404, text="")
        s = esegui(Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore))).stime("ALFX"))
        self.assertEqual(s.periodi["0y"].utile, Decimal("17.36"))

    def test_crumb_riusato(self):
        chiamate = {"crumb": 0}

        def gestore(r: httpx.Request) -> httpx.Response:
            if "getcrumb" in str(r.url):
                chiamate["crumb"] += 1
                return httpx.Response(200, text="unico")
            return httpx.Response(200, json=BETA) if "quoteSummary" in str(r.url) else httpx.Response(404, text="")

        async def due():
            y = Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)))
            await y.stime("ALFX")
            await y.stime("BETX")
        esegui(due())
        self.assertEqual(chiamate["crumb"], 1)


class TestCoinGeckoEBce(unittest.TestCase):
    def test_coingecko(self):
        c = CoinGecko(cliente({
            "/search": (200, {"coins": [{"id": "bitcoin", "name": "Bitcoin", "symbol": "BTC", "market_cap_rank": 1}]}),
            "/simple/price": (200, {"pepe": {"eur": 3.44e-06, "eur_24h_change": -5.0, "last_updated_at": 1794830425}}),
            "/market_chart": (200, {"prices": [[1794700800000, 58166.67], [1794787200000, 59235.93], [1794830350000, 58425.96]]}),
        }))
        self.assertEqual(esegui(c.cerca("bitcoin")), [{"id": "bitcoin", "nome": "Bitcoin", "sigla": "BTC", "rango": 1}])
        q = esegui(c.quotazioni(["pepe"]))["pepe"]
        self.assertEqual(q.prezzo, Decimal("0.00000344"))
        self.assertAlmostEqual(float(q.chiusura_prec), 3.44e-06 / 0.95, places=12)
        self.assertEqual(esegui(c.chiusure("bitcoin", 5)), {"2026-11-14": Decimal("58166.67"), "2026-11-15": Decimal("59235.93")})

    def test_bce(self):
        b = Bce(cliente({"/v1/": (200, {"base": "EUR", "rates": {"2026-11-12": {"USD": 1.1081}, "2026-11-13": {"USD": 1.1052}}})}))
        self.assertEqual(esegui(b.intervallo(date(2026, 11, 12), date(2026, 11, 16), ["USD"])),
                         {"2026-11-12": {"USD": Decimal("1.1081")}, "2026-11-13": {"USD": Decimal("1.1052")}})


if __name__ == "__main__":
    unittest.main()
