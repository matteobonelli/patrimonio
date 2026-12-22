"""Test dell'avvio automatico con Windows (su una cartella temporanea: non tocca quella vera)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import avvia
import avvio_windows


class TestAvvioWindows(unittest.TestCase):
    def test_installa_stato_togli(self):
        with tempfile.TemporaryDirectory() as cartella, mock.patch.object(avvia, "python_ambiente",
                                                                         return_value=Path(cartella) / "python.exe"):
            (Path(cartella) / "python.exe").write_bytes(b"")
            avvio = Path(cartella) / "Startup"
            self.assertFalse(avvio_windows.attivo(avvio))
            file = avvio_windows.installa(avvio)
            self.assertTrue(avvio_windows.attivo(avvio))
            testo = file.read_text(encoding="ascii")
            self.assertIn("--no-browser", testo)
            self.assertIn("-m app", testo)
            self.assertIn(str(avvia.RADICE), testo)
            self.assertIn("/min", testo)
            self.assertTrue(avvio_windows.togli(avvio))
            self.assertFalse(avvio_windows.togli(avvio))          # già tolto
            self.assertFalse(avvio_windows.attivo(avvio))


if __name__ == "__main__":
    unittest.main()