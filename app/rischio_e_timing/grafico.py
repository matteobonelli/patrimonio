"""Grafico del prezzo di una posizione: chiusure giornaliere, medie a 50 e 200 giorni e i livelli scelti dall'utente
(prezzo medio di carico, stop, trailing stop, target). Solo informazione sul passato: nessun consiglio.

Le medie si calcolano su TUTTA la cronologia disponibile e poi si mostra solo la parte richiesta, così all'inizio
del grafico la media a 200 giorni c'è già. Le chiusure sono quelle scaricate per la carta Timing (tabella `chiusure`).
"""
from __future__ import annotations

from datetime import date, timedelta

from app.db import tutte
from app.rischio_e_timing.rischio import avviso_storico, massimo_dopo_acquisto
from app.util import D

PERIODI_AMMESSI = (90, 180, 365, 730)
PERIODO_PREDEFINITO = 365
PUNTI_MINIMI = 2


def medie_mobili(valori: list[float], periodo: int) -> list[float | None]:
    """Media mobile semplice per ogni giorno (None finché non ci sono `periodo` prezzi)."""
    risultato: list[float | None] = []
    somma = 0.0
    for i, v in enumerate(valori):
        somma += v
        if i >= periodo:
            somma -= valori[i - periodo]
        risultato.append(somma / periodo if i >= periodo - 1 else None)
    return risultato


def _arrotonda(valore: float | None) -> float | None:
    return None if valore is None else round(valore, 6)


def serie_con_medie(chiusure: list[tuple[date, float]], prezzo: float | None, oggi: date, giorni: int) -> dict:
    """`chiusure` = (data, prezzo) in ordine; `prezzo` = prezzo di adesso, aggiunto come ultimo punto se più recente.
    Restituisce gli ultimi `giorni` giorni di calendario con le medie calcolate sull'intera cronologia."""
    serie = sorted(chiusure)
    if prezzo and prezzo > 0:
        if not serie or serie[-1][0] < oggi:
            if not serie or prezzo != serie[-1][1]:             # nel weekend lo stesso prezzo non è un giorno in più
                serie.append((oggi, prezzo))
        elif serie[-1][0] == oggi:                              # la «chiusura» di oggi è provvisoria: vale il prezzo di adesso
            serie[-1] = (oggi, prezzo)
    valori = [v for _, v in serie]
    m50, m200 = medie_mobili(valori, 50), medie_mobili(valori, 200)
    inizio = oggi - timedelta(days=giorni)
    da = next((i for i, (d, _) in enumerate(serie) if d >= inizio), len(serie))
    return {"giorni": [d.isoformat() for d, _ in serie[da:]], "prezzi": [_arrotonda(v) for v in valori[da:]],
            "media_50": [_arrotonda(v) for v in m50[da:]], "media_200": [_arrotonda(v) for v in m200[da:]],
            "punti_totali": len(serie)}


def livelli(con, p: dict) -> dict:
    """I livelli della posizione nella stessa unità del prezzo: carico, stop fisso, trailing (massimo e stop) e target."""
    prezzo = D(str(p["prezzo"])) if p.get("prezzo") is not None else None
    trailing = None
    if p.get("trailing_pct") and prezzo is not None:
        massimo, giorno = massimo_dopo_acquisto(con, p["id"], prezzo)
        pct = D(p["trailing_pct"])
        trailing = {"pct": float(pct), "massimo": float(massimo), "giorno_massimo": giorno,
                    "stop": float(massimo * (100 - pct) / 100), "avviso_storico": avviso_storico(con, p["id"])}
    return {"carico": float(D(str(p["prezzo_medio"]))) if p.get("prezzo_medio") is not None else None,
            "stop": float(D(p["soglia_sotto"])) if p.get("soglia_sotto") else None,
            "trailing": trailing,
            "target": float(D(p["soglia_sopra"])) if p.get("soglia_sopra") else None}


def riepilogo(con, p: dict, oggi: date, giorni: int, errore: str = "") -> dict:
    """Tutto ciò che serve al grafico di una posizione; `disponibile` è falso se non ci sono chiusure sufficienti."""
    base = {"id": p["id"], "nome": p["nome"], "valuta": p["valuta"], "quotazione": p["quotazione"], "giorni_richiesti": giorni}
    if p["fonte"] == "manuale":
        return {**base, "disponibile": False, "motivo": "Prezzo inserito a mano: non c'è uno storico da disegnare."}
    chiusure = [(date.fromisoformat(r["data"]), float(D(r["prezzo"]))) for r in tutte(
        con, "SELECT data, prezzo FROM chiusure WHERE strumento_id = ? ORDER BY data", p["id"])]
    prezzo = float(D(str(p["prezzo"]))) if p.get("prezzo") is not None else None
    dati = serie_con_medie(chiusure, prezzo, oggi, giorni)
    if len(dati["giorni"]) < PUNTI_MINIMI:
        motivo = "Storico dei prezzi non ancora disponibile" + (f": {errore}" if errore else " (si scarica una volta al giorno).")
        return {**base, "disponibile": False, "motivo": motivo}
    return {**base, "disponibile": True, **dati, "livelli": livelli(con, p)}
