"""Stima fiscale indicativa: imposta se vendessi oggi (serve al «netto se vendessi oggi» della scheda di una posizione).

Bollo, plusvalenze e minusvalenze per anno e minusvalenze utilizzabili sono stati tolti il 30/11/2026 (nessuna schermata li mostrava).

Sono stime semplici fatte con le aliquote delle impostazioni (si possono cambiare), non una consulenza
fiscale: non distinguono i «redditi di capitale» dai «redditi diversi» (per esempio le minusvalenze di un
ETF non compensano le plusvalenze di un altro ETF), non conoscono franchigie o regimi particolari e non
sostituiscono ciò che calcola il broker. Con il regime amministrato l'imposta vera la trattiene il broker.
"""
from __future__ import annotations

from decimal import Decimal

from app.util import D, ZERO, virgola

CENTO = Decimal(100)
CHIAVE_ALIQUOTA = {"azione": "aliquota_azioni_etf", "etf": "aliquota_azioni_etf",
                   "obbligazione": "aliquota_obbligazioni", "cripto": "aliquota_cripto"}


def aliquota(classe: str, impostazioni: dict[str, Decimal]) -> Decimal:
    return impostazioni[CHIAVE_ALIQUOTA.get(classe, "aliquota_azioni_etf")]


def stima_vendita(posizioni: list[dict], impostazioni: dict[str, Decimal]) -> dict:
    """Per ogni posizione con un prezzo: guadagno non ancora realizzato, imposta che comporterebbe venderla
    tutta oggi (zero in caso di perdita) e quanto resterebbe."""
    righe = []
    for p in posizioni:
        if p["chiusa"] or p["valore_eur"] is None or p["costo_eur"] is None:
            continue
        valore, costo = D(p["valore_eur"]), D(p["costo_eur"])
        latente = valore - costo
        aliquota_p = aliquota(p["classe"], impostazioni)
        imposta = latente * aliquota_p / CENTO if latente > 0 else ZERO
        righe.append({"id": p["id"], "nome": p["nome"], "classe": p["classe"], "valore": virgola(valore),
                      "latente": virgola(latente), "aliquota": virgola(aliquota_p, 2), "imposta": virgola(imposta),
                      "netto": virgola(valore - imposta)})
    righe.sort(key=lambda r: r["imposta"], reverse=True)
    return {"righe": righe,
            "latente_totale": virgola(sum((D(r["latente"]) for r in righe), ZERO)),
            "imposta_totale": virgola(sum((D(r["imposta"]) for r in righe), ZERO)),
            "valore_totale": virgola(sum((D(r["valore"]) for r in righe), ZERO))}

