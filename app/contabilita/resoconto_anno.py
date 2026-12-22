"""Resoconto dell'anno (idea 4 del quarto giro, 2/12/2026): com'è andato un anno, con le parti del resoconto mensile.

Non salva nulla. Contiene la variazione del patrimonio scomposta e il rendimento (TWRR) del periodo, una riga per ogni
mese (patrimonio a fine mese, versati, mercato, rendimento, entrate, spese e risparmio), le spese per categoria
dell'anno, redditi e costi (imposte e commissioni) e il peso delle asset class a fine anno rispetto alle fasce.
Se l'app ha i dati solo da metà anno, o l'anno è in corso, il periodo è più corto e il resoconto lo dice (`parziale`).
"""
from __future__ import annotations

import sqlite3
from datetime import date

from app.util import ZERO, ErroreDati

from . import resoconto as r
from .motore import Archivio
from .struttura import Perimetro


def leggi_anno(testo: str | None, oggi: date) -> int:
    """«2026» → 2026; vuoto = l'anno in corso."""
    if not testo:
        return oggi.year
    try:
        anno = int(testo)
        date(anno, 1, 1)
    except (TypeError, ValueError):
        raise ErroreDati("L'anno va scritto con quattro cifre, per esempio 2026")
    return anno


def anni_disponibili(primo: date | None, oggi: date) -> list[int]:
    """Dall'anno del primo movimento a quello in corso, il più recente per primo."""
    return [] if primo is None else list(range(oggi.year, primo.year - 1, -1))


def _commissioni(a: Archivio, p: Perimetro, dal: date, al: date) -> float:
    """Commissioni pagate su acquisti e vendite del periodo, in euro."""
    totale = ZERO
    for o in a.operazioni:
        if o["tipo"] in ("acquisto", "vendita") and o["comparto_id"] in p.comparti \
                and dal.isoformat() <= o["data"][:10] <= al.isoformat():
            totale += a.parti_eur(o)["commissioni"]
    return r._num(totale)


def _mesi(a: Archivio, p: Perimetro, anno: int, dal: date, fine: date) -> list[dict]:
    """Una riga per ogni mese del periodo, dal primo con dati all'ultimo (anche in corso)."""
    righe = []
    for m in range(dal.month, fine.month + 1):
        inizio = max(date(anno, m, 1), dal)
        ultimo = min(r._ultimo_giorno(anno, m), fine)
        variazione, i = r._variazione(a, p, inizio, ultimo)
        acquisti, vendite = r._acquisti_vendite(r._operazioni(a, p, inizio, ultimo))
        c = r._conti(a, p, inizio, ultimo)["categorie"]
        righe.append({"mese": r._chiave(anno, m), "nome": r.MESI[m - 1], "parziale": inizio.day > 1 or ultimo < r._ultimo_giorno(anno, m),
                      "finale": variazione["finale"], "versati": variazione["versati"], "mercato": variazione["mercato"],
                      "twrr": i["twrr"]["valore"], "acquisti": acquisti, "vendite": vendite,
                      "entrate": c["entrate"], "spese": c["spese"], "risparmio": c["risparmio"],
                      "risparmio_pct": c["risparmio_pct"]})
    return righe


def calcola(con: sqlite3.Connection, a: Archivio, p: Perimetro, anno_testo: str | None = None) -> dict:
    oggi = a.oggi
    anno = leggi_anno(anno_testo, oggi)
    primo = a.primo_giorno()
    inizio, fine_anno = date(anno, 1, 1), date(anno, 12, 31)
    in_corso = fine_anno >= oggi
    fine = min(fine_anno, oggi)
    base = {"anno": anno, "perimetro": p.nome, "oggi": oggi.isoformat(), "anni": anni_disponibili(primo, oggi),
            "in_corso": in_corso, "precedente": anno - 1, "successivo": anno + 1}
    if inizio > oggi:
        raise ErroreDati("Questo anno non è ancora cominciato")
    if primo is None or fine < primo:
        return {**base, "senza_dati": True}
    dal = max(inizio, primo)

    variazione, i = r._variazione(a, p, dal, fine)
    operazioni = r._operazioni(a, p, dal, fine)
    acquisti, vendite = r._acquisti_vendite(operazioni)
    conti = r._conti(a, p, dal, fine)
    strumenti = r._strumenti(a, p, dal, fine)
    serie = a.serie(p, al=fine)
    ultimo = serie[-1] if serie else None
    punti = [x for x in serie if x.data >= dal]

    return {
        **base, "senza_dati": False, "dal": dal.isoformat(), "al": fine.isoformat(),
        "dati_dal": primo.isoformat() if primo > inizio else None,
        "parziale": in_corso or primo > inizio,
        "variazione": variazione,
        "rendimento": {"twrr": i["twrr"]["valore"], "stato": i["twrr"]["stato"]},
        "mesi": _mesi(a, p, anno, dal, fine),
        "operazioni": {"acquisti": acquisti, "vendite": vendite, "quante": len(operazioni)},
        "categorie": conti["categorie"],
        "rettifiche": conti["rettifiche"],
        "costi": {"redditi": variazione["redditi"], "imposte": variazione["imposte"],
                  "commissioni": _commissioni(a, p, dal, fine)},
        "strumenti": {"migliori": [x for x in strumenti if x["euro"] > 0][:r.QUANTI_STRUMENTI],
                      "peggiori": [x for x in reversed(strumenti) if x["euro"] < 0][:r.QUANTI_STRUMENTI],
                      "quanti": len(strumenti)},
        "fasce": r._fasce(con, a, p, ultimo),
        "affidabilita": {"giorni": len(punti),
                         "stimati": sum(1 for x in punti if x.stato == "stimato"),
                         "mancanti": sum(1 for x in punti if x.stato == "mancante")},
    }
