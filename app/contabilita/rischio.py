"""Rischio e confronto della parte investita di un perimetro.

Tutto riguarda la sola parte investita: valore delle posizioni, senza le casse.
- Flussi della parte investita: acquisti (+ il totale pagato), vendite (− il netto incassato), trasferimenti che
  entrano o escono dal perimetro, dividendi (−, perché il denaro lascia gli investimenti).
- Fattore del giorno con il Dietz modificato, come il TWRR degli indicatori.
- Volatilità: scarto quadratico dei rendimenti dei giorni di borsa (lunedì-venerdì; il fine settimana, in cui si
  muove solo Bitcoin, confluisce nel lunedì) × √252. Convenzione, non una fonte.
- Calo massimo: la discesa più ampia dell'indice TWRR da un suo massimo.
- Riferimento: ogni flusso della parte investita, nello stesso giorno, diviso secondo gli obiettivi del perimetro
  (per esempio 60/30/5/5) e poi lasciato correre, senza ribilanciare; le uscite tolgono in proporzione.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal

from app.util import ZERO

from .indicatori import _num, _pct, intervallo
from .motore import Archivio, Posizione
from .struttura import Perimetro

GIORNI_BORSA = 252
MIN_RENDIMENTI = 20          # sotto questa soglia la volatilità non si calcola
GIORNI_STORIA_BREVE = 365    # sotto un anno le cifre si segnalano come poco affidabili


def flussi_investiti(a: Archivio, p: Perimetro, al: date) -> dict[date, Decimal]:
    """Denaro entrato (+) o uscito (−) dalla parte investita, giorno per giorno."""
    flussi: dict[date, Decimal] = {}
    libro: dict[tuple[int, int], Posizione] = {}
    fine = al.isoformat()
    for o in a.operazioni:
        if o["data"] > fine:
            break
        g = date.fromisoformat(o["data"])
        if o["tipo"] == "trasferimento":
            da_dentro = o["comparto_id"] in p.comparti
            a_dentro = (o["comparto_dest_id"] or o["comparto_id"]) in p.comparti
            if da_dentro != a_dentro:
                pos = libro.get((o["strumento_id"], o["comparto_id"]))
                if pos and pos.quantita > 0:
                    parziale = Posizione(o["strumento_id"], o["comparto_id"], min(Decimal(o["quantita"]), pos.quantita))
                    v = a.valore_posizione(parziale, g, telquel=True)["valore"] or ZERO
                    flussi[g] = flussi.get(g, ZERO) + (v if a_dentro else -v)
        elif o["comparto_id"] in p.comparti:
            totale = a.totale_eur(o)
            flussi[g] = flussi.get(g, ZERO) + (totale if o["tipo"] == "acquisto" else -totale)
        a.applica(libro, o)
    for d in a.dividendi:
        if d["data"] <= fine and d["comparto_id"] in p.comparti:
            g = date.fromisoformat(d["data"])
            flussi[g] = flussi.get(g, ZERO) - Decimal(d["importo_cent"]) / 100
    return flussi


def _fattori(valori: list[float], flussi: list[float], precedente: float) -> list[float | None]:
    """Fattore di rendimento di ogni giorno (Dietz modificato); None quando non c'è nulla da far rendere."""
    risultato = []
    for v, f in zip(valori, flussi):
        base = precedente + f / 2
        risultato.append(1 + (v - precedente - f) / base if base > 0.005 and (precedente > 0.005 or f > 0) else None)
        precedente = v
    return risultato


def _rendimenti_di_borsa(giorni: list[date], fattori: list[float | None]) -> list[tuple[date, float]]:
    """Rendimenti dei giorni dal lunedì al venerdì; sabato e domenica si sommano (composti) al giorno dopo."""
    risultato, accumulo, attivo = [], 1.0, False
    for g, f in zip(giorni, fattori):
        if f is not None:
            accumulo *= f
            attivo = True
        if g.weekday() < 5 and attivo:
            risultato.append((g, accumulo - 1))
            accumulo, attivo = 1.0, False
    return risultato


def _calo_massimo(giorni: list[date], indice: list[float | None]) -> tuple[dict | None, list[float | None]]:
    """Calo massimo dell'indice e serie del calo dal massimo precedente (0 = sul massimo)."""
    massimo, data_massimo = None, None
    peggiore = None
    cali: list[float | None] = []
    for g, x in zip(giorni, indice):
        if x is None:
            cali.append(None)
            continue
        if massimo is None or x >= massimo:
            massimo, data_massimo = x, g
        calo = x / massimo - 1
        cali.append(calo)
        if peggiore is None or calo < peggiore["calo"]:
            peggiore = {"calo": calo, "dal": data_massimo, "al": g, "massimo": massimo}
    if not peggiore or peggiore["calo"] >= 0:
        return None, cali
    recupero = next((g for g, x in zip(giorni, indice) if g > peggiore["al"] and x is not None and x >= peggiore["massimo"]), None)
    return {"valore": _pct(peggiore["calo"]), "dal": peggiore["dal"].isoformat(), "al": peggiore["al"].isoformat(),
            "recuperato_il": recupero.isoformat() if recupero else None,
            "giorni": (peggiore["al"] - peggiore["dal"]).days}, cali


def _mesi(giorni: list[date], fattori: list[float | None]) -> list[tuple[str, float]]:
    mesi: dict[str, float] = {}
    for g, f in zip(giorni, fattori):
        if f is not None:
            chiave = g.strftime("%Y-%m")
            mesi[chiave] = mesi.get(chiave, 1.0) * f
    return [(m, f - 1) for m, f in mesi.items()]


def _riferimento(a: Archivio, pesi: dict[int, Decimal], giorni: list[date], flussi: list[Decimal],
                 *, telquel: bool) -> tuple[list[float | None], list[str]]:
    """Valore giorno per giorno del portafoglio di riferimento e strumenti senza prezzo in qualche giorno."""
    quantita = {sid: ZERO for sid in pesi}
    valori: list[float | None] = []
    senza_prezzo: set[int] = set()
    for g, flusso in zip(giorni, flussi):
        unitari = {}
        for sid in pesi:
            v = a.valore_posizione(Posizione(sid, 0, Decimal(1)), g, telquel=telquel)["valore"]
            if v is None or v <= 0:
                senza_prezzo.add(sid)
            else:
                unitari[sid] = v
        if len(unitari) < len(pesi):
            valori.append(None)
            continue
        valore = sum((quantita[s] * unitari[s] for s in pesi), ZERO)
        if flusso > 0:
            for sid, peso in pesi.items():
                quantita[sid] += flusso * peso / unitari[sid]
        elif flusso < 0 and valore > 0:
            resta = max(ZERO, 1 - (-flusso) / valore)
            for sid in quantita:
                quantita[sid] *= resta
        valori.append(float(sum((quantita[s] * unitari[s] for s in pesi), ZERO)))
    return valori, [a.strumenti[s]["nome"] for s in sorted(senza_prezzo)]


def calcola(a: Archivio, p: Perimetro, obiettivi: dict[int, Decimal], periodo: str = "inizio",
            dal: str | None = None, al: str | None = None, *, telquel: bool = True, max_punti: int = 400) -> dict:
    primo = a.primo_giorno()
    if primo is None:
        return {"punti": [], "rischio": None, "confronto": None}
    inizio, fine = intervallo(periodo, a.oggi, primo, dal, al)
    tutti = a.serie(p, al=fine, telquel=telquel)
    prima = [x for x in tutti if x.data < inizio]
    punti = [x for x in tutti if x.data >= inizio]
    per_giorno = flussi_investiti(a, p, fine)
    giorni = [x.data for x in punti]
    investito = [float(x.valore - x.liquidita) for x in punti]
    flussi = [per_giorno.get(g, ZERO) for g in giorni]
    v0 = float(prima[-1].valore - prima[-1].liquidita) if prima else 0.0
    if v0 > 0.005 and flussi:              # periodo che non parte dall'inizio: il riferimento parte con lo stesso valore
        flussi[0] += Decimal(str(v0))
        precedente = 0.0
    else:
        precedente = v0
    fattori = _fattori(investito, [float(f) for f in flussi], precedente)

    indice, cumulato, iniziato = [], 1.0, False
    for f in fattori:
        if f is not None:
            cumulato *= f
            iniziato = True
        indice.append(cumulato if iniziato else None)

    borsa = _rendimenti_di_borsa(giorni, fattori)
    volatilita = None
    if len(borsa) >= MIN_RENDIMENTI:
        r = [x for _, x in borsa]
        media = sum(r) / len(r)
        volatilita = math.sqrt(sum((x - media) ** 2 for x in r) / (len(r) - 1)) * math.sqrt(GIORNI_BORSA)
    calo, cali = _calo_massimo(giorni, indice)
    peggior_giorno = min(borsa, key=lambda x: x[1]) if borsa else None
    mesi = _mesi(giorni, fattori)
    peggior_mese = min(mesi, key=lambda x: x[1]) if mesi else None
    primo_attivo = next((g for g, x in zip(giorni, indice) if x is not None), None)
    giorni_storia = (giorni[-1] - primo_attivo).days if primo_attivo else 0
    rischio = {
        "volatilita": _pct(volatilita), "rendimenti_di_borsa": len(borsa), "min_rendimenti": MIN_RENDIMENTI,
        "calo_massimo": calo,
        "calo_attuale": _pct(cali[-1]) if cali and cali[-1] is not None else None,
        "peggior_giorno": {"data": peggior_giorno[0].isoformat(), "valore": _pct(peggior_giorno[1])} if peggior_giorno else None,
        "peggior_mese": {"mese": peggior_mese[0], "valore": _pct(peggior_mese[1])} if peggior_mese else None,
        "giorni_di_storia": giorni_storia, "storia_breve": giorni_storia < GIORNI_STORIA_BREVE,
    }

    totale_pesi = sum((v for v in obiettivi.values() if v > 0), ZERO)
    confronto = None
    rif: list[float | None] = [None] * len(giorni)
    if totale_pesi > 0 and giorni:
        pesi = {sid: v / totale_pesi for sid, v in obiettivi.items() if v > 0 and sid in a.strumenti}
        rif, senza_prezzo = _riferimento(a, pesi, giorni, flussi, telquel=telquel)
        tuo, suo = investito[-1], rif[-1]
        confronto = {
            "composizione": [{"strumento_id": sid, "nome": a.strumenti[sid]["nome"], "peso": _num(peso * 100)}
                             for sid, peso in sorted(pesi.items(), key=lambda x: -x[1])],
            "valore": _num(tuo), "riferimento": _num(suo) if suo is not None else None,
            "differenza": _num(tuo - suo) if suo is not None else None,
            "differenza_pct": _pct(tuo / suo - 1) if suo else None,
            "senza_prezzo": senza_prezzo,
        }

    passo = max(1, math.ceil(len(giorni) / max_punti))
    serie = []
    apportato = 0.0
    for i, g in enumerate(giorni):
        apportato += float(flussi[i])
        if i % passo and i != len(giorni) - 1:
            continue
        serie.append({"data": g.isoformat(), "investito": _num(investito[i]), "riferimento": _num(rif[i]) if rif[i] is not None else None,
                      "apportato": _num(apportato), "calo": _pct(cali[i]) if cali[i] is not None else None})
    return {"dal": inizio.isoformat(), "al": fine.isoformat(), "rischio": rischio, "confronto": confronto, "punti": serie}
