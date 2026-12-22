"""Avvio automatico dell'app quando accedi a Windows (facoltativo).

    python avvio_windows.py installa    l'app parte da sola, in una finestra ridotta a icona
    python avvio_windows.py togli       smette di partire da sola
    python avvio_windows.py stato       dice se è attivo

Mette un piccolo file nella cartella «Esecuzione automatica» di Windows (solo del tuo utente, non
serve essere amministratore) e non cambia nient'altro. Il browser non si apre da solo: usa
http://localhost:8000 (o il segnalibro). Chiudere la finestra ridotta a icona ferma l'app.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import avvia

NOME_FILE = "Patrimonio.cmd"


def cartella_avvio() -> Path:
    base = os.environ.get("APPDATA")
    if not base:
        raise SystemExit("Questa funzione serve solo su Windows.")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def contenuto() -> str:
    # Parte direttamente con l'ambiente dell'app (senza ricontrollare le librerie) e in una finestra ridotta a icona.
    return ("@echo off\r\n"
            f'start "Patrimonio" /min cmd /c "cd /d "{avvia.RADICE}" && "{avvia.python_ambiente()}" -m app --no-browser"\r\n')


def installa(cartella: Path | None = None) -> Path:
    if not avvia.python_ambiente().exists():
        raise SystemExit("Prima avvia l'app almeno una volta con avvia.bat, così si prepara l'ambiente.")
    destinazione = (cartella or cartella_avvio()) / NOME_FILE
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    destinazione.write_text(contenuto(), encoding="ascii", errors="replace", newline="")
    return destinazione


def togli(cartella: Path | None = None) -> bool:
    destinazione = (cartella or cartella_avvio()) / NOME_FILE
    if destinazione.exists():
        destinazione.unlink()
        return True
    return False


def attivo(cartella: Path | None = None) -> bool:
    return ((cartella or cartella_avvio()) / NOME_FILE).exists()


def main() -> int:
    comando = sys.argv[1] if len(sys.argv) > 1 else ""
    if comando == "installa":
        print(f"Fatto: l'app partirà da sola quando accedi a Windows.\n({installa()})")
    elif comando == "togli":
        print("Tolto: l'app non parte più da sola." if togli() else "Non era attivo.")
    elif comando == "stato":
        print("Attivo: l'app parte da sola all'accesso." if attivo() else "Non attivo.")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())