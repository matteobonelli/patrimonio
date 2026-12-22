"""Cartella degli estratti: l'app cerca da sola, in una cartella scelta (di solito Download), gli estratti conto
di Broker Demo (CSV) e BancaDemo (xlsx) scaricati di recente, e li propone nella carta «Da fare».

Un file si propone solo se importarlo porterebbe qualcosa di nuovo (operazioni, movimenti, dividendi, acquisti
scritti a mano da correggere): così un estratto già importato sparisce da solo, senza tenere un registro.
Non conta la sola rettifica del saldo, perché un estratto vecchio ha un saldo vecchio.
Il file non si importa da qui: il suo contenuto va nella stessa anteprima della scelta a mano (rotte di estratti).

Impostazioni (nessuna migrazione): `estratti_cartella` (percorso) e `estratti_ignorati` (JSON, file da non
riproporre: nome, dimensione e ora di modifica, così un file nuovo con lo stesso nome torna a comparire).
"""
from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from app.portafoglio import estratti
from app.util import ErroreDati

CHIAVE_CARTELLA = "estratti_cartella"
CHIAVE_IGNORATI = "estratti_ignorati"
GIORNI_RECENTI = 45          # si guardano solo i file modificati negli ultimi 45 giorni
MASSIMO_FILE = 15            # e al più i 15 più recenti tra quelli con l'estensione giusta
MASSIMA_DIMENSIONE = 5_000_000
ESTENSIONI = {".csv", ".xlsx"}
IGNORATI_DA_TENERE = 100


def _leggi(con: sqlite3.Connection, chiave: str) -> str | None:
    r = con.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,)).fetchone()
    return r[0] if r else None


def _scrivi(con: sqlite3.Connection, chiave: str, valore: str | None) -> None:
    if valore is None:
        con.execute("DELETE FROM impostazioni WHERE chiave = ?", (chiave,))
    else:
        con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                       ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, valore))


def suggerita() -> str | None:
    """La cartella Download dell'utente, se esiste."""
    download = Path.home() / "Downloads"
    return str(download) if download.is_dir() else None


def imposta(con: sqlite3.Connection, testo: str) -> None:
    """Sceglie la cartella da guardare; vuota la toglie. Solleva ErroreDati con un messaggio da mostrare."""
    testo = (testo or "").strip().strip('"').strip()
    if not testo:
        _scrivi(con, CHIAVE_CARTELLA, None)
        return
    cartella = Path(testo)
    if not cartella.is_absolute():
        raise ErroreDati("Scrivi il percorso completo, ad esempio C:\\Users\\nome\\Downloads")
    if not cartella.is_dir():
        raise ErroreDati("Non trovo questa cartella: controlla il percorso")
    _scrivi(con, CHIAVE_CARTELLA, str(cartella))


def _ignorati(con: sqlite3.Connection) -> list[str]:
    try:
        valore = json.loads(_leggi(con, CHIAVE_IGNORATI) or "[]")
    except ValueError:
        return []
    return [v for v in valore if isinstance(v, str)] if isinstance(valore, list) else []


def _impronta(f: Path, info) -> str:
    return f"{f.name}|{info.st_size}|{int(info.st_mtime)}"


def _candidati(cartella: Path) -> list[tuple[Path, object]]:
    """I file recenti con estensione .csv o .xlsx, dal più nuovo."""
    limite = time.time() - GIORNI_RECENTI * 86400
    trovati = []
    for f in cartella.iterdir():
        if f.suffix.lower() not in ESTENSIONI or f.name.startswith("~$"):
            continue
        try:
            info = f.stat()
        except OSError:
            continue
        if f.is_file() and info.st_mtime >= limite and 0 < info.st_size <= MASSIMA_DIMENSIONE:
            trovati.append((f, info))
    trovati.sort(key=lambda x: x[1].st_mtime, reverse=True)
    return trovati[:MASSIMO_FILE]


def novita(descrizione: dict) -> dict:
    """Quante cose nuove porterebbe l'estratto (dalla descrizione dell'anteprima), senza la rettifica del saldo."""
    return {"operazioni": descrizione["operazioni_nuove"] + descrizione["operazioni_collegate"]
                          + len(descrizione["operazioni_corrette"]),
            "movimenti": len(descrizione["movimenti"]) + len(descrizione["movimenti_collegati"]),
            "dividendi": len(descrizione["dividendi"])}


def trovati(con: sqlite3.Connection) -> dict:
    """Gli estratti della cartella che porterebbero qualcosa di nuovo."""
    testo = _leggi(con, CHIAVE_CARTELLA)
    esito = {"cartella": testo, "suggerita": suggerita(), "file": [], "errore": None}
    if not testo:
        return esito
    cartella = Path(testo)
    if not cartella.is_dir():
        esito["errore"] = "Non raggiungo la cartella degli estratti: controlla che esista"
        return esito
    ignorati = set(_ignorati(con))
    try:
        candidati = _candidati(cartella)
    except OSError as e:
        esito["errore"] = f"Non riesco a leggere la cartella degli estratti ({e.strerror or e})"
        return esito
    for f, info in candidati:
        impronta = _impronta(f, info)
        if impronta in ignorati:
            continue
        try:
            piano = estratti.piano_da_contenuto(con, f.read_bytes())
        except Exception:                  # noqa: BLE001 — in Download c'è di tutto: un file strano non deve
            continue                       # nascondere gli altri; non è un estratto (o non si legge) e si salta
        n = novita(estratti.descrivi(piano))
        if not any(n.values()):
            continue
        conto = piano.get("saldo") and piano["saldo"]["conto"]
        esito["file"].append({"nome": f.name, "impronta": impronta, "tipo": piano["tipo"],
                              "banca": "Broker Demo" if piano["tipo"] == "tr" else "BancaDemo", "conto": conto or None,
                              "modificato": datetime.fromtimestamp(info.st_mtime).isoformat(timespec="minutes"),
                              "novita": n})
    return esito


def _file(con: sqlite3.Connection, nome: str) -> Path:
    """Il file della cartella con quel nome; solo un nome semplice, mai un percorso."""
    testo = _leggi(con, CHIAVE_CARTELLA)
    if not testo:
        raise ErroreDati("Non hai scelto la cartella degli estratti")
    nome = str(nome or "")
    if not nome or Path(nome).name != nome or nome in (".", "..") or Path(nome).suffix.lower() not in ESTENSIONI:
        raise ErroreDati("Nome del file non valido")
    f = Path(testo) / nome
    if not f.is_file():
        raise ErroreDati("Il file non c'è più nella cartella degli estratti")
    if f.stat().st_size > MASSIMA_DIMENSIONE:
        raise ErroreDati("Il file è troppo grande")
    return f


def contenuto(con: sqlite3.Connection, nome: str) -> bytes:
    """Il contenuto di un estratto della cartella, controllato: deve essere un estratto riconosciuto."""
    grezzo = _file(con, nome).read_bytes()
    estratti.riconosci(grezzo)
    return grezzo


def ignora(con: sqlite3.Connection, nome: str) -> None:
    """Non proporre più questo file (finché non cambia)."""
    f = _file(con, nome)
    impronta = _impronta(f, f.stat())
    elenco = [i for i in _ignorati(con) if i != impronta] + [impronta]
    _scrivi(con, CHIAVE_IGNORATI, json.dumps(elenco[-IGNORATI_DA_TENERE:], ensure_ascii=False))
