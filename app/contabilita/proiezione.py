"""Proiezione del patrimonio di un perimetro. Sono ipotesi, non previsioni.

- Partenza: parte investita e liquidità di oggi del perimetro.
- Investimenti: tre scenari di rendimento annuo costante (prudente, medio, favorevole; netti dei costi degli ETF,
  prima delle tasse sulle plusvalenze), capitalizzazione mensile, versamento a fine mese (predefinito: il PAC salvato).
- Liquidità: cresce al tasso netto medio dei conti del perimetro, quello in vigore oggi; non riceve versamenti.
- Euro di oggi: valore diviso per (1 + inflazione) elevato agli anni.
- Tassi e inflazione si salvano nella tabella `impostazioni` (nessuna migrazione).
- Peso dei costi (2/12/2026): i tassi degli scenari si intendono già netti dei costi; per ogni orizzonte si calcola
  quanto in più avrebbero gli investimenti senza costi (stesso calcolo al tasso + costo). Costo = costi correnti di
  oggi in % del valore dei titoli: TER dei fondi e bollo titoli. Le commissioni non contano: quelle dell'anno sono
  quasi tutte del caricamento iniziale e non si ripetono. Un fondo senza TER conta zero (segnalato).
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

from app.db import tutte
from app.portafoglio.calcoli import tasso_in_vigore
from app.util import ZERO, ErroreDati, dec, testo_dec

from .fisco import ALIQUOTA_BOLLO, e_fondo
from .interessi import RITENUTA
from .motore import Archivio
from .struttura import Perimetro

ANNI = 30
ORIZZONTI = (5, 10, 20, 30)
SCENARI = (("prudente", "Prudente"), ("medio", "Medio"), ("favorevole", "Favorevole"))
# chiave in `impostazioni`: (etichetta, predefinito). Predefiniti = ipotesi, non dati di una fonte.
IMPOSTAZIONI = {
    "proiezione_prudente_pct": ("Rendimento annuo, scenario prudente (%)", "2"),
    "proiezione_medio_pct": ("Rendimento annuo, scenario medio (%)", "4.5"),
    "proiezione_favorevole_pct": ("Rendimento annuo, scenario favorevole (%)", "6.5"),
    "proiezione_inflazione_pct": ("Inflazione annua (%)", "2"),
}
LIMITE_MIN, LIMITE_MAX = Decimal(-20), Decimal(30)


def leggi_impostazioni(con: sqlite3.Connection) -> dict[str, Decimal]:
    salvate = {r["chiave"]: r["valore"] for r in tutte(con, "SELECT chiave, valore FROM impostazioni WHERE chiave LIKE 'proiezione_%'")}
    return {k: Decimal(salvate.get(k, predefinito)) for k, (_, predefinito) in IMPOSTAZIONI.items()}


def salva_impostazioni(con: sqlite3.Connection, valori: dict) -> None:
    nuove = {}
    for chiave, valore in (valori or {}).items():
        if chiave not in IMPOSTAZIONI:
            continue
        etichetta = IMPOSTAZIONI[chiave][0]
        numero = dec(valore, etichetta)
        if not LIMITE_MIN <= numero <= LIMITE_MAX:
            raise ErroreDati(f"{etichetta}: scrivi un numero tra {LIMITE_MIN} e {LIMITE_MAX}")
        nuove[chiave] = numero
    for chiave, numero in nuove.items():
        con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                       ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, testo_dec(numero)))


def _mensile(annuo_pct: float) -> float:
    return (1 + annuo_pct / 100) ** (1 / 12) - 1


def _mese_dopo(oggi: date, mesi: int) -> str:
    totale = oggi.year * 12 + oggi.month - 1 + mesi
    return f"{totale // 12:04d}-{totale % 12 + 1:02d}"


def calcola(investito: float, liquidita: float, tasso_liquidita: float, versamento: float, tassi: dict[str, float],
            inflazione: float, oggi: date, obiettivo: float | None = None, costo_pct: float = 0.0) -> dict:
    """Calcolo puro: un punto per anno (0..ANNI) per scenario e, se c'è un obiettivo, il mese in cui si raggiunge
    (in euro nominali e in euro di oggi)."""
    r_liq = _mensile(tasso_liquidita)
    scenari = []
    for chiave, nome in SCENARI:
        r = _mensile(tassi[chiave])
        r_senza = _mensile(tassi[chiave] + costo_pct)
        inv, liq, versato = investito, liquidita, investito + liquidita
        senza = investito                      # gli stessi investimenti senza costi
        punti = [{"anni": 0, "nominale": inv + liq, "reale": inv + liq, "versato": versato}]
        raggiunto = {"nominale": None, "reale": None}
        if obiettivo:
            for tipo in raggiunto:
                if inv + liq >= obiettivo:
                    raggiunto[tipo] = _mese_dopo(oggi, 0)
        for mese in range(1, ANNI * 12 + 1):
            inv = inv * (1 + r) + versamento
            senza = senza * (1 + r_senza) + versamento
            liq = liq * (1 + r_liq)
            versato += versamento
            totale = inv + liq
            reale = totale / (1 + inflazione / 100) ** (mese / 12)
            if obiettivo:
                if raggiunto["nominale"] is None and totale >= obiettivo:
                    raggiunto["nominale"] = _mese_dopo(oggi, mese)
                if raggiunto["reale"] is None and reale >= obiettivo:
                    raggiunto["reale"] = _mese_dopo(oggi, mese)
            if mese % 12 == 0:
                deflatore = (1 + inflazione / 100) ** (mese / 12)
                punti.append({"anni": mese // 12, "nominale": totale, "reale": reale, "versato": versato,
                              "investimenti": inv, "liquidita": liq,
                              "costi_nominale": senza - inv, "costi_reale": (senza - inv) / deflatore})
        tabella = [{**punti[a], "rendimento": punti[a]["nominale"] - punti[a]["versato"]} for a in ORIZZONTI]
        scenari.append({"id": chiave, "nome": nome, "tasso": tassi[chiave], "punti": punti, "orizzonti": tabella,
                        "obiettivo": raggiunto if obiettivo else None})
    return {"scenari": scenari}


def tasso_liquidita(a: Archivio, p: Perimetro) -> tuple[float, list[dict]]:
    """Tasso netto medio delle casse del perimetro (pesato sui saldi di oggi) e dettaglio per conto."""
    saldi = a.saldi_al(a.oggi)
    conti, totale, interessi = [], ZERO, ZERO
    for k in sorted(p.casse):
        conto = a.conti.get(k)
        saldo = max(ZERO, saldi.get(k, ZERO))
        if not conto or saldo <= 0:
            continue
        lordo = tasso_in_vigore(conto, a.oggi) or ZERO
        netto = lordo * (1 - RITENUTA)            # la ritenuta si paga comunque, anche se la banca accredita il lordo
        conti.append({"nome": conto["nome"], "saldo": float(round(saldo, 2)), "tasso_lordo": float(lordo), "tasso_netto": float(round(netto, 4))})
        totale += saldo
        interessi += saldo * netto
    return (float(interessi / totale) if totale else 0.0), conti


def costi_correnti(a: Archivio, p: Perimetro) -> dict:
    """Costi che si ripetono ogni anno sui titoli del perimetro, in euro e in % del loro valore di oggi."""
    base, ter_eur, mancanti = ZERO, ZERO, []
    for (sid, cid), pos in a.libro().items():
        if cid not in p.comparti or pos.quantita <= 0:
            continue
        v = a.valore_posizione(pos, a.oggi, telquel=False)["valore"]
        if v is None:
            continue
        base += v
        if e_fondo(a, sid):
            ter = (a.strumenti[sid].get("ter") or "").strip()
            if ter:
                ter_eur += v * dec(ter, "TER") / 100
            elif a.strumenti[sid]["nome"] not in mancanti:
                mancanti.append(a.strumenti[sid]["nome"])
    bollo = base * ALIQUOTA_BOLLO / 100
    pct = (ter_eur + bollo) / base * 100 if base > 0 else ZERO
    return {"pct": float(round(pct, 3)), "ter": float(round(ter_eur, 2)), "bollo": float(round(bollo, 2)),
            "base": float(round(base, 2)), "ter_mancanti": sorted(mancanti)}


def per_perimetro(a: Archivio, p: Perimetro, impostazioni: dict[str, Decimal], pac: Decimal,
                  versamento: str | None = None, obiettivo: str | None = None) -> dict:
    serie = a.serie(p, dal=a.oggi)
    oggi_ = serie[-1] if serie else None
    investito = float(oggi_.valore - oggi_.liquidita) if oggi_ else 0.0
    liquidita = float(max(ZERO, oggi_.liquidita)) if oggi_ else 0.0
    v = dec(versamento, "Versamento mensile", non_negativo=True) if versamento not in (None, "") else pac
    o = dec(obiettivo, "Obiettivo", positivo=True) if obiettivo not in (None, "") else None
    tasso_liq, conti = tasso_liquidita(a, p)
    tassi = {k: float(impostazioni[f"proiezione_{k}_pct"]) for k, _ in SCENARI}
    inflazione = float(impostazioni["proiezione_inflazione_pct"])
    costi = costi_correnti(a, p)
    risultato = calcola(investito, liquidita, tasso_liq, float(v), tassi, inflazione, a.oggi, float(o) if o else None,
                        costi["pct"])
    for s in risultato["scenari"]:
        for punto in s["punti"] + s["orizzonti"]:
            for k, x in punto.items():
                if isinstance(x, float):
                    punto[k] = round(x, 2)
    return {"perimetro": p.nome, "oggi": a.oggi.isoformat(), "investito": round(investito, 2), "liquidita": round(liquidita, 2),
            "stimato": bool(oggi_ and oggi_.stato != "disponibile"),
            "versamento": float(v), "pac": float(pac), "obiettivo": float(o) if o else None,
            "tasso_liquidita": round(tasso_liq, 4), "conti": conti, "inflazione": inflazione, "tassi": tassi,
            "orizzonti": list(ORIZZONTI), "anni": ANNI, "costi": costi, **risultato}
