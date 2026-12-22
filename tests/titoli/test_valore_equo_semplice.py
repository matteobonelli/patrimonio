"""Test del valore equo semplice della scheda Controllo (app/titoli/valore_equo_semplice.py e le rotte di salvataggio)."""
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.titoli import valore_equo_semplice as ve
from app.util import ErroreDati

LIMITE = 40
# Come nel video su Microsoft: utile atteso 20,70 $, crescita attesa 20%, prezzo 517 $
MSFT = {"utile": 20.70, "ricavi": 400e9}


def calcola(prezzo=517.0, stima=MSFT, cap=3.8e12, crescita=20.0, crescita_ricavi=17.0, scelte=None):
    return ve.calcola(prezzo, stima, cap, crescita, crescita_ricavi, scelte, LIMITE)


class TestCalcolo(unittest.TestCase):
    def test_prezzo_a_peg_1_come_nel_video(self):
        r = calcola()
        self.assertEqual(r["tipo"], "utile")
        self.assertAlmostEqual(r["pe_peg1"], 20.0)
        self.assertAlmostEqual(r["valore_equo"], 414.0)                      # 20,70 × 20
        self.assertAlmostEqual(r["distanza_pct"], (517 / 414 - 1) * 100)     # prezzo sopra il valore equo → positivo

    def test_il_pe_scelto_non_c_e_piu(self):
        r = calcola()
        for chiave in ("pe_scelto", "pe_salvato", "peg_scelto", "prezzo_peg1"):
            self.assertNotIn(chiave, r)

    def test_prezzo_sotto_il_valore_equo_ha_distanza_negativa(self):
        self.assertLess(calcola(prezzo=300.0)["distanza_pct"], 0)

    def test_crescita_alta_si_avvisa_ma_non_si_esclude(self):
        r = calcola(crescita=55.0)
        self.assertTrue(r["crescita_alta"])
        self.assertAlmostEqual(r["pe_peg1"], 55.0)
        self.assertIsNotNone(r["valore_equo"])
        self.assertFalse(calcola(crescita=40.0)["crescita_alta"])           # il limite è «oltre»

    def test_senza_crescita_non_c_e_valore_equo(self):
        r = calcola(crescita=None)
        self.assertIsNone(r["pe_peg1"])
        self.assertIsNone(r["valore_equo"])                                  # nessun P/E di partenza

    def test_crescita_negativa_non_da_un_pe(self):
        self.assertIsNone(calcola(crescita=-5.0)["pe_peg1"])

    def test_senza_prezzo_niente_distanze(self):
        r = calcola(prezzo=None)
        self.assertIsNone(r["distanza_pct"])
        self.assertIsNotNone(r["valore_equo"])

    def test_senza_stime_lo_dice(self):
        r = calcola(stima=None)
        self.assertEqual(r["tipo"], "manca")
        self.assertIn("stime", r["motivo"])


class TestInPerdita(unittest.TestCase):
    STIMA = {"utile": -0.5, "ricavi": 550e6}

    def test_scenari_di_margine_come_nel_video(self):
        # prezzo sui ricavi 2,7 → al 10% di margine 27 volte, al 15% 18 volte
        r = calcola(stima=self.STIMA, cap=2.7 * 550e6, crescita=None, crescita_ricavi=64.0)
        self.assertEqual(r["tipo"], "perdita")
        self.assertAlmostEqual(r["ps_atteso"], 2.7)
        self.assertEqual([s["margine"] for s in r["scenari"]], [10.0, 15.0])
        self.assertAlmostEqual(r["scenari"][0]["pe_futuro"], 27.0)
        self.assertAlmostEqual(r["scenari"][1]["pe_futuro"], 18.0)
        self.assertEqual(r["crescita_ricavi"], 64.0)

    def test_il_margine_scelto_si_aggiunge_agli_scenari(self):
        r = calcola(stima=self.STIMA, cap=2.7 * 550e6, scelte={"margine": 20.0})
        self.assertEqual([s["margine"] for s in r["scenari"]], [10.0, 15.0, 20.0])
        self.assertEqual([s["scelto"] for s in r["scenari"]], [False, False, True])
        self.assertAlmostEqual(r["scenari"][2]["pe_futuro"], 13.5)

    def test_senza_ricavi_attesi_o_capitalizzazione_gli_scenari_restano_vuoti(self):
        r = calcola(stima={"utile": None, "ricavi": None}, cap=None)
        self.assertEqual(r["tipo"], "perdita")
        self.assertIsNone(r["ps_atteso"])
        self.assertTrue(all(s["pe_futuro"] is None for s in r["scenari"]))


class TestLeggi(unittest.TestCase):
    def test_numero_valido_anche_con_la_virgola(self):
        self.assertEqual(ve.leggi({"margine": "12,5"}), {"margine": Decimal("12.5")})

    def test_vuoto_vuol_dire_nessuna_scelta(self):
        self.assertEqual(ve.leggi({"margine": ""}), {"margine": None})

    def test_si_legge_solo_il_margine(self):
        self.assertEqual(ve.leggi({}), {})
        self.assertEqual(ve.leggi({"pe": "20"}), {})                         # il P/E scelto non esiste più: si ignora

    def test_valori_non_validi(self):
        for dati in ({"margine": "150"}, {"margine": "-1"}, {"margine": "abc"}):
            with self.assertRaises(ErroreDati, msg=dati):
                ve.leggi(dati)


class TestRotte(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def crea(self):
        with db.apri() as con:
            ident = con.execute("INSERT INTO strumenti (classe, nome, sigla, simbolo, fonte, valuta, creato_il) "
                                "VALUES ('azione', 'Alfa Spa', 'ALFA', 'AAA', 'finnhub', 'USD', '2026-11-20')").lastrowid
            con.commit()
        return ident

    def test_si_salva_si_rilegge_e_si_cancella(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            ident = self.crea()
            with db.apri() as con:
                self.assertEqual(ve.carica(con, ident), {"margine": None})
            r = c.put(f"/api/controllo/{ident}/scelte", json={"margine": "12,5"})
            self.assertEqual(r.status_code, 200, r.text)
            with db.apri() as con:
                self.assertEqual(ve.carica(con, ident), {"margine": 12.5})
            c.put(f"/api/controllo/{ident}/scelte", json={"margine": ""})
            with db.apri() as con:
                self.assertEqual(ve.carica(con, ident), {"margine": None})
                self.assertEqual(con.execute("SELECT COUNT(*) FROM controllo_scelte").fetchone()[0], 0)

    def test_un_vecchio_pe_resta_nel_database_e_non_si_cancella(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            ident = self.crea()
            with db.apri() as con:
                con.execute("INSERT INTO controllo_scelte (strumento_id, pe, margine, aggiornato) VALUES (?, '22', '', 'x')", (ident,))
                con.commit()
            c.put(f"/api/controllo/{ident}/scelte", json={"margine": "12"})
            c.put(f"/api/controllo/{ident}/scelte", json={"margine": ""})
            with db.apri() as con:
                riga = con.execute("SELECT pe, margine FROM controllo_scelte WHERE strumento_id = ?", (ident,)).fetchone()
                self.assertEqual((riga["pe"], riga["margine"]), ("22", ""))            # il vecchio P/E è ancora lì

    def test_scelte_non_valide_non_si_salvano(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            ident = self.crea()
            r = c.put(f"/api/controllo/{ident}/scelte", json={"margine": "-4"})
            self.assertEqual(r.status_code, 422, r.text)
            with db.apri() as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM controllo_scelte").fetchone()[0], 0)

    def test_titolo_inesistente(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = c.put("/api/controllo/9999/scelte", json={"margine": "20"})
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "non_trovato"))

    def test_le_scelte_spariscono_con_il_titolo(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            ident = self.crea()
            c.put(f"/api/controllo/{ident}/scelte", json={"margine": "20"})
            with db.apri() as con:
                con.execute("DELETE FROM strumenti WHERE id = ?", (ident,))
                con.commit()
                self.assertEqual(con.execute("SELECT COUNT(*) FROM controllo_scelte").fetchone()[0], 0)

    def test_la_migrazione_aggiunge_la_tabella_a_un_database_vecchio(self):
        db.inizializza()
        with db.apri() as con:
            con.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES ('Conto', 'conto_corrente', 'x')")
            con.executescript(f"DROP TABLE controllo_scelte; PRAGMA user_version = {len(db.MIGRAZIONI) - 1};")
        db.inizializza()
        with db.apri() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM conti").fetchone()[0], 1)         # i dati restano
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRAZIONI))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM controllo_scelte").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
