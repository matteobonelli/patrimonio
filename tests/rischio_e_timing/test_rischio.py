"""Test del rischio per posizione: stop, target, trailing e perdita in euro (numeri calcolati a mano)."""
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from app import db
from app.rischio_e_timing import rischio
from app.config import cfg
from app.util import ErroreDati


class TestTrailingInput(unittest.TestCase):
    def test_valori_validi_e_vuoto(self):
        self.assertEqual(rischio.leggi_trailing({"trailing_pct": "15"}), "15")
        self.assertEqual(rischio.leggi_trailing({"trailing_pct": "12,5"}), "12.5")
        self.assertEqual(rischio.leggi_trailing({"trailing_pct": ""}), "")
        self.assertEqual(rischio.leggi_trailing({}), "")

    def test_valori_non_validi(self):
        for sbagliato in ("0", "-5", "50", "80", "abc"):
            with self.assertRaises(ErroreDati, msg=sbagliato):
                rischio.leggi_trailing({"trailing_pct": sbagliato})


class TestRischio(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il)
                           VALUES (1, 'azione', 'Titolo', 'manuale', 'EUR', 'x')""")
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'acquisto', '2026-03-01', '10', '80', 'EUR', 'x')""")

    def tearDown(self):
        self.cartella.cleanup()








    def test_il_massimo_conta_dal_possesso_attuale_non_da_quello_di_prima(self):
        with db.apri() as con:
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'vendita', '2026-06-01', '10', '120', 'EUR', 'x')""")        # venduto tutto
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'acquisto', '2026-09-01', '5', '100', 'EUR', 'x')""")        # riaperto
            con.executemany("INSERT INTO chiusure VALUES (1, ?, ?)", [("2026-04-01", "150"), ("2026-10-01", "120")])
            self.assertEqual(rischio.inizio_ciclo(con, 1), "2026-09-01")
            self.assertEqual(rischio.massimo_dopo_acquisto(con, 1, Decimal(110)), (Decimal(120), "2026-10-01"))   # il 150 è del possesso di prima

    def test_acquisti_e_vendite_parziali_non_cambiano_l_inizio(self):
        with db.apri() as con:
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'vendita', '2026-06-01', '4', '120', 'EUR', 'x')""")
            con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                           VALUES (1, 'acquisto', '2026-09-01', '5', '100', 'EUR', 'x')""")
            self.assertEqual(rischio.inizio_ciclo(con, 1), "2026-03-01")

    def test_avviso_se_lo_storico_manca_o_e_vecchio(self):
        with db.apri() as con:
            oggi_ = date(2026, 11, 17)
            self.assertIn("non ancora scaricato", rischio.avviso_storico(con, 1, oggi_))            # nessuna chiusura
            con.execute("INSERT INTO chiusure VALUES (1, '2026-05-01', '100')")
            self.assertIn("fermo al 01/05/2026", rischio.avviso_storico(con, 1, oggi_))
            con.execute("INSERT INTO chiusure VALUES (1, '2026-11-14', '100')")
            self.assertEqual(rischio.avviso_storico(con, 1, oggi_), "")                             # aggiornato (weekend compreso)
            self.assertEqual(rischio.avviso_storico(con, 1, date(2026, 3, 2)), "")                  # posizione appena aperta















class TestMigrazione(unittest.TestCase):
    def test_colonna_in_database_nuovo(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "nuovo.db"
            db.inizializza()
            with db.apri() as con:
                colonne = [r[1] for r in con.execute("PRAGMA table_info(strumenti)")]
                self.assertIn("trailing_pct", colonne)
                self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRAZIONI))


if __name__ == "__main__":
    unittest.main()
