"""Test del controllo di un titolo in sei passi (app/titoli/controllo.py e la rotta /api/controllo): niente Internet."""
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.fornitori import ErroreFornitore
from app.titoli import controllo
from tests.titoli.test_sec import MLN, OGGI, fatti_di_prova, flusso

STIMA = {"periodo": "+1y", "fine": "2027-09-30", "giorno": "2026-11-18", "analisti": 12, "origine": "salvata",
         "utile": 2.88, "ricavi": 1_500 * MLN, "utile_0y": 2.40, "utile_1y": 2.88}
S = {"id": 1, "nome": "Alfa Spa", "sigla": "ALFA", "valuta": "USD", "settore": "Tecnologia", "paese": "Stati Uniti",
     "nota_libera": ""}


def fatti_con_utile_netto(netto):
    """I fatti di prova più l'utile netto: `netto` è (anno24, anno25, ytd26, ytd25, ytd24) in milioni."""
    fatti = fatti_di_prova()
    fatti["serie"]["NetIncomeLoss"] = flusso(*netto)
    return fatti


def voci(scheda):
    """Tutte le voci della scheda per id."""
    return {v["id"]: v for p in scheda["passi"] for v in p["voci"]}


class TestAiuti(unittest.TestCase):
    def test_crescita_e_rapporti_si_lasciano_vuoti_senza_base_positiva(self):
        self.assertAlmostEqual(controllo.crescita_pct(120, 100), 20)
        self.assertIsNone(controllo.crescita_pct(120, 0))
        self.assertIsNone(controllo.crescita_pct(120, -5))
        self.assertIsNone(controllo.crescita_pct(None, 100))
        self.assertAlmostEqual(controllo.rapporto_pct(25, 100), 25)
        self.assertIsNone(controllo.rapporto_pct(25, 0))
        self.assertIsNone(controllo.dividi(10, 0))

    def test_una_voce_senza_valore_e_segnata_come_mancante(self):
        self.assertEqual(controllo.voce("x", "X", None, "dollari", "buono")["tono"], "manca")

    def test_crescita_attesa_usa_solo_le_stime_degli_analisti(self):
        self.assertAlmostEqual(controllo.crescita_attesa({"utile_0y": 2.40, "utile_1y": 2.88}), 20.0)
        self.assertIsNone(controllo.crescita_attesa({"utile_0y": None, "utile_1y": 2.88}))
        self.assertIsNone(controllo.crescita_attesa({"utile_0y": -1.0, "utile_1y": 2.88}))      # base negativa: niente percentuale
        self.assertIsNone(controllo.crescita_attesa(None))

    def test_toni_del_peg_secondo_il_video(self):
        self.assertEqual(controllo.tono_peg(0.9), "buono")
        self.assertEqual(controllo.tono_peg(1.25), "neutro")
        self.assertEqual(controllo.tono_peg(2.0), "attenzione")
        self.assertEqual(controllo.tono_peg(None), "neutro")


class TestScheda(unittest.TestCase):
    def setUp(self):
        self.fatti = fatti_con_utile_netto((60, 100, 120, 70, 40))       # netto e operativo crescono uguale
        self.scheda = controllo.costruisci(S, self.fatti, 50.0, STIMA, OGGI)
        self.v = voci(self.scheda)

    def test_la_scheda_ha_sei_passi_in_ordine(self):
        self.assertTrue(self.scheda["disponibile"])
        self.assertEqual([p["id"] for p in self.scheda["passi"]], ["azienda", "ricavi", "utile", "bilancio", "cassa", "valutazione"])
        self.assertEqual([p["numero"] for p in self.scheda["passi"]], [1, 2, 3, 4, 5, 6])

    def test_ricavi_e_crescita(self):
        self.assertEqual(self.v["ricavi"]["valore"], 1200 * MLN)
        self.assertAlmostEqual(self.v["crescita_ricavi"]["valore"], 26.3, places=1)
        self.assertEqual(self.v["organica"]["tono"], "manca")                      # non c'è nei dati: lo dice

    def test_utile_netto_contro_operativo(self):
        self.assertEqual(self.v["utile_netto"]["valore"], 150 * MLN)
        self.assertAlmostEqual(self.v["crescita_netto"]["valore"], 66.7, places=1)
        self.assertAlmostEqual(self.v["scarto_utile"]["valore"], 0, places=6)
        self.assertEqual(self.v["scarto_utile"]["tono"], "neutro")

    def test_segnala_quando_l_utile_netto_corre_piu_di_quello_operativo(self):
        scheda = controllo.costruisci(S, fatti_con_utile_netto((50, 80, 150, 60, 30)), 50.0, STIMA, OGGI)
        scarto = voci(scheda)["scarto_utile"]
        self.assertGreater(scarto["valore"], controllo.SCARTO_UTILE_PUNTI)
        self.assertEqual(scarto["tono"], "attenzione")
        self.assertIn("Scarto tra le due crescite", [a["etichetta"] for a in scheda["attenzioni"]])

    def test_compensi_in_azioni(self):
        self.assertEqual(self.v["compensi"]["valore"], 24 * MLN)
        self.assertAlmostEqual(self.v["compensi_ricavi"]["valore"], 2.0, places=3)           # 24 su 1200
        self.assertAlmostEqual(self.v["compensi_utile"]["valore"], 16.0, places=3)           # 24 su 150

    def test_bilancio_e_diluizione(self):
        self.assertEqual(self.v["debito_netto"]["valore"], 600 * MLN)
        self.assertAlmostEqual(self.v["diluizione"]["valore"], 10.0, places=3)               # 110 contro 100 milioni di azioni
        self.assertEqual(self.v["diluizione"]["tono"], "attenzione")

    def test_flusso_libero_e_confronto_con_l_utile(self):
        self.assertEqual(self.v["flusso_libero"]["valore"], 350 * MLN)
        self.assertEqual(self.v["flusso_dopo_compensi"]["valore"], 326 * MLN)
        cap = 50.0 * 112 * MLN                                                                # azioni in copertina: 112 milioni
        self.assertAlmostEqual(self.v["capitalizzazione"]["valore"], cap)
        self.assertAlmostEqual(self.v["prezzo_flusso"]["valore"], cap / (350 * MLN))
        self.assertAlmostEqual(self.v["prezzo_utile_ttm"]["valore"], cap / (150 * MLN))

    def test_valutazione_pe_atteso_e_peg(self):
        self.assertAlmostEqual(self.v["pe_atteso"]["valore"], 50 / 2.88)
        self.assertAlmostEqual(self.v["crescita_attesa"]["valore"], 20.0)
        self.assertAlmostEqual(self.v["peg"]["valore"], (50 / 2.88) / 20.0)
        self.assertEqual(self.v["peg"]["tono"], "buono")                                       # sotto 1: in linea con il video
        self.assertAlmostEqual(self.v["peg_ricavi"]["valore"], (50 / 2.88) / 26.3157, places=3)

    def test_con_una_crescita_attesa_altissima_il_peg_resta_neutro(self):
        v = voci(controllo.costruisci(S, self.fatti, 50.0, {**STIMA, "utile_0y": 1.0, "utile_1y": 2.88}, OGGI))
        self.assertGreater(v["crescita_attesa"]["valore"], controllo.CRESCITA_TROPPO_ALTA_PCT)
        self.assertEqual(v["peg"]["tono"], "neutro")                                          # un PEG bassissimo non è un segnale

    def test_un_trimestre_vecchio_non_si_mostra(self):
        vecchio = {"fine": "2017-12-31", "utile": 5.0, "utile_anno_prima": 4.0}
        self.assertIsNone(controllo.trimestre_recente(vecchio, "2026-09-30"))
        recente = {"fine": "2026-09-30", "utile": 5.0, "utile_anno_prima": 4.0}
        self.assertEqual(controllo.trimestre_recente(recente, "2026-09-30"), recente)
        self.assertIsNone(controllo.trimestre_recente(None, "2026-09-30"))

    def test_un_nome_di_ricavi_abbandonato_non_da_il_trimestre(self):
        """«Revenues» ferma al 2017 accanto al nome attuale: l'ultimo trimestre mostrato non deve essere del 2017."""
        fatti = fatti_con_utile_netto((60, 100, 120, 70, 40))
        vecchio = [{"inizio": "2017-10-01", "fine": "2017-12-31", "valore": 90 * MLN, "forma": "10-Q", "depositato": "2018-02-01"},
                   {"inizio": "2016-10-01", "fine": "2016-12-31", "valore": 70 * MLN, "forma": "10-Q", "depositato": "2017-02-01"}]
        fatti["serie"] = {**fatti["serie"], "Revenues": vecchio,
                          "RevenueFromContractWithCustomerExcludingAssessedTax": fatti["serie"]["Revenues"]}
        v = voci(controllo.costruisci(S, fatti, 50.0, STIMA, OGGI))
        self.assertNotIn("2017", v["crescita_trimestre"]["nota"])

    def test_senza_la_crescita_attesa_il_peg_manca_e_non_si_mescola_con_l_utile_dei_bilanci(self):
        v = voci(controllo.costruisci(S, self.fatti, 50.0, {**STIMA, "utile_0y": None, "utile_1y": None}, OGGI))
        self.assertIsNone(v["peg"]["valore"])
        self.assertEqual(v["peg"]["tono"], "manca")

    def test_il_riepilogo_ha_i_quattro_numeri_chiave(self):
        self.assertEqual([r["id"] for r in self.scheda["riepilogo"]], ["prezzo", "pe_atteso", "peg", "crescita_ricavi"])

    def test_senza_stima_ne_prezzo_i_numeri_restano_vuoti(self):
        scheda = controllo.costruisci(S, self.fatti, None, None, OGGI)
        v = voci(scheda)
        self.assertIsNone(v["pe_atteso"]["valore"])
        self.assertEqual(v["pe_atteso"]["tono"], "manca")
        self.assertIsNone(v["capitalizzazione"]["valore"])
        self.assertGreater(scheda["mancanti"], 0)

    def test_titolo_in_perdita_usa_il_prezzo_sui_ricavi(self):
        stima = {**STIMA, "utile": -0.5}
        v = voci(controllo.costruisci(S, self.fatti, 50.0, stima, OGGI))
        self.assertIsNone(v["pe_atteso"]["valore"])
        self.assertIn("ps_atteso", v)
        self.assertAlmostEqual(v["ps_atteso"]["valore"], 50.0 * 112 * MLN / (1_500 * MLN))
        riepilogo = controllo.costruisci(S, self.fatti, 50.0, stima, OGGI)["riepilogo"]
        self.assertEqual([r["id"] for r in riepilogo], ["prezzo", "capitalizzazione", "ps_atteso", "crescita_ricavi"])

    def test_nota_scritta_dall_utente_compare_nel_primo_passo(self):
        v = voci(controllo.costruisci({**S, "nota_libera": "Fa chip."}, self.fatti, 50.0, STIMA, OGGI))
        self.assertEqual(v["cosa_fa"]["valore"], "Fa chip.")
        v = voci(controllo.costruisci(S, self.fatti, 50.0, STIMA, OGGI))
        self.assertEqual(v["cosa_fa"]["tono"], "manca")

    def test_avvisa_se_il_bilancio_e_vecchio(self):
        scheda = controllo.costruisci(S, self.fatti, 50.0, STIMA, date(2027, 6, 1))
        self.assertTrue(any("giorni fa" in a for a in scheda["avvisi_dati"]))

    def test_senza_bilanci_non_e_disponibile(self):
        scheda = controllo.costruisci(S, None, 50.0, STIMA, OGGI)
        self.assertFalse(scheda["disponibile"])
        self.assertIn("SEC", scheda["motivo"])


class TestRotta(unittest.TestCase):
    """La rotta legge soltanto: nessuna scrittura nei dati."""

    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def crea(self, classe="azione", fonte="finnhub", valuta="USD"):
        with db.apri() as con:
            ident = con.execute("INSERT INTO strumenti (classe, nome, sigla, simbolo, fonte, valuta, creato_il) "
                                "VALUES (?, 'Alfa Spa', 'ALFA', 'AAA', ?, ?, '2026-11-20')", (classe, fonte, valuta)).lastrowid
            con.execute("INSERT INTO prezzi_attuali (strumento_id, prezzo) VALUES (?, '50')", (ident,))
            con.commit()
        return ident

    def test_la_scheda_arriva_dal_server_senza_scrivere(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            ident = self.crea()
            with patch.object(m.sec, "fatti", AsyncMock(return_value=fatti_con_utile_netto((60, 100, 120, 70, 40)))), \
                 patch.object(m.yahoo, "stime", AsyncMock(side_effect=ErroreFornitore("Yahoo non risponde", rete=True))):
                with db.apri() as con:
                    prima = con.execute("SELECT COUNT(*) FROM stime_analisti").fetchone()[0]
                r = c.get(f"/api/controllo/{ident}")
                with db.apri() as con:
                    dopo = con.execute("SELECT COUNT(*) FROM stime_analisti").fetchone()[0]
            self.assertEqual(r.status_code, 200, r.text)
            d = r.json()
            self.assertTrue(d["disponibile"])
            self.assertEqual(len(d["passi"]), 6)
            self.assertTrue(d["passi"][5]["voci"])                 # anche senza stime la scheda arriva
            self.assertEqual(prima, dopo)                       # non salva stime né altro

    def test_con_yahoo_la_crescita_attesa_arriva_dalle_stime(self):
        from decimal import Decimal
        from app.fornitori.yahoo import Stime, StimaPeriodo
        stime = Stime("AAA", {"0y": StimaPeriodo("0y", date(2026, 12, 31), Decimal("2.40"), Decimal("1000000000"), 10, 8),
                              "+1y": StimaPeriodo("+1y", date(2027, 12, 31), Decimal("2.88"), Decimal("1500000000"), 12, 9)})
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            ident = self.crea()
            with patch.object(m.sec, "fatti", AsyncMock(return_value=fatti_con_utile_netto((60, 100, 120, 70, 40)))),                  patch.object(m.yahoo, "stime", AsyncMock(return_value=stime)):
                d = c.get(f"/api/controllo/{ident}").json()
            v = {x["id"]: x for p in d["passi"] for x in p["voci"]}
            self.assertAlmostEqual(v["crescita_attesa"]["valore"], 20.0)
            self.assertAlmostEqual(v["pe_atteso"]["valore"], 50 / 2.88)

    def test_un_etf_non_ha_il_controllo(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = c.get(f"/api/controllo/{self.crea(classe='etf', fonte='yahoo', valuta='EUR')}")
            self.assertEqual(r.status_code, 200, r.text)
            self.assertFalse(r.json()["disponibile"])

    def test_una_sigla_libera_si_controlla_senza_scrivere(self):
        from decimal import Decimal
        from app.fornitori import Quotazione
        from app.fornitori.yahoo import Stime, StimaPeriodo
        stime = Stime("OMGX", {"0y": StimaPeriodo("0y", date(2026, 12, 31), Decimal("2.40"), Decimal("1000000000"), 10, 8),
                               "+1y": StimaPeriodo("+1y", date(2027, 12, 31), Decimal("2.88"), Decimal("1500000000"), 12, 9)})
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            m.finnhub.chiave = "prova"
            m.yahoo.attivo = True
            with db.apri() as con:
                prima = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("strumenti", "stime_analisti", "controllo_scelte")]
            with patch.object(m.sec, "fatti", AsyncMock(return_value=fatti_con_utile_netto((60, 100, 120, 70, 40)))), \
                 patch.object(m.finnhub, "quotazione", AsyncMock(return_value=Quotazione(prezzo=Decimal("50")))), \
                 patch.object(m.yahoo, "stime", AsyncMock(return_value=stime)), \
                 patch.object(m.yahoo, "profilo", AsyncMock(return_value=("United States", "Technology"))):
                r = c.get("/api/controllo/sigla/omgx")
            with db.apri() as con:
                dopo = [con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in ("strumenti", "stime_analisti", "controllo_scelte")]
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.assertTrue(d["disponibile"])
        self.assertIsNone(d["titolo"]["id"])
        self.assertEqual(d["titolo"]["sigla"], "OMGX")
        self.assertEqual(len(d["passi"]), 6)
        v = {x["id"]: x for p in d["passi"] for x in p["voci"]}
        self.assertEqual(v["prezzo"]["valore"], 50.0)
        self.assertEqual(v["settore"]["valore"], "Technology")
        ve = d["valore_equo"]
        self.assertIsNotNone(ve["pe_peg1"])
        self.assertAlmostEqual(ve["valore_equo"], 2.88 * ve["pe_peg1"])         # utile atteso (anno di riferimento) x P/E del PEG 1
        self.assertEqual(prima, dopo)                                           # niente titolo, niente stime, niente scelte salvate

    def test_una_sigla_senza_bilanci_non_e_disponibile(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            with patch.object(m.sec, "fatti", AsyncMock(return_value=None)),                  patch.object(m.yahoo, "bilanci", AsyncMock(return_value=None)):         # nemmeno Yahoo ha i bilanci di un ETF
                d = c.get("/api/controllo/sigla/VOO").json()
        self.assertFalse(d["disponibile"])
        self.assertIn("VOO", d["motivo"])

    def test_una_sigla_scritta_male_non_arriva_alla_sec(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            with patch.object(m.sec, "fatti", AsyncMock()) as sec:
                d = c.get("/api/controllo/sigla/%24%24%24").json()
        self.assertFalse(d["disponibile"])
        sec.assert_not_called()

    def test_con_la_sec_che_non_risponde_si_avvisa(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            with patch.object(m.sec, "fatti", AsyncMock(side_effect=ErroreFornitore("giù", rete=True))):
                d = c.get("/api/controllo/sigla/OMGX").json()
        self.assertFalse(d["disponibile"])
        self.assertIn("SEC", d["motivo"])

    def test_un_margine_oltre_il_100_sulla_sigla_libera_e_rifiutato(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            m = self.app.state.mercato
            with patch.object(m.sec, "fatti", AsyncMock(return_value=fatti_con_utile_netto((60, 100, 120, 70, 40)))):
                r = c.get("/api/controllo/sigla/OMGX?margine=150")
        self.assertEqual(r.status_code, 422, r.text)

    def test_titolo_inesistente(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = c.get("/api/controllo/9999")
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "non_trovato"))      # come le altre rotte dell'app


if __name__ == "__main__":
    unittest.main()
