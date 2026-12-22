"""Interessi dei conti (dati versione 34): attesi contro incassati, da registrare, avviso sul tasso garantito, rotte."""
import tempfile
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import cfg
from app.contabilita import interessi
from app.sicurezza import cestino
from app.util import oggi


def conto(**altro):
    # 3,65% lordo: 1.000 € danno 0,10 € al giorno
    return {"id": 1, "nome": "Conto", "tasso": "3.65", "tasso_nuovo": "", "tasso_dal": "", "tasso_fino_al": "",
            "interessi_giorno": 1, "interessi_netti": 1, **altro}


def mov(data, euro, natura="", descrizione=""):
    return {"data": data, "importo_cent": round(euro * 100), "natura": natura, "descrizione": descrizione}


class TestCalcolo(unittest.TestCase):
    def test_attesi_incassati_e_da_registrare(self):
        movimenti = [mov("2026-01-01", 1000), mov("2026-03-01", 2.07, "interessi")]
        r = interessi.per_conto(conto(), movimenti, date(2026, 3, 10))
        per_mese = {x["nome"]: x for x in r["mesi"]}
        self.assertEqual(per_mese["febbraio 2026"]["attesi"], 2.07)          # 28 × 0,10 × 0,74
        self.assertEqual(per_mese["febbraio 2026"]["incassati"], 2.07)
        self.assertEqual(per_mese["febbraio 2026"]["differenza"], 0.0)
        self.assertEqual(per_mese["gennaio 2026"]["attesi"], 2.29)           # 31 × 0,10 × 0,74
        self.assertEqual(per_mese["gennaio 2026"]["incassati"], 0.0)
        self.assertNotIn("dicembre 2025", per_mese)                          # prima del primo movimento
        self.assertEqual(r["maturati_mese"], round(10 * 1002.07 * 0.0001 * 0.74, 2))
        self.assertIsNone(interessi.da_registrare(r, date(2026, 3, 10)))     # febbraio già incassato

        # senza l'accredito di marzo: da registrare per 15 giorni, poi sparisce
        r = interessi.per_conto(conto(), movimenti[:1], date(2026, 3, 10))
        self.assertEqual(interessi.da_registrare(r, date(2026, 3, 10))["stimati"], 2.07)
        r = interessi.per_conto(conto(), movimenti[:1], date(2026, 3, 17))
        self.assertIsNone(interessi.da_registrare(r, date(2026, 3, 17)))

    def test_lordo_cambio_di_tasso_e_entrate_non_classificate(self):
        c = conto(interessi_netti=0, tasso_nuovo="7.3", tasso_dal="2026-02-15")
        movimenti = [mov("2026-01-01", 1000), mov("2026-03-02", 4.20, descrizione="Interessi maturati")]
        r = interessi.per_conto(c, movimenti, date(2026, 3, 5))
        febbraio = r["mesi"][0]
        self.assertEqual(febbraio["attesi"], round(14 * 0.10 + 14 * 0.20, 2))
        self.assertEqual(febbraio["incassati"], 4.2)                         # «Interessi maturati» senza natura conta

    def test_accredito_a_fine_mese(self):
        self.assertEqual(interessi.accredito(2026, 2, 31), date(2026, 2, 28))
        self.assertEqual(interessi.accredito(2026, 12, 1), date(2027, 1, 1))

    def test_avviso_tasso(self):
        c = conto(tasso_fino_al="2026-12-31")
        self.assertIsNone(interessi.avviso_tasso(c, date(2026, 12, 16)))
        self.assertFalse(interessi.avviso_tasso(c, date(2026, 12, 17))["scaduto"])
        self.assertTrue(interessi.avviso_tasso(c, date(2027, 1, 2))["scaduto"])
        aggiornato = conto(tasso_fino_al="2026-12-31", tasso_nuovo="1.5", tasso_dal="2027-01-01")
        self.assertIsNone(interessi.avviso_tasso(aggiornato, date(2026, 12, 20)))


class TestApi(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_rotte(self):
        o = oggi()
        with TestClient(self.app, base_url="http://localhost") as c:
            fine = date(o.year + 1, 1, 1).isoformat()
            ident = self.ok(c.post("/api/conti", json={"nome": "Banca", "tipo": "conto_corrente", "saldo": "1000",
                                                       "tasso": "2,25", "tasso_fino_al": fine, "interessi_giorno": "1",
                                                       "interessi_netti": True}))["id"]
            conto_ = next(x for x in self.ok(c.get("/api/panoramica"))["conti"] if x["id"] == ident)
            self.assertEqual((conto_["tasso_fino_al"], conto_["interessi_giorno"], conto_["interessi_netti"]), (fine, 1, True))
            # la finestra vecchia (senza i campi nuovi) non li cancella
            self.ok(c.put(f"/api/conti/{ident}", json={"nome": "Banca", "tipo": "conto_corrente", "tasso": "2,25"}))
            conto_ = next(x for x in self.ok(c.get("/api/panoramica"))["conti"] if x["id"] == ident)
            self.assertEqual(conto_["interessi_giorno"], 1)

            r = self.ok(c.get("/api/v2/interessi"))
            self.assertEqual([x["nome"] for x in r["conti"]], ["Banca"])
            self.assertEqual(r["conti"][0]["tasso"], 2.25)
            self.assertIn("interessi", self.ok(c.get("/api/v2/promemoria")))

            self.ok(c.post("/api/v2/interessi/registra", json={"conto_id": ident, "data": o.isoformat(), "importo": "1,50",
                                                               "descrizione": "Interessi di prova"}))
            m = [x for x in self.ok(c.get(f"/api/movimenti?conto_id={ident}"))["movimenti"] if x["descrizione"] == "Interessi di prova"]
            self.assertEqual(len(m), 1)
            self.assertEqual(m[0]["importo"], 1.5)
            self.assertEqual(c.post("/api/v2/interessi/registra", json={"conto_id": ident, "data": o.isoformat(), "importo": "0"}).status_code, 422)
            self.assertEqual(c.post("/api/conti", json={"nome": "X", "tipo": "conto_corrente", "interessi_giorno": "40"}).status_code, 422)


if __name__ == "__main__":
    unittest.main()
