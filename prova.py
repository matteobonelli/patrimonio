"""Esegue tutti i test dell'app:  python prova.py

Non usa Internet né i tuoi dati. Con  --veloce  salta la prova delle schermate (apre un browser senza finestra, circa 20 secondi).
Con  --salva "motivo"  e solo se tutto passa, salva anche una copia del codice in copie-codice/
(senza chiavi, dati e ambiente), da usare prima di una modifica.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import zipfile
from datetime import date
from pathlib import Path

import avvia

RADICE = avvia.RADICE
ESCLUSI = {".env", "dati", ".venv", "copie-codice", "__pycache__"}


def esegui_test(veloce: bool = False) -> tuple[bool, str]:
    """Lancia i test con l'ambiente dell'app. Restituisce (tutti passati, riepilogo)."""
    ambiente = {**os.environ, **({"SALTA_SCHERMATE": "1"} if veloce else {})}
    r = subprocess.run([str(avvia.python_ambiente()), "-W", "ignore", "-m", "unittest", "discover", "-s", "tests", "-t", "."],
                       cwd=RADICE, env=ambiente, capture_output=True, text=True, encoding="utf-8", errors="replace")
    uscita = r.stdout + r.stderr
    trovato = re.search(r"Ran (\d+) tests?", uscita)
    quanti = int(trovato.group(1)) if trovato else 0
    if r.returncode == 0 and quanti:
        saltati = re.search(r"skipped=(\d+)", uscita)
        nota = f" ({saltati.group(1)} saltati: browser non trovato o --veloce)" if saltati else ""
        return True, f"Tutto a posto: {quanti - (int(saltati.group(1)) if saltati else 0)} test passati{nota}."
    # Con un errore si mostra la parte utile, non le migliaia di righe di avvisi.
    righe = [r for r in uscita.splitlines() if r.strip()]
    return False, "Qualcosa non va:\n\n" + "\n".join(righe[-40:])


def salva_codice(motivo: str) -> Path:
    """Zip del codice in copie-codice/AAAA-MM-GG-motivo.zip (mai sovrascrive: aggiunge un numero)."""
    nome = re.sub(r"[^a-z0-9]+", "-", motivo.lower()).strip("-") or "copia"
    cartella = RADICE / "copie-codice"
    cartella.mkdir(exist_ok=True)
    destinazione = cartella / f"{date.today().isoformat()}-{nome}.zip"
    n = 1
    while destinazione.exists():
        n += 1
        destinazione = cartella / f"{date.today().isoformat()}-{nome}-{n}.zip"
    with zipfile.ZipFile(destinazione, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(RADICE.rglob("*")):
            relativo = f.relative_to(RADICE)
            if f.is_file() and not (set(relativo.parts) & ESCLUSI) and f.suffix != ".pyc":
                z.write(f, relativo)
    return destinazione


def main() -> int:
    argomenti = sys.argv[1:]
    salva, veloce = "--salva" in argomenti, "--veloce" in argomenti
    motivo = " ".join(a for a in argomenti if a not in ("--salva", "--veloce")) or "prima-di-una-modifica"
    try:
        avvia.prepara_ambiente()
    except subprocess.CalledProcessError:
        print("Non riesco a preparare l'ambiente. Controlla la connessione a Internet e riprova.")
        return 1
    print("Eseguo i test...")
    ok, riepilogo = esegui_test(veloce)
    print(riepilogo)
    if ok and salva:
        print(f"Copia del codice salvata in: {salva_codice(motivo)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
