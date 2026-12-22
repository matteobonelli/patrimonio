"""Test della ricerca di azioni ed ETF con risposte simulate di Finnhub."""
import asyncio
import json
import unittest

import httpx

from app.config import cfg
from app.aggiornamenti.mercato import Mercato


def finnhub_finto(per_borsa: dict, prezzi: dict, yahoo: list | None = None):
    """`per_borsa`: risultati di /search con («US») e senza («») filtro. `prezzi`: simboli che hanno un prezzo.
    `yahoo`: risultati della ricerca di Yahoo Finance, come (simbolo, nome, tipo)."""
    def gestore(richiesta: httpx.Request) -> httpx.Response:
        parametri = richiesta.url.params
        if "yahoo" in richiesta.url.host:
            return httpx.Response(200, text=json.dumps({"quotes": [
                {"symbol": s, "longname": d, "quoteType": t} for s, d, t in (yahoo or [])]}))
        if richiesta.url.path.endswith("/search"):
            risultati = per_borsa.get(parametri.get("exchange", ""), [])
            return httpx.Response(200, text=json.dumps({"count": len(risultati), "result": [
                {"symbol": s, "displaySymbol": s, "description": d, "type": t} for s, d, t in risultati]}))
        if richiesta.url.path.endswith("/quote"):
            prezzo = prezzi.get(parametri.get("symbol"), 0)
            return httpx.Response(200, text=json.dumps({"c": prezzo, "pc": prezzo, "t": 1794848000 if prezzo else 0}))
        return httpx.Response(404, text="{}")
    return httpx.AsyncClient(transport=httpx.MockTransport(gestore))


class TestRicercaTitoli(unittest.TestCase):
    def setUp(self):
        self._chiave, self._yahoo = cfg.finnhub_key, cfg.yahoo_attivo
        cfg.finnhub_key = "chiave-di-prova"
        cfg.yahoo_attivo = False        # questi test riguardano la sola Finnhub; Yahoo ha i suoi più sotto

    def tearDown(self):
        cfg.finnhub_key, cfg.yahoo_attivo = self._chiave, self._yahoo

    def cerca(self, testo, per_borsa, prezzi=None, yahoo=None):
        async def esegui():
            async with finnhub_finto(per_borsa, prezzi or {}, yahoo) as http:
                return (await Mercato(http).cerca_titoli(testo))["risultati"]
        return asyncio.run(esegui())

    def test_con_yahoo_i_titoli_europei_hanno_il_prezzo_automatico(self):
        cfg.yahoo_attivo = True
        r = self.cerca("MNDO", {"US": [], "": [("MNDO.DE", "Fondo Mondo All-World", "ETP")]}, yahoo=[
            ("MNDO.DE", "Fondo Mondo All-World UCITS ETF", "ETF"), ("MNDO.MI", "Fondo Mondo All-World UCITS ETF", "ETF"),
            ("MNDOD.XD", "Fondo Mondo All-World UCITS ETF", "ETF"), ("VEU", "Fondo Mondo All-World ex-US", "ETF")])
        # Nessun doppione di MNDO.DE; Milano prima di Xetra; né borse sconosciute né titoli USA da Yahoo.
        self.assertEqual([x["simbolo"] for x in r], ["MNDO.MI", "MNDO.DE"])
        self.assertTrue(all(x["fonte"] == "yahoo" and x["disponibile"] and x["classe"] == "etf" for x in r))
        self.assertEqual((r[1]["borsa"], r[1]["valuta"]), ("Xetra", "EUR"))
        # Le borse non europee restano a prezzo manuale.
        r = self.cerca("7203", {"US": [], "": [("7203.T", "Toyota Motor Corp", "Common Stock")]}, yahoo=[])
        self.assertEqual((r[0]["fonte"], r[0]["disponibile"]), ("manuale", False))

    def test_isin_di_un_etf_europeo_non_viene_spacciato_per_americano(self):
        # Finnhub, cercando per ISIN, restituisce la quotazione di Londra anche col filtro «US».
        r = self.cerca("IE0000000001", {"US": [("VWRA.L", "Fondo Mondo All-World UCITS ETF", "ETP")], "": []})
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["disponibile"], r[0]["fonte"], r[0]["borsa"], r[0]["valuta"], r[0]["isin"]),
                         (False, "manuale", "Londra", "GBP", "IE0000000001"))

    def test_classe_di_azioni_usa_con_il_punto(self):
        r = self.cerca("BRK.B", {"US": [("BRK.B", "Berkshire Hathaway Inc", "Common Stock")], "": []})
        self.assertEqual((r[0]["disponibile"], r[0]["borsa"], r[0]["valuta"], r[0]["simbolo"]), (True, "USA", "USD", "BRK.B"))
        # Una lettera che coincide con una borsa: è americana se Finnhub ne ha il prezzo.
        r = self.cerca("MKC.V", {"US": [("MKC.V", "McCormick & Co (voting)", "Common Stock")], "": []}, {"MKC.V": 70.5})
        self.assertTrue(r[0]["disponibile"])

    def test_la_sigla_esatta_viene_prima_dei_risultati_approssimativi(self):
        r = self.cerca("ENI", {
            "US": [("LNG", "Cheniere Energy Inc", "Common Stock"), ("GENI", "Genius Sports Ltd", "Common Stock")],
            "": [("LNG", "Cheniere Energy Inc", "Common Stock"), ("ENI.DE", "Eni SpA", "Common Stock"),
                 ("ENI.MI", "Eni SpA", "Common Stock"), ("ENI.XX", "Eni SpA", "Common Stock")]})
        self.assertEqual([x["sigla"] for x in r], ["ENI.MI", "ENI.DE", "ENI.XX", "LNG", "GENI"])
        self.assertEqual((r[0]["borsa"], r[0]["valuta"], r[0]["disponibile"]), ("Borsa Italiana", "EUR", False))
        self.assertEqual(r[2]["borsa"], "Borsa «XX»")

    def test_titolo_usa_esatto_in_cima(self):
        r = self.cerca("aapl", {
            "US": [("AAPI", "Altro titolo", "Common Stock"), ("AAPL", "Apple Inc", "Common Stock")],
            "": [("AAPL", "Apple Inc", "Common Stock"), ("AAPL.TO", "Apple CDR", "Common Stock")]})
        self.assertEqual([x["sigla"] for x in r], ["AAPL", "AAPL.TO", "AAPI"])
        self.assertTrue(all(not chiave.startswith("_") for chiave in r[0]))


if __name__ == "__main__":
    unittest.main()
