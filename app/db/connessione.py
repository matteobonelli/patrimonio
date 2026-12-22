"""Apertura del database, creazione e aggiornamento all'avvio, letture comode."""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager

from app.config import cfg
from app.sicurezza import copie
from .migrazioni import MIGRAZIONI
from .schema import SCHEMA


@contextmanager
def apri():
    """Apre una connessione: conferma alla fine, annulla tutto in caso di errore."""
    con = sqlite3.connect(cfg.percorso_db, timeout=15)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    try:
        yield con
        con.commit()
    except BaseException:
        con.rollback()
        raise
    finally:
        con.close()


def inizializza() -> None:
    """Crea il database se manca; se è di una versione precedente lo copia e poi lo aggiorna."""
    cfg.percorso_db.parent.mkdir(parents=True, exist_ok=True)
    ultima = len(MIGRAZIONI)
    with apri() as con:
        versione = con.execute("PRAGMA user_version").fetchone()[0]
        nuovo = con.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()[0] == 0
    if versione > ultima:
        raise RuntimeError(
            f"Il file dei dati {cfg.percorso_db.name} è stato aggiornato da una versione più recente dell'app "
            f"(schema {versione}, questa arriva a {ultima}): per non rovinarlo l'app non parte.")
    if not nuovo and versione < ultima:
        copie.prima_della_versione(ultima)
    with apri() as con:
        con.executescript(SCHEMA)
        if nuovo:
            versione = ultima                   # SCHEMA è già l'ultima versione
            con.execute(f"PRAGMA user_version = {ultima}")
        for numero in range(versione + 1, ultima + 1):
            con.execute("BEGIN")                # ogni aggiornamento riesce per intero o non lascia tracce
            MIGRAZIONI[numero - 1](con)
            con.execute(f"PRAGMA user_version = {numero}")
            con.commit()


def tutte(con: sqlite3.Connection, sql: str, *parametri) -> list[dict]:
    return [dict(r) for r in con.execute(sql, parametri).fetchall()]


def una(con: sqlite3.Connection, sql: str, *parametri) -> dict | None:
    r = con.execute(sql, parametri).fetchone()
    return dict(r) if r else None
