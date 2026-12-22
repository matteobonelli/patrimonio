"""Password per l'accesso dalla rete locale (telefono). Dal computer su cui gira l'app non serve mai.

La password non è salvata in chiaro: nel database stanno solo la sua impronta (PBKDF2 con sale) e un
segreto casuale con cui si firmano i cookie di accesso. Cambiare o togliere la password cambia il
segreto, quindi tutti i telefoni già collegati devono rientrare.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import time

from app.util import ErroreDati

ITERAZIONI = 200_000
DURATA_COOKIE = 30 * 24 * 3600          # secondi: il telefono resta collegato 30 giorni
LUNGHEZZA_MINIMA = 8
NOME_COOKIE = "patrimonio_accesso"
MAX_ERRORI = 5                          # tentativi sbagliati da uno stesso indirizzo...
BLOCCO = 60                             # ...poi si aspetta tanti secondi

CHIAVE_IMPRONTA = "password_impronta"
CHIAVE_SEGRETO = "password_segreto"

_errori: dict[str, list[float]] = {}


def _impronta(password: str, sale: bytes, iterazioni: int = ITERAZIONI) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), sale, iterazioni).hex()


def _leggi(con: sqlite3.Connection) -> tuple[str, str] | None:
    righe = {r["chiave"]: r["valore"] for r in con.execute(
        "SELECT chiave, valore FROM impostazioni WHERE chiave IN (?, ?)", (CHIAVE_IMPRONTA, CHIAVE_SEGRETO))}
    if CHIAVE_IMPRONTA not in righe or CHIAVE_SEGRETO not in righe:
        return None
    return righe[CHIAVE_IMPRONTA], righe[CHIAVE_SEGRETO]


def impostata(con: sqlite3.Connection) -> bool:
    return _leggi(con) is not None


def _scrivi(con: sqlite3.Connection, chiave: str, valore: str) -> None:
    con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, valore))


def imposta(con: sqlite3.Connection, password: str, conferma: str) -> None:
    if len(password) < LUNGHEZZA_MINIMA:
        raise ErroreDati(f"La password deve avere almeno {LUNGHEZZA_MINIMA} caratteri")
    if password != conferma:
        raise ErroreDati("Le due password non coincidono")
    sale = secrets.token_bytes(16)
    _scrivi(con, CHIAVE_IMPRONTA, f"pbkdf2${ITERAZIONI}${sale.hex()}${_impronta(password, sale)}")
    _scrivi(con, CHIAVE_SEGRETO, secrets.token_hex(32))       # i telefoni già collegati devono rientrare


def rimuovi(con: sqlite3.Connection) -> None:
    con.execute("DELETE FROM impostazioni WHERE chiave IN (?, ?)", (CHIAVE_IMPRONTA, CHIAVE_SEGRETO))


def _controlla_tentativi(indirizzo: str) -> None:
    adesso = time.monotonic()
    recenti = [t for t in _errori.get(indirizzo, []) if adesso - t < BLOCCO]
    _errori[indirizzo] = recenti
    if len(recenti) >= MAX_ERRORI:
        raise ErroreDati(f"Troppi tentativi: riprova tra {int(BLOCCO - (adesso - recenti[0])) + 1} secondi", "troppi_tentativi")


def verifica(con: sqlite3.Connection, password: str, indirizzo: str) -> str:
    """Se la password è giusta restituisce il valore del cookie di accesso, altrimenti solleva ErroreDati."""
    _controlla_tentativi(indirizzo)
    salvata = _leggi(con)
    if salvata is None:
        raise ErroreDati("Nessuna password impostata")
    impronta, segreto = salvata
    try:
        _, iterazioni, sale, atteso = impronta.split("$")
        giusta = hmac.compare_digest(_impronta(password, bytes.fromhex(sale), int(iterazioni)), atteso)
    except ValueError:
        giusta = False
    if not giusta:
        _errori.setdefault(indirizzo, []).append(time.monotonic())
        raise ErroreDati("Password errata")
    _errori.pop(indirizzo, None)
    return nuovo_cookie(segreto)


def _firma(segreto: str, scadenza: int) -> str:
    return hmac.new(segreto.encode(), f"accesso|{scadenza}".encode(), hashlib.sha256).hexdigest()


def nuovo_cookie(segreto: str) -> str:
    scadenza = int(time.time()) + DURATA_COOKIE
    return f"{scadenza}.{_firma(segreto, scadenza)}"


def cookie_valido(con: sqlite3.Connection, valore: str) -> bool:
    salvata = _leggi(con)
    if salvata is None:
        return True                      # nessuna password: nulla da controllare
    try:
        scadenza_testo, firma = valore.split(".")
        scadenza = int(scadenza_testo)
    except ValueError:
        return False
    return scadenza > time.time() and hmac.compare_digest(firma, _firma(salvata[1], scadenza))


def azzera_tentativi() -> None:
    _errori.clear()
