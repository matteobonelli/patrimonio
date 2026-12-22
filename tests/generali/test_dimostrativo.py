"""La dimostrazione (`--demo`) riempie un database a parte e non tocca quello vero."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import dimostrativo
from app.config import cfg
from app.db import apri


class Dimostrativo(unittest.TestCase):
    def test_riempie_un_database_a_parte(self):
        with tempfile.TemporaryDirectory() as tmp:
            vero = Path(tmp) / "patrimonio.db"
            vero.write_bytes(b"dati veri")
            with mock.patch.object(dimostrativo, "CARTELLA", Path(tmp) / "demo"), \
                    mock.patch.multiple(cfg, percorso_db=vero, finnhub_key="x", twelvedata_key="x",
                                        coingecko_key="x", yahoo_attivo=True):
                for _ in range(2):                      # rifarla non raddoppia niente
                    dimostrativo.prepara()
                    with apri() as con:
                        conta = lambda t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                        self.assertEqual((conta("conti"), conta("strumenti"), conta("storico")), (3, 5, 0))
                        self.assertGreater(conta("movimenti"), 100)
                        saldi = [r[0] for r in con.execute(
                            "SELECT SUM(importo_cent) FROM movimenti GROUP BY conto_id")]
                        self.assertTrue(all(s > 0 for s in saldi), saldi)
                self.assertFalse(cfg.yahoo_attivo)
                self.assertEqual(cfg.finnhub_key, "")
            self.assertEqual(vero.read_bytes(), b"dati veri")


if __name__ == "__main__":
    unittest.main()
