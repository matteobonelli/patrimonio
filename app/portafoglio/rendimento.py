"""Rendimento di ogni posizione (scheda → «Rendimento e confronto»): guadagno sugli importi messi, XIRR, confronto
con gli stessi importi nel benchmark e netto se vendessi oggi.

I «flussi» sono gli acquisti e le vendite registrati come operazioni, in euro; i dividendi non sono compresi.
Il rendimento complessivo (TWR, XIRR e benchmark di tutti gli investimenti, `riepilogo`) è stato tolto il 30/11/2026:
nessuna schermata lo mostrava più, e TWRR e MWRR del perimetro sono nella Dashboard (app/contabilita/indicatori.py).
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from app.portafoglio import calcoli, fisco
from app.db import tutte
from app.util import D, ZERO, virgola

BENCHMARK = {"simbolo": "MNDO.DE", "nome": "Azionario mondiale (Fondo Mondo All-World, in euro)"}
GIORNI_ANNUALIZZABILE = 365     # sotto un anno un rendimento annualizzato non dice nulla di affidabile
TOLLERANZA_PREZZI = 7


def _anni(da: date, a: date) -> float:
    return (a - da).days / 365


def xirr(flussi: list[tuple[date, float]]) -> float | None:
    """Tasso annuo che rende nullo il valore attuale dei flussi (negativi = soldi messi, positivi = soldi ricevuti).
    Restituisce None se non esiste (servono flussi di segno opposto) o non si trova."""
    if not any(v < 0 for _, v in flussi) or not any(v > 0 for _, v in flussi):
        return None
    inizio = min(d for d, _ in flussi)

    def valore(tasso: float) -> float:
        return sum(v / (1 + tasso) ** _anni(inizio, d) for d, v in flussi)

    basso, alto = -0.9999, 100.0
    f_basso, f_alto = valore(basso), valore(alto)
    if f_basso * f_alto > 0:
        return None
    for _ in range(200):
        medio = (basso + alto) / 2
        f_medio = valore(medio)
        if f_basso * f_medio <= 0:
            alto = medio
        else:
            basso, f_basso = medio, f_medio
    return (basso + alto) / 2


def _prezzo_al(prezzi: dict[str, Decimal], giorno: date) -> Decimal | None:
    for indietro in range(TOLLERANZA_PREZZI + 1):
        p = prezzi.get((giorno - timedelta(days=indietro)).isoformat())
        if p is not None:
            return p
    return None


def replica_benchmark(flussi: list[tuple[date, float]], prezzi: dict[str, Decimal], fine: date) -> dict | None:
    """Se gli stessi importi, nelle stesse date, fossero andati nel benchmark: valore finale e guadagno.
    None se mancano i prezzi per qualche data."""
    quote = ZERO
    for giorno, importo in sorted(flussi):
        p = _prezzo_al(prezzi, giorno)
        if p is None:
            return None
        quote += D(importo) / p
    finale = _prezzo_al(prezzi, fine)
    if finale is None:
        return None
    netto = sum((D(v) for _, v in flussi), ZERO)
    valore = quote * finale
    return {"valore": float(valore), "guadagno": float(valore - netto), "prezzo_fine": float(finale)}


def flussi_per_strumento(con: sqlite3.Connection) -> dict[int, list[tuple[date, float]]]:
    """Acquisti (+) e vendite (−) in euro, uno per operazione, raggruppati per strumento."""
    strumenti = {s["id"]: s for s in tutte(con, "SELECT * FROM strumenti")}
    esito: dict[int, list[tuple[date, float]]] = {}
    for o in tutte(con, "SELECT * FROM operazioni WHERE tipo <> 'trasferimento' ORDER BY data, id"):
        s = strumenti.get(o["strumento_id"])
        if not s:
            continue
        importo = float(calcoli.totale_operazione_eur(s, o))
        esito.setdefault(s["id"], []).append((date.fromisoformat(o["data"]), importo if o["tipo"] == "acquisto" else -importo))
    return esito


def per_posizione(con: sqlite3.Connection, posizioni: list[dict], prezzi_benchmark: dict[str, Decimal] | None,
                  imp: dict[str, Decimal], oggi_: date) -> list[dict]:
    """Per ogni posizione aperta con un prezzo: guadagno sugli importi messi (vendite già fatte comprese), rendimento
    annuo (XIRR, solo dopo un anno dal primo acquisto), confronto con gli stessi importi nel benchmark e netto che
    resterebbe vendendo oggi (imposta, spread e commissione). Stime: dividendi non compresi, imposta a costo medio."""
    flussi = flussi_per_strumento(con)
    vendita = {r["id"]: r for r in fisco.stima_vendita(posizioni, imp)["righe"]}
    righe = []
    for p in sorted(posizioni, key=lambda p: -(p["valore_eur"] or 0)):
        if p["chiusa"] or p["valore_eur"] is None or p["id"] not in flussi:
            continue
        f = flussi[p["id"]]
        inizio = min(d for d, _ in f)
        giorni = (oggi_ - inizio).days
        valore = D(p["valore_eur"])
        investito = D(sum(v for _, v in f))
        guadagno = valore - investito
        annualizzabile = giorni >= GIORNI_ANNUALIZZABILE
        tasso = xirr([(d, -v) for d, v in f] + [(oggi_, float(valore))]) if annualizzabile else None
        confronto = None
        e_il_benchmark = p.get("simbolo") == BENCHMARK["simbolo"]      # confrontare un ETF con se stesso non dice nulla
        if prezzi_benchmark and not e_il_benchmark:
            r = replica_benchmark(f, prezzi_benchmark, oggi_)
            if r:
                tasso_b = xirr([(d, -v) for d, v in f] + [(oggi_, r["valore"])]) if annualizzabile else None
                confronto = {"guadagno": virgola(D(r["guadagno"])), "differenza": virgola(valore - D(r["valore"])),
                             "annuo_pct": virgola(D(tasso_b * 100)) if tasso_b is not None else None}
        spread_pct = imp["spread_cripto_pct"] if p["classe"] == "cripto" else imp["spread_titoli_pct"]
        spread = valore * spread_pct / 100
        commissione = imp["ribilancia_commissione_eur"]
        imposta = D(vendita[p["id"]]["imposta"]) if p["id"] in vendita else ZERO
        righe.append({
            "id": p["id"], "nome": p["nome"], "classe": p["classe"], "dal": inizio.isoformat(), "giorni": giorni,
            "investito": virgola(investito), "valore": virgola(valore), "guadagno": virgola(guadagno),
            "guadagno_pct": virgola(guadagno / investito * 100, 1) if investito > 0 else None,
            "annuo_pct": virgola(D(tasso * 100), 1) if tasso is not None else None,
            "benchmark": confronto, "e_il_benchmark": e_il_benchmark,
            "vendita": {"imposta": virgola(imposta), "spread": virgola(spread), "spread_pct": virgola(spread_pct, 2),
                        "commissione": virgola(commissione), "netto": virgola(valore - imposta - spread - commissione)},
        })
    return righe

