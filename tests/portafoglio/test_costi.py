"""Test della lettura del TER e della migrazione alla versione 5 (senza Internet)."""
import sqlite3
import tempfile
import unittest
from pathlib import Path

from app import db
from app.portafoglio import costi
from app.config import cfg
from app.util import ErroreDati


def posizione(**campi):
    return {"id": 1, "nome": "MNDO", "classe": "etf", "chiusa": False, "valore_eur": 10000.0, "ter": "0.19", **campi}


class TestTer(unittest.TestCase):
    def test_lettura(self):
        self.assertEqual(costi.leggi_ter({"ter": "0,19"}), "0.19")
        self.assertEqual(costi.leggi_ter({"ter": "0.19 %"}), "0.19")
        self.assertEqual(costi.leggi_ter({"ter": ""}), "")
        self.assertEqual(costi.leggi_ter({}), "")
        for sbagliato in ("-0,1", "19", "abc"):
            with self.assertRaises(ErroreDati):
                costi.leggi_ter({"ter": sbagliato})


class TestMigrazione(unittest.TestCase):
    def test_database_alla_versione_4_riceve_la_colonna(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "v4.db"
            vecchio = db.SCHEMA.replace(",\n    -- Costo annuo del fondo (TER) in % (versione 5); '' = non indicato.\n"
                                        "    ter          TEXT NOT NULL DEFAULT ''", "")
            self.assertNotEqual(vecchio, db.SCHEMA)
            con = sqlite3.connect(cfg.percorso_db)
            con.executescript(vecchio + """
                INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il) VALUES (1, 'etf', 'MNDO', 'yahoo', 'EUR', 'x');
                PRAGMA user_version = 4;""")
            con.close()
            db.inizializza()
            con = sqlite3.connect(cfg.percorso_db)
            self.assertEqual(con.execute("SELECT nome, ter FROM strumenti").fetchall(), [("MNDO", "")])
            self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(db.MIGRAZIONI))
            con.close()


if __name__ == "__main__":
    unittest.main()
