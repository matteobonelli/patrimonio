"""Test delle copie di sicurezza automatiche e della versione dello schema (senza Internet)."""
import sqlite3
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

from app import db
from app.db import connessione
from app.sicurezza import copie
from app.config import cfg
from app.util import oggi

SCHEMA_VECCHIO = """
    CREATE TABLE conti (id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        tipo TEXT NOT NULL, creato_il TEXT NOT NULL, saldo_aggiornato_il TEXT);
    CREATE TABLE strumenti (id INTEGER PRIMARY KEY AUTOINCREMENT, classe TEXT NOT NULL, nome TEXT NOT NULL,
                            sigla TEXT NOT NULL DEFAULT '', isin TEXT NOT NULL DEFAULT '', simbolo TEXT NOT NULL DEFAULT '',
                            fonte TEXT NOT NULL, borsa TEXT NOT NULL DEFAULT '', valuta TEXT NOT NULL,
                            quotazione TEXT NOT NULL DEFAULT 'unita', creato_il TEXT NOT NULL);
    INSERT INTO conti (nome, tipo, creato_il) VALUES ('Vecchio', 'conto_corrente', 'x');"""


def leggi(percorso, sql):
    con = sqlite3.connect(percorso)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def versione(percorso):
    return leggi(percorso, "PRAGMA user_version")[0][0]


def colonne(percorso, tabella):
    return {r[1] for r in leggi(percorso, f"PRAGMA table_info({tabella})")}


class ConDatabaseTemporaneo(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"

    def tearDown(self):
        self.cartella.cleanup()

    def crea_database_vecchio(self):
        con = sqlite3.connect(cfg.percorso_db)
        con.executescript(SCHEMA_VECCHIO)
        con.close()


class TestCopie(ConDatabaseTemporaneo):
    def test_una_copia_al_giorno_completa(self):
        self.assertIsNone(copie.copia_del_giorno())             # senza dati non c'è nulla da copiare
        self.assertFalse(cfg.percorso_db.exists())
        self.assertEqual(copie.stato(), {"ultima": None, "quante": 0, "da_tenere": copie.DA_TENERE})

        db.inizializza()
        with db.apri() as con:
            con.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES ('Conto', 'contanti', 'x')")
        creata = copie.copia_del_giorno()
        self.assertEqual(creata, copie.cartella() / f"patrimonio-{oggi().isoformat()}.db")
        self.assertEqual(leggi(creata, "SELECT nome FROM conti"), [("Conto",)])
        self.assertEqual(versione(creata), len(db.MIGRAZIONI))
        self.assertEqual(copie.stato(), {"ultima": oggi().isoformat(), "quante": 1, "da_tenere": copie.DA_TENERE})

        # La seconda volta nello stesso giorno non fa nulla: resta lo stato di inizio giornata.
        with db.apri() as con:
            con.execute("DELETE FROM conti")
        self.assertIsNone(copie.copia_del_giorno())
        self.assertEqual(leggi(creata, "SELECT nome FROM conti"), [("Conto",)])
        self.assertEqual([f.name for f in copie.cartella().iterdir()], [creata.name])   # nessun file provvisorio

    def test_restano_solo_le_ultime_copie_giornaliere(self):
        db.inizializza()
        copie.cartella().mkdir()
        for n in range(1, 20):
            (copie.cartella() / f"patrimonio-{(oggi() - timedelta(days=n)).isoformat()}.db").write_bytes(b"x")
        altri = [copie.cartella() / "patrimonio-2020-01-01-prima-della-versione-1.db", copie.cartella() / "appunti.txt"]
        for f in altri:
            f.write_bytes(b"x")

        copie.copia_del_giorno()
        rimaste = [f.name for f in copie.automatiche()]
        self.assertEqual(len(rimaste), copie.DA_TENERE)
        self.assertEqual(rimaste[0], f"patrimonio-{oggi().isoformat()}.db")
        self.assertEqual(rimaste[-1], f"patrimonio-{(oggi() - timedelta(days=copie.DA_TENERE - 1)).isoformat()}.db")
        self.assertTrue(all(f.exists() for f in altri))         # gli altri file della cartella non si toccano


class TestCopiaEsterna(ConDatabaseTemporaneo):
    def setUp(self):
        super().setUp()
        self.fuori = tempfile.TemporaryDirectory()
        self.esterna = Path(self.fuori.name) / "Copie"
        db.inizializza()
        with db.apri() as con:
            con.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES ('Conto', 'contanti', 'x')")

    def tearDown(self):
        self.fuori.cleanup()
        super().tearDown()

    def test_scelta_prova_e_copia_giornaliera(self):
        with db.apri() as con:
            self.assertEqual(copie.stato_esterna(con), {"attiva": False})
            copie.imposta_esterna(con, f' "{self.esterna}" ')      # accetta anche virgolette e spazi
            stato = copie.stato_esterna(con)
        oggi_db = self.esterna / f"patrimonio-{oggi().isoformat()}.db"
        self.assertEqual(leggi(oggi_db, "SELECT nome FROM conti"), [("Conto",)])
        self.assertEqual((stato["attiva"], stato["errore"], stato["giorni"]), (True, None, 0))

        with db.apri() as con:                                      # nello stesso giorno non rifà nulla
            self.assertFalse(copie.copia_esterna(con))

    def test_rifiuta_percorsi_non_validi_senza_salvare(self):
        for testo in ("", "relativa\\cartella", str(cfg.percorso_db.parent), str(copie.cartella())):
            with db.apri() as con, self.assertRaises(ValueError):
                copie.imposta_esterna(con, testo)
        with db.apri() as con:
            self.assertEqual(copie.stato_esterna(con), {"attiva": False})
        # Una cartella dove non si può scrivere (qui: un file al posto della cartella).
        occupato = Path(self.fuori.name) / "file"
        occupato.write_bytes(b"x")
        with db.apri() as con, self.assertRaises(ValueError):
            copie.imposta_esterna(con, str(occupato / "sotto"))

    def test_errore_registrato_e_ripresa(self):
        with db.apri() as con:
            copie.imposta_esterna(con, str(self.esterna))
        with db.apri() as con:                                      # simula un giorno dopo con disco non raggiungibile
            con.execute("UPDATE impostazioni SET valore = ? WHERE chiave = ?",
                        (str(Path(self.fuori.name) / "file" / "x"), copie.CHIAVE_CARTELLA))
        (Path(self.fuori.name) / "file").write_bytes(b"x")
        with db.apri() as con:
            self.assertFalse(copie.copia_esterna(con))
            self.assertTrue(copie.stato_esterna(con)["errore"])
        with db.apri() as con:                                      # il disco torna: si riprende e l'errore sparisce
            con.execute("UPDATE impostazioni SET valore = ? WHERE chiave = ?", (str(self.esterna), copie.CHIAVE_CARTELLA))
            con.execute("DELETE FROM impostazioni WHERE chiave = ?", (copie.CHIAVE_ULTIMA,))
            (self.esterna / f"patrimonio-{oggi().isoformat()}.db").unlink()
            self.assertTrue(copie.copia_esterna(con))
            self.assertIsNone(copie.stato_esterna(con)["errore"])

    def test_restano_le_ultime_e_gli_altri_file_non_si_toccano(self):
        with db.apri() as con:
            copie.imposta_esterna(con, str(self.esterna))
        for n in range(1, 40):
            (self.esterna / f"patrimonio-{(oggi() - timedelta(days=n)).isoformat()}.db").write_bytes(b"x")
        altro = self.esterna / "foto.jpg"
        altro.write_bytes(b"x")
        with db.apri() as con:
            con.execute("UPDATE impostazioni SET valore = ? WHERE chiave = ?", ("x", copie.CHIAVE_ULTIMA))
        (self.esterna / f"patrimonio-{oggi().isoformat()}.db").unlink()
        with db.apri() as con:
            copie.copia_esterna(con)
        nomi = sorted(f.name for f in self.esterna.iterdir() if copie.AUTOMATICA.match(f.name))
        self.assertEqual(len(nomi), copie.DA_TENERE_ESTERNE)
        self.assertTrue(altro.exists())

    def test_prova_della_copia_esterna(self):
        with db.apri() as con, self.assertRaises(ValueError):                # non attiva
            copie.prova_esterna(con, len(db.MIGRAZIONI))
        copie.copia_del_giorno()                                           # la gemella sul PC, stesso momento
        with db.apri() as con:
            copie.imposta_esterna(con, str(self.esterna))
            esito = copie.prova_esterna(con, len(db.MIGRAZIONI))
            self.assertTrue(esito["riuscita"], esito)
            self.assertEqual((esito["confronto"], esito["contenuto"]["conti"]), ("uguale", 1))
            self.assertEqual(copie.stato_esterna(con)["prova"]["giorno"], oggi().isoformat())

        # La copia sul PC dello stesso giorno ha un conto in più: si apre, ma non coincide.
        gemella = copie.cartella() / f"patrimonio-{oggi().isoformat()}.db"
        c = sqlite3.connect(gemella)
        c.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES ('Altro', 'contanti', 'x')")
        c.commit()
        c.close()
        with db.apri() as con:
            esito = copie.prova_esterna(con, len(db.MIGRAZIONI))
        self.assertTrue(esito["riuscita"])
        self.assertEqual(esito["confronto"], "diverso")
        self.assertIn("conti", esito["messaggio"])

        # Copie dello stesso giorno ma fatte in momenti diversi: niente confronto.
        import os
        vecchio = gemella.stat().st_mtime - 3600
        os.utime(gemella, (vecchio, vecchio))
        with db.apri() as con:
            esito = copie.prova_esterna(con, len(db.MIGRAZIONI))
        self.assertEqual((esito["riuscita"], esito["confronto"]), (True, "momenti_diversi"))

        # Un file rovinato con una data più recente: è l'ultimo, quindi la prova non riesce (e resta registrata).
        (self.esterna / f"patrimonio-{(oggi() + timedelta(days=1)).isoformat()}.db").write_bytes(b"non un database")
        with db.apri() as con:
            esito = copie.prova_esterna(con, len(db.MIGRAZIONI))
            self.assertFalse(esito["riuscita"])
            self.assertFalse(copie.stato_esterna(con)["prova"]["riuscita"])
            copie.togli_esterna(con)                                         # togliendola si dimentica anche la prova
            self.assertEqual(copie.stato_esterna(con), {"attiva": False})

    def test_togliere_la_copia_esterna_lascia_i_file(self):
        with db.apri() as con:
            copie.imposta_esterna(con, str(self.esterna))
            copie.togli_esterna(con)
            self.assertEqual(copie.stato_esterna(con), {"attiva": False})
            self.assertFalse(copie.copia_esterna(con))
        self.assertEqual(len(list(self.esterna.iterdir())), 1)


class TestVersioneSchema(ConDatabaseTemporaneo):
    def test_un_database_nuovo_nasce_aggiornato(self):
        db.inizializza()
        self.assertEqual(versione(cfg.percorso_db), len(db.MIGRAZIONI))
        self.assertFalse(copie.cartella().exists())             # niente da mettere al sicuro

    def test_un_database_esistente_viene_copiato_e_poi_aggiornato(self):
        self.crea_database_vecchio()
        db.inizializza()
        self.assertEqual(versione(cfg.percorso_db), len(db.MIGRAZIONI))
        self.assertLessEqual({"tasso", "soglia_bollo_cent"}, colonne(cfg.percorso_db, "conti"))
        self.assertIn("ruolo", colonne(cfg.percorso_db, "strumenti"))
        self.assertEqual(leggi(cfg.percorso_db, "SELECT nome, tasso FROM conti"), [("Vecchio", "")])

        # La copia contiene i dati com'erano prima dell'aggiornamento.
        prima = copie.cartella() / f"patrimonio-{oggi().isoformat()}-prima-della-versione-{len(db.MIGRAZIONI)}.db"
        self.assertEqual(leggi(prima, "SELECT nome FROM conti"), [("Vecchio",)])
        self.assertNotIn("tasso", colonne(prima, "conti"))
        self.assertEqual(versione(prima), 0)

        db.inizializza()                                        # già aggiornato: nessuna nuova copia
        self.assertEqual([f.name for f in copie.cartella().iterdir()], [prima.name])

    def test_dalla_versione_1_i_movimenti_ricevono_i_collegamenti(self):
        # Database com'era alla versione 1: movimenti senza gruppo e operazione_id, con dati dentro.
        vecchio = db.SCHEMA.replace(
            ",\n    gruppo        TEXT,\n    operazione_id INTEGER REFERENCES operazioni(id) ON DELETE CASCADE", "")
        self.assertNotEqual(vecchio, db.SCHEMA)
        con = sqlite3.connect(cfg.percorso_db)
        con.executescript(vecchio + """
            INSERT INTO conti (id, nome, tipo, creato_il) VALUES (1, 'il broker', 'conto_corrente', 'x');
            INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (1, '2026-11-13', 404900, 'saldo_iniziale', 'x');
            INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il) VALUES (1, 'etf', 'MNDO', 'yahoo', 'EUR', 'x');
            INSERT INTO operazioni (id, strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                VALUES (1, 1, 'acquisto', '2026-11-13', '1', '100', 'EUR', 'x');
            PRAGMA user_version = 1;""")
        con.close()

        db.inizializza()
        self.assertEqual(versione(cfg.percorso_db), len(db.MIGRAZIONI))
        self.assertLessEqual({"gruppo", "operazione_id"}, colonne(cfg.percorso_db, "movimenti"))
        self.assertEqual(leggi(cfg.percorso_db, "SELECT importo_cent, tipo, gruppo, operazione_id FROM movimenti"),
                         [(404900, "saldo_iniziale", None, None)])        # i movimenti esistenti restano com'erano
        prima = copie.cartella() / f"patrimonio-{oggi().isoformat()}-prima-della-versione-{len(db.MIGRAZIONI)}.db"
        self.assertNotIn("gruppo", colonne(prima, "movimenti"))

        # La colonna aggiunta funziona come nello schema nuovo: eliminata l'operazione, sparisce il suo movimento.
        with db.apri() as con:
            con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il, operazione_id)
                           VALUES (1, '2026-11-13', -10000, 'investimento', 'x', 1)""")
            con.execute("DELETE FROM operazioni WHERE id = 1")
            self.assertEqual(con.execute("SELECT COUNT(*) FROM movimenti").fetchone()[0], 1)

    def test_dalla_versione_2_nascono_le_tabelle_degli_obiettivi(self):
        con = sqlite3.connect(cfg.percorso_db)
        con.executescript(db.SCHEMA + """
            DROP TABLE obiettivi_fonti; DROP TABLE obiettivi_risparmio;
            INSERT INTO conti (id, nome, tipo, creato_il) VALUES (1, 'il broker', 'conto_corrente', 'x');
            PRAGMA user_version = 2;""")
        con.close()
        db.inizializza()
        self.assertEqual(versione(cfg.percorso_db), len(db.MIGRAZIONI))
        self.assertEqual(leggi(cfg.percorso_db, "SELECT nome FROM conti"), [("il broker",)])
        self.assertEqual(leggi(cfg.percorso_db, "SELECT COUNT(*) FROM obiettivi_risparmio"), [(0,)])
        prima = copie.cartella() / f"patrimonio-{oggi().isoformat()}-prima-della-versione-{len(db.MIGRAZIONI)}.db"
        self.assertTrue(prima.exists())

    def test_dalla_versione_3_le_posizioni_ricevono_le_soglie(self):
        vecchio = db.SCHEMA.replace(""",
    -- Avvisi di prezzo (versione 4): soglie nella valuta dello strumento ('' = nessuna), nota con la
    -- tesi da rileggere e lato dell'ultimo avviso già visto ('sotto', 'sopra' o '').
    soglia_sotto TEXT NOT NULL DEFAULT '',
    soglia_sopra TEXT NOT NULL DEFAULT '',
    nota_soglia  TEXT NOT NULL DEFAULT '',
    soglia_vista TEXT NOT NULL DEFAULT ''""", "")
        self.assertNotEqual(vecchio, db.SCHEMA)
        con = sqlite3.connect(cfg.percorso_db)
        con.executescript(vecchio + """
            INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il) VALUES (1, 'etf', 'MNDO', 'yahoo', 'EUR', 'x');
            PRAGMA user_version = 3;""")
        con.close()
        db.inizializza()
        self.assertEqual(versione(cfg.percorso_db), len(db.MIGRAZIONI))
        self.assertLessEqual({"soglia_sotto", "soglia_sopra", "nota_soglia", "soglia_vista"}, colonne(cfg.percorso_db, "strumenti"))
        self.assertEqual(leggi(cfg.percorso_db, "SELECT nome, soglia_sotto, nota_soglia FROM strumenti"), [("MNDO", "", "")])
        prima = copie.cartella() / f"patrimonio-{oggi().isoformat()}-prima-della-versione-{len(db.MIGRAZIONI)}.db"
        self.assertNotIn("soglia_sotto", colonne(prima, "strumenti"))

    def test_un_aggiornamento_fallito_non_lascia_tracce(self):
        def rotto(con):
            con.execute("ALTER TABLE conti ADD COLUMN a_meta TEXT")
            con.execute("UPDATE conti SET nome = 'Rovinato'")
            raise ValueError("errore a metà aggiornamento")

        self.crea_database_vecchio()
        with mock.patch.object(connessione, "MIGRAZIONI", [*db.MIGRAZIONI, rotto]):
            with self.assertRaises(ValueError):
                db.inizializza()
            precedente = len(connessione.MIGRAZIONI) - 1
        self.assertEqual(versione(cfg.percorso_db), precedente)   # gli aggiornamenti riusciti restano
        self.assertNotIn("a_meta", colonne(cfg.percorso_db, "conti"))
        self.assertEqual(leggi(cfg.percorso_db, "SELECT nome FROM conti"), [("Vecchio",)])

    def test_un_database_piu_recente_viene_rifiutato(self):
        db.inizializza()
        con = sqlite3.connect(cfg.percorso_db)
        con.execute(f"PRAGMA user_version = {len(db.MIGRAZIONI) + 1}")
        con.close()
        with self.assertRaises(RuntimeError):
            db.inizializza()


if __name__ == "__main__":
    unittest.main()
