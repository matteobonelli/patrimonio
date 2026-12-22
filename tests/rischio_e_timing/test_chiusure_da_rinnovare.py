"""Quali titoli hanno le chiusure rinnovate ogni giorno: tutti quelli con fonte automatica posseduti ora o in passato."""
import tempfile
import unittest
from pathlib import Path

from app import db
from app.config import cfg
from app.rischio_e_timing import timing


class TestDaRinnovare(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            strumenti = [
                (1, "azione", "Posseduto", "yahoo", "AAA.DE", 0),      # posseduto ora
                (2, "azione", "Venduto", "finnhub", "BBB", 0),         # comprato e poi venduto: serve per i giorni passati
                (3, "azione", "Manuale", "manuale", "", 0),            # prezzo a mano: nessuno storico da scaricare
                (4, "azione", "Mai comprato", "yahoo", "CCC.DE", 0),   # nessuna operazione
                (5, "azione", "Candidato", "yahoo", "DDD.DE", 1),      # candidato, non in portafoglio
                (6, "azione", "Senza simbolo", "yahoo", "", 0),        # fonte automatica ma simbolo vuoto
            ]
            con.executemany("""INSERT INTO strumenti (id, classe, nome, fonte, simbolo, candidato, valuta, creato_il)
                               VALUES (?, ?, ?, ?, ?, ?, 'EUR', 'x')""", strumenti)
            operazioni = [(1, "acquisto", "2026-10-01", "10"), (2, "acquisto", "2026-10-01", "5"),
                          (2, "vendita", "2026-10-20", "5"), (3, "acquisto", "2026-10-01", "1"),
                          (5, "acquisto", "2026-10-01", "1"), (6, "acquisto", "2026-10-01", "1")]
            con.executemany("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, creato_il)
                               VALUES (?, ?, ?, ?, '10', 'EUR', 'x')""", operazioni)

    def tearDown(self):
        self.cartella.cleanup()

    def test_posseduti_ora_e_in_passato_con_fonte_automatica(self):
        with db.apri() as con:
            ids = [s["id"] for s in timing.da_rinnovare(con)]
        self.assertEqual(ids, [1, 2])


if __name__ == "__main__":
    unittest.main()
