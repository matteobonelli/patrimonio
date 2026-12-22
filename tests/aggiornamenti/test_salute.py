"""Test della salute delle fonti e dei prezzi fermi (senza Internet)."""
import unittest
from datetime import timedelta

import httpx

from app.fornitori import ErroreFornitore
from app.aggiornamenti.mercato import Mercato, prezzi_fermi
from app.util import adesso, iso


def posizione(**campi):
    base = {"id": 1, "nome": "MNDO", "fonte": "yahoo", "chiusa": False, "stato": "ok", "motivo": None,
            "ora_scaricamento": None, "data_manuale": None}
    return {**base, **campi}


class TestPrezziFermi(unittest.TestCase):
    def setUp(self):
        self.ora = adesso()

    def test_prezzo_aggiornato_o_chiuso_non_e_fermo(self):
        vecchio = iso(self.ora - timedelta(days=5))
        self.assertEqual(prezzi_fermi([posizione(stato="ok"), posizione(stato="chiuso", ora_scaricamento=vecchio)], self.ora), [])

    def test_in_ritardo_da_piu_di_due_giorni(self):
        recente = posizione(id=1, stato="ritardo", ora_scaricamento=iso(self.ora - timedelta(days=1)))
        vecchio = posizione(id=2, nome="OROX", stato="ritardo", ora_scaricamento=iso(self.ora - timedelta(days=3, hours=1)))
        fermi = prezzi_fermi([recente, vecchio], self.ora)
        self.assertEqual([(f["id"], f["giorni"]) for f in fermi], [(2, 3)])

    def test_senza_prezzo_e_posizioni_chiuse(self):
        fermi = prezzi_fermi([posizione(stato="non_disponibile", motivo="Nessun simbolo"),
                              posizione(id=2, stato="non_disponibile", chiusa=True)], self.ora)
        self.assertEqual([(f["id"], f["motivo"], f["giorni"]) for f in fermi], [(1, "Nessun simbolo", None)])

    def test_prezzo_manuale_vecchio_di_un_mese(self):
        oggi = self.ora.date()
        recente = posizione(id=1, fonte="manuale", stato="manuale", data_manuale=(oggi - timedelta(days=10)).isoformat())
        vecchio = posizione(id=2, fonte="manuale", stato="manuale", data_manuale=(oggi - timedelta(days=45)).isoformat())
        self.assertEqual([f["id"] for f in prezzi_fermi([recente, vecchio], self.ora)], [2])


class TestSalute(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.http = httpx.AsyncClient()
        self.mercato = Mercato(self.http)

    async def asyncTearDown(self):
        await self.http.aclose()

    async def test_registra_ultimo_successo_ed_errore(self):
        posizioni = [posizione(fonte="yahoo"), posizione(id=2, fonte="kraken", nome="BTC"),
                     posizione(id=3, fonte="finnhub", chiusa=True)]
        self.mercato.yahoo.attivo = True
        fonti = {f["nome"]: f for f in self.mercato.salute(posizioni, {})}
        self.assertEqual(set(fonti), {"Yahoo Finance", "Kraken"})        # solo quelle in uso (Finnhub: posizione chiusa)
        self.assertIsNone(fonti["Yahoo Finance"]["ultimo_ok"])

        self.mercato._ok("Yahoo Finance")
        self.mercato._errore("Kraken", ErroreFornitore("Kraken non risponde"))
        fonti = {f["nome"]: f for f in self.mercato.salute(posizioni, {})}
        self.assertIsNotNone(fonti["Yahoo Finance"]["ultimo_ok"])
        self.assertEqual(fonti["Kraken"]["errore"]["messaggio"], "Kraken non risponde")

        self.mercato._ok("Kraken")                                       # ripresa: l'errore passato resta come storia
        kraken = {f["nome"]: f for f in self.mercato.salute(posizioni, {})}["Kraken"]
        self.assertIsNone(kraken["errore"])
        self.assertEqual(kraken["ultimo_errore"]["messaggio"], "Kraken non risponde")

    async def test_i_cambi_compaiono_solo_con_valute_estere(self):
        self.assertFalse({"Twelve Data", "BCE"} & {f["nome"] for f in self.mercato.salute([], {})})
        nomi = {f["nome"] for f in self.mercato.salute([], {"USD": {}})}
        self.assertTrue({"Twelve Data", "BCE"} <= nomi)


if __name__ == "__main__":
    unittest.main()
