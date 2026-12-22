"""Valore equo semplice per la scheda «Controllo» (metodo del video «The 10-Minute Check», Capital Growth).

Il video fa così con Microsoft: la crescita attesa dell'utile per azione (20%) diventa il P/E (20 volte, cioè PEG 1) e
moltiplicata per l'utile atteso dà il «valore equo a PEG 1» ($414). Il piccolo premio di qualità che il video aggiunge
(22 volte, $450) è un giudizio, non una formula: l'app non lo calcola e non lo fa scegliere.
Per un titolo in perdita non calcola un prezzo: divide il prezzo sui ricavi attesi per un margine netto futuro ipotizzato
(10% e 15%) e ottiene un P/E sugli utili futuri da confrontare con la crescita.

Questo file ha due parti, tutte e due piccole:
- `calcola`: solo calcolo, riceve numeri già letti e restituisce il blocco da mostrare (niente rete, niente database);
- `carica` / `leggi` / `salva`: il margine scelto dall'utente per titolo, nella tabella `controllo_scelte`. La colonna `pe`
  di quella tabella non si usa più: i vecchi P/E scelti restano lì, ma nessuno li legge e `salva` non li tocca.

Sono numeri di lettura, non verdetti e non consigli: nessun colore dice «compra» o «vendi».
"""
from __future__ import annotations

import sqlite3
from decimal import Decimal

from app.util import dec, ErroreDati, adesso, iso, testo_dec

MARGINI_VIDEO = (10, 15)     # dal video: margine netto futuro del 10% e del 15% per un titolo in perdita


# --------------------------------------------------------------------------- la scelta dell'utente
def carica(con: sqlite3.Connection, strumento_id: int) -> dict:
    """La scelta salvata per un titolo: {"margine": float | None}."""
    r = con.execute("SELECT margine FROM controllo_scelte WHERE strumento_id = ?", (strumento_id,)).fetchone()
    return {"margine": float(r["margine"]) if r and r["margine"] != "" else None}


def leggi(dati: dict) -> dict:
    """Controlla ciò che l'utente ha scritto. Restituisce solo il margine, se presente; un campo vuoto vuol dire «nessuna scelta»."""
    nuove = {}
    if "margine" in dati:
        margine = dec(dati["margine"], "Margine netto futuro", obbligatorio=False, positivo=True)
        if margine is not None and margine > 100:
            raise ErroreDati("Margine netto futuro: al massimo 100%")
        nuove["margine"] = margine
    return nuove


def salva(con: sqlite3.Connection, strumento_id: int, margine: Decimal | None) -> None:
    """Sostituisce il margine del titolo. Non tocca la colonna `pe` (vecchi dati): la riga sparisce solo se anche quella è vuota."""
    testo = testo_dec(margine) if isinstance(margine, Decimal) else ""
    con.execute("INSERT INTO controllo_scelte (strumento_id, margine, aggiornato) VALUES (?, ?, ?) "
                "ON CONFLICT(strumento_id) DO UPDATE SET margine = excluded.margine, aggiornato = excluded.aggiornato",
                (strumento_id, testo, iso(adesso())))
    con.execute("DELETE FROM controllo_scelte WHERE strumento_id = ? AND pe = '' AND margine = ''", (strumento_id,))
    con.commit()


# --------------------------------------------------------------------------- il calcolo
def _distanza_pct(prezzo: float | None, riferimento: float | None) -> float | None:
    """Di quanto il prezzo sta sopra (+) o sotto (−) un riferimento, in %."""
    if not prezzo or not riferimento or riferimento <= 0:
        return None
    return (prezzo / riferimento - 1) * 100


def calcola(prezzo: float | None, stima: dict | None, capitalizzazione: float | None, crescita: float | None,
            crescita_ricavi: float | None, scelte: dict | None, limite_crescita: float) -> dict:
    """Il blocco «Valore equo» della scheda.

    prezzo           ultimo prezzo salvato
    stima            la stima degli analisti (serve `utile` e `ricavi`), o None
    capitalizzazione prezzo × azioni
    crescita         crescita attesa dell'utile per azione in % (solo analisti), o None
    crescita_ricavi  crescita dei ricavi degli ultimi 12 mesi in %, o None
    scelte           il margine scelto dall'utente (`carica`), o None
    limite_crescita  oltre questa crescita il PEG 1 dà un P/E poco credibile: si avvisa, non si esclude
    """
    scelte = scelte or {"margine": None}
    if not stima:
        return {"tipo": "manca", "motivo": "Mancano le stime degli analisti: senza l'utile atteso non c'è un valore equo da calcolare."}
    atteso = stima.get("utile")
    if atteso is None or atteso <= 0:
        return _in_perdita(stima, capitalizzazione, crescita_ricavi, scelte)

    pe_peg1 = crescita if crescita is not None and crescita > 0 else None
    valore_equo = atteso * pe_peg1 if pe_peg1 else None
    return {
        "tipo": "utile",
        "prezzo": prezzo,
        "utile_atteso": atteso,
        "crescita_attesa": crescita,
        "crescita_alta": crescita is not None and crescita > limite_crescita,
        "pe_peg1": pe_peg1,
        "valore_equo": valore_equo,                     # utile atteso × P/E del PEG 1
        "distanza_pct": _distanza_pct(prezzo, valore_equo),
    }


def _in_perdita(stima: dict, capitalizzazione: float | None, crescita_ricavi: float | None, scelte: dict) -> dict:
    """Titolo senza utile atteso positivo: nessun prezzo, ma il P/E che si pagherebbe a un certo margine futuro."""
    ricavi = stima.get("ricavi")
    ps = capitalizzazione / ricavi if capitalizzazione and ricavi and ricavi > 0 else None
    margini = [float(m) for m in MARGINI_VIDEO]
    scelto = scelte["margine"]
    if scelto is not None and scelto not in margini:
        margini.append(scelto)
    return {
        "tipo": "perdita",
        "ps_atteso": ps,
        "crescita_ricavi": crescita_ricavi,
        "margine_salvato": scelto,
        "scenari": [{"margine": m, "pe_futuro": ps / (m / 100) if ps else None, "scelto": m == scelto} for m in sorted(margini)],
    }
