"""Avvia Patrimonio con un solo comando:  python avvia.py

Alla prima esecuzione prepara l'ambiente (cartella .venv) e installa le librerie
necessarie; le volte successive parte subito.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
import sys
from pathlib import Path

RADICE = Path(__file__).resolve().parent
AMBIENTE = RADICE / ".venv"
REQUISITI = RADICE / "requirements.txt"
SEGNO = AMBIENTE / ".requisiti-installati"


def python_ambiente() -> Path:
    if sys.platform == "win32":
        return AMBIENTE / "Scripts" / "python.exe"
    return AMBIENTE / "bin" / "python"


def prepara_ambiente() -> None:
    impronta = hashlib.sha256(REQUISITI.read_bytes()).hexdigest()
    if python_ambiente().exists() and SEGNO.exists() and SEGNO.read_text().strip() == impronta:
        return
    if not python_ambiente().exists():
        print("Prima esecuzione: preparo l'ambiente (richiede un minuto e la connessione a Internet)...")
        subprocess.check_call([sys.executable, "-m", "venv", str(AMBIENTE)])
    print("Installo le librerie necessarie...")
    subprocess.check_call([str(python_ambiente()), "-m", "pip", "install", "--quiet",
                           "--disable-pip-version-check", "-r", str(REQUISITI)])
    SEGNO.write_text(impronta)


def main() -> int:
    if sys.version_info < (3, 10):
        print("Serve Python 3.10 o successivo. Scaricalo da https://www.python.org/downloads/")
        return 1
    try:
        prepara_ambiente()
    except subprocess.CalledProcessError:
        print("\nInstallazione non riuscita. Controlla la connessione a Internet e riprova.")
        return 1
    if not (RADICE / ".env").exists():
        shutil.copy(RADICE / ".env.example", RADICE / ".env")
        print("Ho creato il file .env: aprilo e inserisci le chiavi API (vedi README.md).")
    processo = subprocess.Popen([str(python_ambiente()), "-m", "app", *sys.argv[1:]], cwd=RADICE)
    while True:
        try:
            return processo.wait()
        except KeyboardInterrupt:
            # Ctrl+C arriva anche all'app, che si chiude da sola: qui si aspetta che abbia finito.
            continue


if __name__ == "__main__":
    sys.exit(main())
