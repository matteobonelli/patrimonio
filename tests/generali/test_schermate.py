"""Prova delle schermate: avvia l'app su un database temporaneo e apre le pagine in un browser vero
(Edge o Chrome, senza finestra) per percorrere sezioni e moduli e segnalare ogni errore di JavaScript.
Senza Internet e senza toccare i tuoi dati. Si salta da sola se non trova Edge o Chrome."""
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

RADICE = Path(__file__).resolve().parent.parent.parent
BROWSER = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
]


def trova_browser():
    return next((p for p in BROWSER if Path(p).exists()), None)


def porta_libera():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def chiama(base, metodo, percorso, corpo=None):
    richiesta = urllib.request.Request(base + percorso, method=metodo,
                                       data=json.dumps(corpo).encode() if corpo is not None else None,
                                       headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(richiesta, timeout=15) as r:
        return json.loads(r.read() or b"{}")


@unittest.skipUnless(trova_browser(), "Edge o Chrome non trovati")
@unittest.skipIf(os.environ.get("SALTA_SCHERMATE"), "SALTA_SCHERMATE impostata")
class TestSchermate(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        self.porta = porta_libera()
        self.base = f"http://127.0.0.1:{self.porta}"
        # Nessuna chiave e nessun Yahoo: il test non deve chiamare Internet (le variabili già presenti
        # hanno la precedenza sul file .env).
        ambiente = {**os.environ, "FINNHUB_API_KEY": "", "TWELVEDATA_API_KEY": "", "COINGECKO_API_KEY": "",
                    "YAHOO_ATTIVO": "0", "CONSENTI_RETE_LOCALE": "false", "PYTHONIOENCODING": "utf-8"}
        self.server = subprocess.Popen(
            [sys.executable, "-m", "app", "--db", str(Path(self.cartella.name) / "prova.db"), "--porta", str(self.porta),
             "--no-browser"], cwd=RADICE, env=ambiente, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                chiama(self.base, "GET", "/api/accesso")
                break
            except (urllib.error.URLError, ConnectionError, OSError):
                time.sleep(0.2)
        else:
            self.fail("L'app di prova non è partita")
        self.semina()

    def tearDown(self):
        self.server.terminate()
        try:
            self.server.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.server.kill()
        for _ in range(10):                   # il browser può tenere ancora aperto il profilo per un attimo
            try:
                self.cartella.cleanup()
                break
            except PermissionError:
                time.sleep(0.5)

    def semina(self):
        oggi = date.today().isoformat()
        conto = chiama(self.base, "POST", "/api/conti", {"nome": "Conto", "tipo": "conto_corrente", "saldo": "2.500"})["id"]
        chiama(self.base, "POST", "/api/conti", {"nome": "Contanti", "tipo": "contanti", "saldo": "100"})
        chiama(self.base, "POST", "/api/movimenti", {"conto_id": conto, "tipo": "uscita", "data": oggi,
                                                      "importo": "50", "descrizione": "Spesa", "categoria": "Casa"})
        for nome, classe, prezzo, qta in (("BTP 2030", "obbligazione", "99,5", "10000"), ("Fondo prova", "etf", "100", "5")):
            chiama(self.base, "POST", "/api/posizioni", {
                "strumento": {"classe": classe, "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                "operazione": {"data": oggi, "quantita": qta, "prezzo": "98" if classe == "obbligazione" else "90",
                               "commissioni": "2"},
                "prezzo_manuale": {"prezzo": prezzo}})

    def test_percorso_delle_schermate(self):
        # La pagina di prova manda l'esito a questo piccolo server, su una porta indicata nell'indirizzo.
        ricevuto = []

        class Ricevitore(BaseHTTPRequestHandler):
            def do_POST(self):
                ricevuto.append(self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8"))
                self.send_response(200)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.end_headers()

            def log_message(self, *args):
                pass

        ascolto = HTTPServer(("127.0.0.1", 0), Ricevitore)
        threading.Thread(target=ascolto.serve_forever, daemon=True).start()
        profilo = Path(self.cartella.name) / "profilo"
        browser = subprocess.Popen(
            [trova_browser(), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
             f"--user-data-dir={profilo}", "--enable-logging=stderr", "--v=0",
             f"{self.base}/prova-schermate.html?esito={ascolto.server_address[1]}"],
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        fine = time.monotonic() + 120
        while not ricevuto and time.monotonic() < fine:
            time.sleep(0.3)
        browser.kill()
        registro = browser.communicate()[1]
        ascolto.shutdown()
        self.assertTrue(ricevuto, "La pagina di prova non ha prodotto un esito entro 2 minuti")
        esito = json.loads(ricevuto[0])
        # Errori di JavaScript già in fase di caricamento: il browser li scrive nel suo registro.
        console = [riga for riga in registro.splitlines()
                   if "CONSOLE" in riga and re.search(r"uncaught|error", riga, re.I)]
        falliti = [p for p in esito["passi"] if not p["ok"]]
        self.assertEqual(falliti, [], "Passi non riusciti")
        self.assertEqual(esito["errori"], [], "Errori di JavaScript durante il percorso")
        self.assertEqual(console, [], "Errori nella console del browser")
        self.assertGreaterEqual(len(esito["passi"]), 15)


if __name__ == "__main__":
    unittest.main()
