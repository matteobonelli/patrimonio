"""Test dei frazionamenti: rettifica delle operazioni, copia di sicurezza e migrazione alla versione 6."""
import sqlite3
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.portafoglio import frazionamenti
from app.sicurezza import copie
from app.config import cfg
from app.util import ErroreDati, oggi


class TestLettura(unittest.TestCase):
    def test_valori_validi_e_non(self):
        f = frazionamenti.leggi({"da": "1", "a": "8", "data": oggi().isoformat()})
        self.assertEqual((f["da"], f["a"]), (1, 8))
        for sbagliato in ({"da": "1", "a": "1"}, {"da": "0", "a": "2"}, {"da": "x", "a": "2"},
                          {"da": "1", "a": "2000"}, {"da": "1", "a": "2", "data": ""},
                          {"da": "1", "a": "2", "data": (oggi() + timedelta(days=2)).isoformat()}):
            with self.assertRaises(ErroreDati, msg=str(sbagliato)):
                frazionamenti.leggi({"data": oggi().isoformat(), **sbagliato})


class ConDatabase(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        db.inizializza()
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il)
                           VALUES (1, 'azione', 'Sigma', 'manuale', 'EUR', 'x')""")
            con.execute("""INSERT INTO strumenti (id, classe, nome, fonte, valuta, quotazione, creato_il)
                           VALUES (2, 'obbligazione', 'BTP', 'manuale', 'EUR', 'percentuale', 'x')""")
            for giorno, q, p in (("2026-01-10", "0.25", "744"), ("2026-03-01", "0.5", "800"), ("2026-11-20", "2", "93")):
                con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                               VALUES (1, 'acquisto', ?, ?, ?, 'EUR', 'x')""", (giorno, q, p))
            con.execute("INSERT INTO prezzi_manuali (strumento_id, data, prezzo, inserito_il) VALUES (1, '2026-02-01', '760', 'x')")
            con.execute("INSERT INTO chiusure (strumento_id, data, prezzo) VALUES (1, '2026-01-10', '744')")

    def tearDown(self):
        self.cartella.cleanup()

    def strumento(self, ident=1):
        with db.apri() as con:
            return dict(con.execute("SELECT * FROM strumenti WHERE id = ?", (ident,)).fetchone())


class TestRettifica(ConDatabase):
    F = {"da": 1, "a": 8, "data": "2026-11-20"}

    def test_anteprima_non_modifica_nulla(self):
        with db.apri() as con:
            a = frazionamenti.anteprima(con, self.strumento(), self.F)
            self.assertEqual([r["data"] for r in a["operazioni"]], ["2026-01-10", "2026-03-01"])   # quella del giorno no
            self.assertEqual((a["operazioni"][0]["quantita_dopo"], a["operazioni"][0]["prezzo_dopo"]), ("2", "93"))
            self.assertEqual(a["prezzi_manuali"], 1)
            self.assertEqual(con.execute("SELECT quantita FROM operazioni ORDER BY id").fetchall()[0][0], "0.25")

    def test_applica_conserva_il_costo(self):
        s = self.strumento()
        with db.apri() as con:
            costo_prima = sum(Decimal(q) * Decimal(p) for q, p in con.execute("SELECT quantita, prezzo FROM operazioni"))
            self.assertEqual(frazionamenti.applica(con, s, self.F), 2)
            righe = con.execute("SELECT data, quantita, prezzo FROM operazioni ORDER BY data").fetchall()
            self.assertEqual([tuple(r) for r in righe],
                             [("2026-01-10", "2", "93"), ("2026-03-01", "4", "100"), ("2026-11-20", "2", "93")])
            costo_dopo = sum(Decimal(q) * Decimal(p) for q, p in con.execute("SELECT quantita, prezzo FROM operazioni"))
            self.assertEqual(costo_prima, costo_dopo)
            self.assertEqual(con.execute("SELECT prezzo FROM prezzi_manuali").fetchone()[0], "95")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM chiusure").fetchone()[0], 0)    # si riscaricano rettificate
            self.assertEqual([(r["da"], r["a"], r["operazioni"]) for r in frazionamenti.elenco(con, 1)], [(1, 8, 2)])
            with self.assertRaises(ErroreDati):                                                # già registrato
                frazionamenti.applica(con, s, self.F)

    def test_raggruppamento_con_prezzi_non_esatti(self):
        # Tre azioni nuove ogni due vecchie: il costo resta uguale anche con numeri periodici.
        with db.apri() as con:
            frazionamenti.applica(con, self.strumento(), {"da": 2, "a": 3, "data": "2026-11-20"})
            q, p = con.execute("SELECT quantita, prezzo FROM operazioni WHERE data = '2026-01-10'").fetchone()
            self.assertEqual(Decimal(q), Decimal("0.375"))
            self.assertAlmostEqual(float(Decimal(q) * Decimal(p)), 0.25 * 744, places=9)

    def test_le_soglie_degli_avvisi_seguono_il_frazionamento(self):
        with db.apri() as con:
            con.execute("UPDATE strumenti SET soglia_sotto = '400', soglia_sopra = '1600', soglia_vista = 'sotto' WHERE id = 1")
            s = dict(con.execute("SELECT * FROM strumenti WHERE id = 1").fetchone())
            a = frazionamenti.anteprima(con, s, self.F)
            self.assertEqual([(x["lato"], x["prima"], x["dopo"]) for x in a["soglie"]], [("sotto", "400", "50"), ("sopra", "1600", "200")])
            frazionamenti.applica(con, s, self.F)
            r = con.execute("SELECT soglia_sotto, soglia_sopra, soglia_vista FROM strumenti WHERE id = 1").fetchone()
            self.assertEqual(tuple(r), ("50", "200", ""))                 # e l'avviso già visto si riarma

    def test_senza_soglie_l_anteprima_non_ne_parla(self):
        with db.apri() as con:
            self.assertEqual(frazionamenti.anteprima(con, self.strumento(), self.F)["soglie"], [])

    def test_casi_rifiutati(self):
        with db.apri() as con:
            with self.assertRaises(ErroreDati):        # nessuna operazione prima di quella data
                frazionamenti.applica(con, self.strumento(), {"da": 1, "a": 2, "data": "2026-01-01"})
            with self.assertRaises(ErroreDati):        # obbligazioni in percentuale
                frazionamenti.anteprima(con, self.strumento(2), self.F)


class TestApi(ConDatabase):
    def test_applica_con_copia_e_dettaglio(self):
        from app.main import app
        with TestClient(app, base_url="http://localhost") as c:
            url = "/api/strumenti/1/frazionamento"
            corpo = {"da": 1, "a": 8, "data": "2026-11-20"}
            self.assertEqual(c.post(url, json=corpo).status_code, 422)                      # senza conferma
            self.assertFalse(copie.cartella().exists() and list(copie.cartella().glob("*frazionamento*")))
            anteprima = c.post(url + "/anteprima", json=corpo)
            self.assertEqual(anteprima.status_code, 200, anteprima.text)
            r = c.post(url, json={**corpo, "conferma": True})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(r.json()["rettificate"], 2)
            copia = copie.cartella() / r.json()["copia"]
            con = sqlite3.connect(copia)                                                    # la copia ha i valori di prima
            self.assertEqual(con.execute("SELECT quantita FROM operazioni ORDER BY data").fetchone()[0], "0.25")
            con.close()
            self.assertIn(r.json()["copia"], [x["nome"] for x in copie.elenco()])           # compare tra le copie ripristinabili
            d = c.get("/api/strumenti/1").json()
            self.assertEqual([(f["da"], f["a"]) for f in d["frazionamenti"]], [(1, 8)])
            self.assertEqual(c.post(url, json={**corpo, "conferma": True}).status_code, 422)  # già fatto


class TestMigrazione(unittest.TestCase):
    def test_dalla_versione_5_nasce_la_tabella_e_il_promemoria_annuale(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "v5.db"
            vecchio = db.SCHEMA
            inizio = vecchio.index("-- Frazionamenti (versione 6)")
            fine = vecchio.index("CREATE TABLE IF NOT EXISTS obiettivi_fonti")
            vecchio = vecchio[:inizio] + vecchio[fine:]
            self.assertNotIn("frazionamenti", vecchio)
            con = sqlite3.connect(cfg.percorso_db)
            con.executescript(vecchio + "PRAGMA user_version = 5;")
            con.close()
            db.inizializza()
            con = sqlite3.connect(cfg.percorso_db)
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRAZIONI))
            self.assertEqual(con.execute("SELECT COUNT(*) FROM frazionamenti").fetchone()[0], 0)
            data, titolo, ripeti = con.execute("SELECT data, titolo, ripeti FROM promemoria").fetchone()
            self.assertEqual((titolo, ripeti), ("Rivedi le regole che cambiano", "annuale"))
            self.assertGreater(date.fromisoformat(data), date.today())
            self.assertEqual(date.fromisoformat(data).month, 1)
            con.close()
        # Un database nuovo non riceve promemoria che l'utente non ha chiesto.
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "nuovo.db"
            db.inizializza()
            con = sqlite3.connect(cfg.percorso_db)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM promemoria").fetchone()[0], 0)
            con.close()


if __name__ == "__main__":
    unittest.main()
