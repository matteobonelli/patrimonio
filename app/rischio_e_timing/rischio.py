"""Trailing stop e storico dopo l'acquisto: lettura del trailing scritto dall'utente, inizio del possesso attuale,
prezzo massimo dopo l'acquisto e avviso se lo storico delle chiusure è vecchio."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.db import tutte
from app.util import D, ErroreDati, ZERO, dec, testo_dec

TRAILING_MASSIMO = Decimal(50)        # un trailing oltre il 50% non protegge più nulla: probabile errore di scrittura


def leggi_trailing(dati: dict) -> str:
    """Il trailing in % scritto dall'utente (per esempio «15»); stringa vuota se non indicato."""
    valore = dec(dati.get("trailing_pct"), "Trailing stop", obbligatorio=False, positivo=True)
    if valore is None:
        return ""
    if valore >= TRAILING_MASSIMO:
        raise ErroreDati("Trailing stop: è il calo in % dal massimo, per esempio 15; deve essere minore di 50")
    return testo_dec(valore)


GIORNI_STORICO_VECCHIO = 8             # oltre questi giorni senza chiusure nuove lo storico non è più affidabile


def inizio_ciclo(con, strumento_id: int) -> str | None:
    """La data dell'acquisto con cui è iniziato il possesso attuale: se la posizione è stata venduta del tutto
    e riaperta, conta il nuovo acquisto (il massimo di prima non c'entra con questo possesso)."""
    quantita, inizio = ZERO, None
    for o in tutte(con, """SELECT data, tipo, quantita FROM operazioni WHERE strumento_id = ? AND tipo <> 'trasferimento'
                           ORDER BY data, CASE tipo WHEN 'acquisto' THEN 0 ELSE 1 END, id""", strumento_id):
        if o["tipo"] == "acquisto":
            if quantita <= Decimal("0.000000001"):
                inizio = o["data"]
            quantita += D(o["quantita"])
        else:
            quantita -= D(o["quantita"])
    return inizio


def avviso_storico(con, strumento_id: int, oggi_: date | None = None) -> str:
    """Testo di avvertimento se le chiusure mancano o sono vecchie (il massimo del trailing sarebbe sbagliato), altrimenti ''."""
    oggi_ = oggi_ or date.today()
    inizio = inizio_ciclo(con, strumento_id)
    if not inizio or date.fromisoformat(inizio) >= oggi_ - timedelta(days=3):
        return ""                                       # posizione appena aperta: il massimo è il prezzo di adesso
    ultima = con.execute("SELECT MAX(data) FROM chiusure WHERE strumento_id = ?", (strumento_id,)).fetchone()[0]
    if not ultima:
        return "storico dei prezzi non ancora scaricato: il trailing stop potrebbe essere sbagliato"
    if date.fromisoformat(ultima) < oggi_ - timedelta(days=GIORNI_STORICO_VECCHIO):
        a, m, g = ultima.split("-")
        return f"storico dei prezzi fermo al {g}/{m}/{a}: il trailing stop potrebbe essere sbagliato"
    return ""


def massimo_dopo_acquisto(con, strumento_id: int, prezzo: Decimal) -> tuple[Decimal, str | None]:
    """Il prezzo più alto dall'inizio del possesso attuale (chiusure + prezzo di adesso) e il giorno in cui è stato toccato."""
    primo = inizio_ciclo(con, strumento_id)
    migliore, giorno = prezzo, None
    if primo:
        for r in tutte(con, "SELECT data, prezzo FROM chiusure WHERE strumento_id = ? AND data >= ?", strumento_id, primo):
            if D(r["prezzo"]) > migliore:
                migliore, giorno = D(r["prezzo"]), r["data"]
    return migliore, giorno
