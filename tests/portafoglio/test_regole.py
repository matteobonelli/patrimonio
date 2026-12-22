"""Test di limiti, promemoria, note, tassi dei conti e ruoli (senza Internet)."""
import sqlite3
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.portafoglio import calcoli, regole
from app.config import cfg
from app.util import ErroreDati

JSON = {"Content-Type": "application/json"}


class TestDatabase(unittest.TestCase):
    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript(db.SCHEMA)

    def tearDown(self):
        self.con.close()

    def test_giacenza_media_e_tasso(self):
        e = self.con.execute
        e("INSERT INTO conti (id, nome, tipo, creato_il) VALUES (1, 'il broker', 'conto_corrente', 'x')")
        e("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (1, '2025-06-01', 100000, 'saldo_iniziale', 'x')")
        e("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (1, '2026-01-06', 100000, 'entrata', 'x')")
        g = calcoli.giacenza_media(self.con, 1, 2026, date(2026, 1, 10))
        # 1-5 gennaio: 1.000 €, 6-10 gennaio: 2.000 € → media 1.500 €
        self.assertEqual((g["valore"], g["dal"], g["giorni"]), (Decimal(1500), "2026-01-01", 10))
        self.assertIsNone(calcoli.giacenza_media(self.con, 2, 2026, date(2026, 1, 10)))
        conto = {"tasso": "3", "tasso_nuovo": "2.5", "tasso_dal": "2026-11-27"}
        self.assertEqual(calcoli.tasso_in_vigore(conto, date(2026, 11, 26)), Decimal(3))
        self.assertEqual(calcoli.tasso_in_vigore(conto, date(2026, 11, 27)), Decimal("2.5"))
        self.assertIsNone(calcoli.tasso_in_vigore({"tasso": "", "tasso_nuovo": "", "tasso_dal": ""}, date(2026, 1, 1)))

    def test_impostazioni_validate(self):
        regole.salva_impostazioni(self.con, {"spread_cripto_pct": "0.5", "ribilancia_commissione_eur": "2"})
        self.assertEqual(regole.leggi_impostazioni(self.con)["spread_cripto_pct"], Decimal("0.5"))
        with self.assertRaises(ErroreDati):
            regole.salva_impostazioni(self.con, {"aliquota_azioni_etf": "120"})
        with self.assertRaises(ErroreDati):
            regole.salva_impostazioni(self.con, {"ribilancia_commissione_eur": "-3"})
        self.assertEqual(regole.leggi_impostazioni(self.con)["ribilancia_commissione_eur"], Decimal(2))      # nulla è cambiato

    def test_chiavi_delle_vecchie_regole_ignorate(self):
        regole.salva_impostazioni(self.con, {"azioni_pct": "9", "spese_mensili": "1400", "timing_rsi_alto": "75", "stress_azioni_pct": "35"})
        valori = regole.leggi_impostazioni(self.con)
        for chiave in ("azioni_pct", "spese_mensili", "timing_rsi_alto", "stress_azioni_pct"):
            self.assertNotIn(chiave, valori)


class TestApiRegole(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def test_aggiornamento_di_un_database_esistente(self):
        con = sqlite3.connect(cfg.percorso_db)
        con.executescript("""
            CREATE TABLE conti (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
                                tipo TEXT NOT NULL, creato_il TEXT NOT NULL, saldo_aggiornato_il TEXT);
            CREATE TABLE strumenti (id INTEGER PRIMARY KEY AUTOINCREMENT, classe TEXT NOT NULL, nome TEXT NOT NULL,
                                    sigla TEXT NOT NULL DEFAULT '', isin TEXT NOT NULL DEFAULT '', simbolo TEXT NOT NULL DEFAULT '',
                                    fonte TEXT NOT NULL, borsa TEXT NOT NULL DEFAULT '', valuta TEXT NOT NULL,
                                    quotazione TEXT NOT NULL DEFAULT 'unita', creato_il TEXT NOT NULL);
            INSERT INTO conti (nome, tipo, creato_il) VALUES ('Vecchio', 'conto_corrente', 'x');""")
        con.commit()
        con.close()
        with TestClient(self.app, base_url="http://localhost") as c:
            pan = self.ok(c.get("/api/panoramica"))
            self.assertEqual((pan["conti"][0]["nome"], pan["conti"][0]["tasso"]), ("Vecchio", ""))
            self.assertNotIn("limiti", pan)
