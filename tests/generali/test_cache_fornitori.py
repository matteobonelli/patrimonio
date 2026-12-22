"""Test della cache su disco dei fornitori e del contatore del limitatore (nessuna chiamata a Internet)."""
import json
import tempfile
import unittest
from pathlib import Path

import httpx

from app.fornitori import Limitatore
from app.fornitori.cache import CacheDisco
from app.fornitori.yahoo import Yahoo
from tests.generali.test_fornitori import esegui


class TestCacheDisco(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.addCleanup(self.cartella.cleanup)
        self.percorso = Path(self.cartella.name) / "sotto" / "cache.db"

    def test_scrive_e_rilegge_anche_dopo_un_riavvio(self):
        CacheDisco(self.percorso).scrivi("a", {"x": [1, 2]})
        trovato, valore = CacheDisco(self.percorso).leggi("a", 60)      # un'altra istanza = l'app riavviata
        self.assertTrue(trovato)
        self.assertEqual(valore, {"x": [1, 2]})

    def test_dato_scaduto_o_assente(self):
        c = CacheDisco(self.percorso)
        c.scrivi("a", 1)
        self.assertEqual(c.leggi("a", 0), (False, None))
        self.assertEqual(c.leggi("b", 60), (False, None))

    def test_il_valore_none_si_ricorda(self):
        c = CacheDisco(self.percorso)
        c.scrivi("a", None)
        self.assertEqual(c.leggi("a", 60), (True, None))

    def test_un_file_rotto_non_rompe_niente(self):
        self.percorso.parent.mkdir(parents=True)
        self.percorso.write_text("non è un database")
        c = CacheDisco(self.percorso)
        c.scrivi("a", 1)
        self.assertEqual(c.leggi("a", 60), (False, None))


class TestYahooConCache(unittest.TestCase):
    def test_i_titoli_simili_si_chiedono_una_volta_sola_anche_dopo_un_riavvio(self):
        chiamate = []

        def gestore(richiesta: httpx.Request) -> httpx.Response:
            chiamate.append(str(richiesta.url))
            if "getcrumb" in str(richiesta.url):
                return httpx.Response(200, text="abc")
            if "recommendationsbysymbol" in str(richiesta.url):
                return httpx.Response(200, text=json.dumps({"finance": {"result": [{"recommendedSymbols": [{"symbol": "AMD"}]}]}}))
            return httpx.Response(200, text="{}")

        with tempfile.TemporaryDirectory() as cartella:
            cache = CacheDisco(Path(cartella) / "c.db")
            prima = Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)), cache=cache)
            self.assertEqual(esegui(prima.simili("OMGX")), ["AMD"])
            n = sum("recommendationsbysymbol" in u for u in chiamate)
            dopo = Yahoo(httpx.AsyncClient(transport=httpx.MockTransport(gestore)), cache=CacheDisco(Path(cartella) / "c.db"))
            self.assertEqual(esegui(dopo.simili("OMGX")), ["AMD"])
            self.assertEqual(sum("recommendationsbysymbol" in u for u in chiamate), n)       # nessuna chiamata in più
            self.assertEqual(dopo._limite.totale, 0)


class TestLimitatore(unittest.TestCase):
    def test_conta_le_chiamate(self):
        async def prova():
            lim = Limitatore(5, 60, "Prova")
            for _ in range(3):
                await lim.attendi()
            return lim.totale
        self.assertEqual(esegui(prova()), 3)
