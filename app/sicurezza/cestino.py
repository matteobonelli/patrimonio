"""Cestino in memoria: tiene per qualche minuto le righe eliminate, per poterle rimettere.

Non scrive nulla nel database: se l'app si chiude, le eliminazioni restano definitive.
Ogni riga viene rimessa con lo stesso id (le tabelle usano AUTOINCREMENT, quindi un id
eliminato non viene mai riassegnato a un'altra riga).
"""
from __future__ import annotations

import secrets
import sqlite3
import time

DURATA = 10 * 60          # secondi entro cui si può annullare
MASSIMO = 30              # eliminazioni tenute al massimo

# Tabelle per cui l'eliminazione si può annullare, con la tabella «madre» da controllare.
ANNULLABILI = {
    "movimenti": ("conti", "conto_id", "Il conto del movimento"),
    "operazioni": ("strumenti", "strumento_id", "La posizione dell'operazione"),
    "prezzi_manuali": ("strumenti", "strumento_id", "La posizione del prezzo"),
    "promemoria": None,
}

_voci: dict[str, dict] = {}


def _pulisci(adesso: float) -> None:
    for chiave in [k for k, v in _voci.items() if adesso - v["quando"] > DURATA]:
        del _voci[chiave]
    while len(_voci) > MASSIMO:
        del _voci[min(_voci, key=lambda k: _voci[k]["quando"])]


def metti(tabella: str, righe: dict | list[dict], movimenti: list[dict] | None = None) -> str:
    """Conserva le righe appena eliminate insieme (per esempio i due lati di un trasferimento)
    e restituisce il codice per rimetterle. `movimenti` sono i movimenti di conto che sparivano
    insieme a un'operazione: tornano dopo di essa."""
    if tabella not in ANNULLABILI:
        raise ValueError(tabella)
    elenco = [dict(r) for r in (righe if isinstance(righe, list) else [righe])]
    adesso = time.monotonic()
    chiave = secrets.token_urlsafe(9)
    _voci[chiave] = {"tabella": tabella, "righe": elenco, "quando": adesso,
                     "movimenti": [dict(r) for r in (movimenti or [])]}
    _pulisci(adesso)
    return chiave


class NonRipristinabile(Exception):
    pass


def rimetti(con: sqlite3.Connection, chiave: str) -> tuple[str, list[dict], list[dict]]:
    """Reinserisce tutte le righe di un'eliminazione (e i movimenti collegati), o nessuna
    (ci pensa la transazione di chi chiama). Solleva NonRipristinabile con un messaggio da mostrare."""
    _pulisci(time.monotonic())
    voce = _voci.get(chiave)
    if not voce:
        raise NonRipristinabile("Non si può più annullare: è passato troppo tempo o l'app è stata riavviata")
    tabella, righe = voce["tabella"], voce["righe"]
    madre = ANNULLABILI[tabella]
    for riga in righe:
        if madre:
            tab_madre, colonna, cosa = madre
            if not con.execute(f"SELECT 1 FROM {tab_madre} WHERE id = ?", (riga[colonna],)).fetchone():
                del _voci[chiave]
                raise NonRipristinabile(f"{cosa} è stato eliminato: non si può rimettere")
        if riga.get("operazione_id") and not con.execute(
                "SELECT 1 FROM operazioni WHERE id = ?", (riga["operazione_id"],)).fetchone():
            del _voci[chiave]
            raise NonRipristinabile("L'operazione collegata è stata eliminata: non si può rimettere")
        colonne = list(riga)
        try:
            con.execute(f"INSERT INTO {tabella} ({', '.join(colonne)}) VALUES ({', '.join('?' * len(colonne))})",
                        [riga[c] for c in colonne])
        except sqlite3.IntegrityError:
            del _voci[chiave]
            raise NonRipristinabile("Non si può rimettere: nel frattempo è stato inserito un dato uguale") from None
    for riga in voce["movimenti"]:
        if not con.execute("SELECT 1 FROM conti WHERE id = ?", (riga["conto_id"],)).fetchone():
            del _voci[chiave]
            raise NonRipristinabile("Il conto addebitato è stato eliminato: non si può rimettere")
        colonne = list(riga)
        con.execute(f"INSERT INTO movimenti ({', '.join(colonne)}) VALUES ({', '.join('?' * len(colonne))})",
                    [riga[c] for c in colonne])
    return tabella, righe, voce["movimenti"]


def togli(chiave: str) -> None:
    """Da chiamare quando il ripristino è andato a buon fine (dopo gli ultimi controlli)."""
    _voci.pop(chiave, None)


def svuota() -> None:
    _voci.clear()
