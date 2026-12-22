"""Promemoria per la dichiarazione dei redditi: una lista di tre cose da fare per
l'anno appena chiuso, da segnare a mano. Non calcola imposte: con un broker con IBAN italiano il broker
fa da sostituto d'imposta (regime amministrato) anche sulle cripto, quindi non si rifanno i conti del quadro RT.

Regole (verificate il 2/12/2026 sul sito del broker e su stampa fiscale, non sui testi di legge): il broker dice di
trattenere le imposte e di segnalare i redditi all'Agenzia delle Entrate per i conti con IBAN italiano; sul quadro RW
le fonti non concordano; i conti aperti prima della succursale italiana (30/1/2025) potrebbero aver avuto bisogno
della dichiarazione per gli anni precedenti.

- Anno: quello appena chiuso (da gennaio a ottobre); a novembre e dicembre si prepara quello in corso.
- La riga in «Da fare» compare dal 1° aprile al 31 ottobre, finché le voci non sono tutte segnate.
Le voci segnate stanno in `impostazioni`, chiave `dichiarazione_<anno>` (lista in JSON). Nessuna migrazione.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from app.util import ErroreDati

from .chiusura import _leggi, _scrivi

MESE_INIZIO = 4      # da aprile la riga in «Da fare»
MESE_FINE = 10       # fino a ottobre; da novembre si prepara l'anno in corso


def anno_di(oggi: date) -> int:
    return oggi.year if oggi.month > MESE_FINE else oggi.year - 1


def _voci(anno: int) -> list[dict]:
    return [
        {"id": "resoconto", "titolo": f"Scarica il resoconto fiscale {anno} di Broker Demo",
         "testo": "con imposte trattenute, minusvalenze e bollo dell'anno: confrontalo con la scheda Tasse"},
        {"id": "rw", "titolo": "Chiedi a Broker Demo o a un commercialista se serve il quadro RW",
         "testo": "il broker dice di segnalare lui i redditi, ma le fonti non concordano sul quadro RW (anche per le cripto)"},
        {"id": "conto_vecchio", "titolo": "Controlla gli anni prima del 30/1/2025",
         "testo": "solo se il conto è nato prima della sede italiana di il broker: per quegli anni poteva servire la dichiarazione"},
    ]


def _segnate(con: sqlite3.Connection, anno: int) -> list[str]:
    try:
        valore = json.loads(_leggi(con, f"dichiarazione_{anno}") or "[]")
    except ValueError:
        return []
    return [str(x) for x in valore] if isinstance(valore, list) else []


def calcola(con: sqlite3.Connection, oggi: date) -> dict:
    anno = anno_di(oggi)
    segnate = set(_segnate(con, anno))
    voci = [{**v, "fatto": v["id"] in segnate} for v in _voci(anno)]
    fatte = sum(1 for v in voci if v["fatto"])
    stagione = anno == oggi.year - 1 and MESE_INIZIO <= oggi.month <= MESE_FINE
    return {"anno": anno, "voci": voci, "fatte": fatte, "totale": len(voci),
            "da_fare": stagione and fatte < len(voci)}


def segna(con: sqlite3.Connection, oggi: date, ident: str, fatto: bool = True) -> None:
    ident = str(ident or "")
    anno = anno_di(oggi)
    if ident not in {v["id"] for v in _voci(anno)}:
        raise ErroreDati("Voce della dichiarazione sconosciuta")
    segnate = [x for x in _segnate(con, anno) if x != ident] + ([ident] if fatto else [])
    _scrivi(con, f"dichiarazione_{anno}", json.dumps(segnate))
