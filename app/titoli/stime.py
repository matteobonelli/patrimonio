"""Stime degli analisti (da Yahoo) per i titoli: salvataggio, grado di fiducia e confronto con la forchetta di valore equo.

L'app non decide niente da sola: scarica utile e ricavi attesi dell'anno di riferimento, dice quanto fidarsi (dal numero di
analisti) e segnala «da rivedere» quando la stima si è spostata di oltre il 10% rispetto a quella su cui poggia la
forchetta salvata (regola A8: si ricalcola dopo un cambio del consenso oltre il 10%). Informazione, non consiglio.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

from app.db import tutte
from app.fornitori import ErroreFornitore
from app.fornitori.yahoo import Stime, Yahoo
from app.util import D, virgola

ANALISTI_ALTA = 10                  # da 10 analisti in su la stima è «alta»
ANALISTI_MEDIA = 3                  # da 3 a 9 «media», meno di 3 «bassa»
SOGLIA_CAMBIO_PCT = Decimal(10)     # oltre questo scarto dalla stima salvata il titolo è «da rivedere»
GIORNI_STIMA_VECCHIA = 7            # una stima scaricata da più di una settimana è «vecchia»


def fiducia(analisti: int, utile: Decimal | None, analisti_ricavi: int = 0) -> str:
    """Quanto fidarsi di una stima: dipende da quanti analisti l'hanno fatta. Per un titolo senza utile (o in perdita) si
    contano gli analisti dei ricavi, su cui poggia la forchetta, ma la fiducia non supera «media»: il multiplo sui ricavi
    (P/S) è più instabile del P/E."""
    if utile is None or utile <= 0:
        return "media" if analisti_ricavi >= ANALISTI_MEDIA else "bassa"
    if analisti >= ANALISTI_ALTA:
        return "alta"
    return "media" if analisti >= ANALISTI_MEDIA else "bassa"


def variazione_pct(utile: Decimal | None, base_salvata: Decimal | None) -> Decimal | None:
    """Di quanto la stima di oggi si discosta da quella su cui poggia la forchetta salvata (None se non confrontabili)."""
    if utile is None or utile <= 0 or base_salvata is None or base_salvata <= 0:
        return None
    return (utile / base_salvata - 1) * 100


def ricavi_per_azione(riga: dict) -> Decimal | None:
    """Ricavi attesi ÷ azioni in circolazione, per i titoli in perdita (la loro forchetta si fa sui ricavi). None se manca un dato."""
    if riga["ricavi"] == "" or riga["azioni"] == "" or D(riga["azioni"]) <= 0:
        return None
    return D(riga["ricavi"]) / D(riga["azioni"])


def valuta(riga: dict | None, base_salvata: str | None, oggi: date) -> dict | None:
    """La stima salvata di un titolo, con fiducia, età e confronto con la base della forchetta (se c'è)."""
    if not riga:
        return None
    utile = D(riga["utile"]) if riga["utile"] != "" else None
    ricavi = D(riga["ricavi"]) if riga["ricavi"] != "" else None
    eta = (oggi - date.fromisoformat(riga["giorno"])).days
    base = D(base_salvata) if base_salvata not in (None, "") else None
    in_perdita = utile is None or utile <= 0
    per_azione = utile
    if in_perdita:
        per_azione = ricavi_per_azione(riga)       # titolo in perdita: la forchetta poggia sui ricavi per azione
    variazione = variazione_pct(per_azione, base)
    analisti_ricavi = riga["analisti_ricavi"]
    livello = fiducia(riga["analisti"], utile, analisti_ricavi)
    note = []
    if utile is None or utile <= 0:
        note.append("Utile non positivo o assente: per questo titolo il valore equo si fa sui ricavi.")
    if eta > GIORNI_STIMA_VECCHIA:
        note.append(f"Stima scaricata {eta} giorni fa: da riscaricare.")
    return {"periodo": riga["periodo"], "fine": riga["fine"], "giorno": riga["giorno"], "eta_giorni": eta,
            "vecchia": eta > GIORNI_STIMA_VECCHIA,
            "utile": float(utile) if utile is not None else None,
            "ricavi": float(ricavi) if ricavi is not None else None,
            "analisti": analisti_ricavi if in_perdita and analisti_ricavi else riga["analisti"],
            "analisti_su": "ricavi" if in_perdita and analisti_ricavi else "utile", "fiducia": livello,
            "variazione_pct": virgola(variazione, 1) if variazione is not None else None,
            "da_rivedere": variazione is not None and abs(variazione) > SOGLIA_CAMBIO_PCT,
            "note": note}


def per_strumento(con: sqlite3.Connection, oggi: date) -> dict[int, dict]:
    """Stime valutate di tutti gli strumenti che ne hanno una salvata, confrontate con la base della forchetta."""
    # Si confronta con il consenso su cui poggia la forchetta; se la base è già il consenso (nessuno sconto, nessuna
    # guidance al suo posto) il campo è vuoto e vale la base.
    basi = {r["strumento_id"]: r["consenso_rif"] or r["base"]
            for r in tutte(con, "SELECT strumento_id, base, consenso_rif FROM valore_equo")}
    esito = {}
    for r in tutte(con, "SELECT * FROM stime_analisti"):
        v = valuta(r, basi.get(r["strumento_id"]), oggi)
        if v:
            esito[r["strumento_id"]] = v
    return esito


def salva(con: sqlite3.Connection, strumento_id: int, stime: Stime, oggi: date) -> bool:
    """Salva l'anno di riferimento delle stime. False se Yahoo non ha un anno utile (niente da salvare)."""
    p = stime.anno_di_riferimento(oggi)
    if p is None or (p.utile is None and p.ricavi is None):
        return False
    con.execute("""INSERT INTO stime_analisti (strumento_id, giorno, periodo, fine, utile, ricavi, analisti, trimestre,
                                               analisti_ricavi, azioni)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(strumento_id) DO UPDATE SET giorno = excluded.giorno, periodo = excluded.periodo,
                       fine = excluded.fine, utile = excluded.utile, ricavi = excluded.ricavi, analisti = excluded.analisti,
                       trimestre = excluded.trimestre, analisti_ricavi = excluded.analisti_ricavi, azioni = excluded.azioni""",
                (strumento_id, oggi.isoformat(), p.periodo, p.fine.isoformat() if p.fine else "",
                 str(p.utile) if p.utile is not None else "", str(p.ricavi) if p.ricavi is not None else "", p.analisti,
                 stime.trimestre.isoformat() if stime.trimestre else "", p.analisti_ricavi,
                 str(stime.azioni) if stime.azioni is not None else ""))
    return True


def titoli_da_aggiornare(con: sqlite3.Connection) -> list[dict]:
    """Le azioni che hanno un simbolo per Yahoo."""
    return tutte(con, "SELECT id, nome, simbolo FROM strumenti WHERE classe = 'azione' AND candidato = 0 AND simbolo != '' ORDER BY nome")


async def aggiorna(con: sqlite3.Connection, yahoo: Yahoo, oggi: date) -> dict:
    """Scarica e salva le stime di tutti i titoli. Un errore su un titolo non ferma gli altri: finisce in `errori`."""
    fatti, errori = [], []
    for s in titoli_da_aggiornare(con):
        try:
            if salva(con, s["id"], await yahoo.stime(s["simbolo"]), oggi):
                con.commit()
                fatti.append(s["nome"])
            else:
                errori.append({"nome": s["nome"], "motivo": "Yahoo non ha ancora una stima per l'anno di riferimento"})
        except ErroreFornitore as e:
            errori.append({"nome": s["nome"], "motivo": str(e)})
            if e.limite:
                break                   # accesso sospeso da Yahoo: inutile insistere con gli altri
    return {"aggiornati": fatti, "errori": errori}
