"""Tasse: plusvalenze e minusvalenze realizzate per anno, «zainetto» delle minusvalenze e bollo stimato e costi dell'anno (TER dei fondi in euro, bollo, commissioni).

Stima di controllo, non consulenza fiscale: in regime amministrato l'imposta vera la calcola e la trattiene il
broker. Regole usate (Italia, verificate il 30/11/2026 su stampa fiscale, non sui testi di legge):
- le plusvalenze di ETF e fondi sono redditi di capitale: si tassano sempre e non usano lo zainetto;
- le minusvalenze (anche quelle degli ETF) e le plusvalenze di azioni, ETC e obbligazioni sono redditi diversi:
  si compensano tra loro nello stesso anno e le perdite avanzate restano usabili nei quattro anni successivi;
- in regime amministrato lo zainetto vale presso un solo intermediario: qui si tiene per comparto;
- cripto: aliquota 33% dal 2026; la compensazione con gli altri redditi diversi è incerta, quindi per prudenza
  le cripto hanno uno zainetto separato;
- bollo: 0,2% l'anno sul valore di titoli, fondi e cripto; 34,20 € sui conti correnti con giacenza media sopra
  5.000 €; 0,2% sui conti deposito.
Il calcolo segue il costo medio ponderato del motore; le compensazioni si fanno sul netto dell'anno.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from app.db import tutte
from app.portafoglio.calcoli import giacenza_media
from app.util import D, ZERO

from . import obbligazioni
from .motore import Archivio, Posizione
from .ribilancia import aliquota_plusvalenze
from .struttura import Perimetro

CENTO = Decimal(100)
ANNI_RIPORTO = 4
ALIQUOTA_BOLLO = Decimal("0.2")
BOLLO_CONTO_CORRENTE = Decimal("34.20")
SOGLIA_CONTO_CORRENTE = Decimal("5000")
CLASSI_CAPITALE = ("etf", "fondo")
GRUPPI = {"capitale": "ETF e fondi (redditi di capitale)", "diversi": "Azioni, ETC e obbligazioni (redditi diversi)",
          "cripto": "Cripto"}


def gruppo_fiscale(a: Archivio, sid: int) -> str:
    """«capitale», «diversi» o «cripto». Un «etf» fatto per lo più di materie prime si tratta come un ETC; una
    «obbligazione» senza cedola è un ETF obbligazionario (per esempio BONDX), quindi reddito di capitale."""
    s = a.strumenti[sid]
    classe = s.get("classe") or ""
    if classe == "cripto" or (s.get("ruolo") or "") == "cripto":
        return "cripto"
    if classe == "obbligazione" and not obbligazioni.e_obbligazione(s):
        return "capitale"
    if classe in CLASSI_CAPITALE:
        if a.classi.get(sid, {}).get("materie_prime", ZERO) >= Decimal("0.5"):
            return "diversi"
        return "capitale"
    return "diversi"


def vendite(a: Archivio, comparti: set[int]) -> list[dict]:
    """Ogni vendita con il suo risultato fiscale: ricavo meno commissioni meno costo medio (le imposte trattenute
    sulla vendita non riducono la plusvalenza: si riportano a parte)."""
    libro: dict[tuple[int, int], Posizione] = {}
    righe = []
    for o in a.operazioni:
        chiave = (o["strumento_id"], o["comparto_id"])
        prima = libro[chiave].realizzato_eur if chiave in libro else ZERO
        a.applica(libro, o)
        if o["tipo"] != "vendita" or o["comparto_id"] not in comparti:
            continue
        imposte = a.parti_eur(o)["imposte"]
        risultato = libro[chiave].realizzato_eur - prima + imposte
        s = a.strumenti[o["strumento_id"]]
        righe.append({"data": o["data"], "anno": int(o["data"][:4]), "comparto_id": o["comparto_id"],
                      "strumento_id": o["strumento_id"], "nome": s["nome"], "gruppo": gruppo_fiscale(a, o["strumento_id"]),
                      "aliquota": aliquota_plusvalenze(s), "risultato": risultato, "imposte": imposte})
    return righe


@dataclass
class _Anno:
    plus_capitale: Decimal = ZERO
    imposta_capitale: Decimal = ZERO
    plus_diversi: Decimal = ZERO
    imposta_lorda_diversi: Decimal = ZERO       # come se non ci fossero perdite da compensare
    minus: Decimal = ZERO                       # negativo
    plus_cripto: Decimal = ZERO
    imposta_lorda_cripto: Decimal = ZERO
    minus_cripto: Decimal = ZERO
    trattenute: Decimal = ZERO


def _compensa(residui: list[dict], anno: int, plus: Decimal, minus: Decimal) -> tuple[Decimal, Decimal, list[dict]]:
    """Nettizza l'anno e usa le perdite degli anni precedenti, dalle più vecchie. Restituisce (imponibile, perdite
    pregresse usate, residui aggiornati)."""
    residui = [r for r in residui if anno <= r["anno"] + ANNI_RIPORTO]
    netto = plus + minus
    usate = ZERO
    if netto > 0:
        for r in residui:
            uso = min(r["residuo"], netto - usate)
            r["residuo"] -= uso
            r["usato"] += uso
            usate += uso
        return netto - usate, usate, residui
    if netto < 0:
        residui.append({"anno": anno, "importo": -netto, "usato": ZERO, "residuo": -netto})
        residui.sort(key=lambda r: r["anno"])
    return ZERO, ZERO, residui


def _n(x: Decimal) -> float:
    return float(round(x, 2))


def riepilogo_comparto(righe: list[dict], oggi: date, partenza: list[dict] | None = None) -> dict:
    """`partenza`: perdite nate prima dei dati dell'app ({anno, gruppo, importo}), messe nello zainetto dall'inizio."""
    anni: dict[int, _Anno] = {}
    for r in righe:
        v = anni.setdefault(r["anno"], _Anno())
        v.trattenute += r["imposte"]
        x = r["risultato"]
        if r["gruppo"] == "cripto":
            if x > 0:
                v.plus_cripto += x
                v.imposta_lorda_cripto += x * r["aliquota"] / CENTO
            else:
                v.minus_cripto += x
        elif x < 0:
            v.minus += x
        elif r["gruppo"] == "capitale":
            v.plus_capitale += x
            v.imposta_capitale += x * r["aliquota"] / CENTO
        else:
            v.plus_diversi += x
            v.imposta_lorda_diversi += x * r["aliquota"] / CENTO
    residui: list[dict] = []
    residui_cripto: list[dict] = []
    for x in sorted(partenza or [], key=lambda x: x["anno"]):
        importo = D(x["importo"])
        voce = {"anno": int(x["anno"]), "importo": importo, "usato": ZERO, "residuo": importo, "partenza": True}
        (residui_cripto if x["gruppo"] == "cripto" else residui).append(voce)
    residui.sort(key=lambda r: r["anno"])
    residui_cripto.sort(key=lambda r: r["anno"])
    elenco = []
    for anno in sorted(anni):
        v = anni[anno]
        imponibile, usate, residui = _compensa(residui, anno, v.plus_diversi, v.minus)
        imponibile_c, usate_c, residui_cripto = _compensa(residui_cripto, anno, v.plus_cripto, v.minus_cripto)
        # l'aliquota media delle plusvalenze diverse dell'anno si applica alla parte che resta imponibile
        imposta_diversi = v.imposta_lorda_diversi * imponibile / v.plus_diversi if v.plus_diversi else ZERO
        imposta_cripto = v.imposta_lorda_cripto * imponibile_c / v.plus_cripto if v.plus_cripto else ZERO
        elenco.append({"anno": anno, "plus_capitale": _n(v.plus_capitale), "plus_diversi": _n(v.plus_diversi),
                       "plus_cripto": _n(v.plus_cripto), "minus": _n(v.minus), "minus_cripto": _n(v.minus_cripto),
                       "zainetto_usato": _n(usate + usate_c), "imponibile_diversi": _n(imponibile + imponibile_c),
                       "imposta_stimata": _n(v.imposta_capitale + imposta_diversi + imposta_cripto),
                       "imposte_registrate": _n(v.trattenute)})

    def aperti(lista: list[dict], gruppo: str) -> list[dict]:
        return [{"anno": r["anno"], "gruppo": gruppo, "importo": _n(r["importo"]), "usato": _n(r["usato"]),
                 "residuo": _n(r["residuo"]), "scade": f"{r['anno'] + ANNI_RIPORTO}-12-31",
                 "scade_quest_anno": r["anno"] + ANNI_RIPORTO == oggi.year, "partenza": r.get("partenza", False)}
                for r in lista if r["residuo"] > 0 and r["anno"] + ANNI_RIPORTO >= oggi.year]

    zainetto = aperti(residui, "diversi") + aperti(residui_cripto, "cripto")
    return {"anni": sorted(elenco, key=lambda x: x["anno"], reverse=True), "zainetto": zainetto,
            "zainetto_totale": _n(sum((D(z["residuo"]) for z in zainetto), ZERO))}


def bollo(con: sqlite3.Connection, a: Archivio, p: Perimetro) -> dict:
    """Bollo dell'anno in corso stimato sul valore di oggi (il broker usa il valore a fine periodo)."""
    libro = a.libro()
    righe = []
    base = ZERO
    for (sid, cid), pos in libro.items():
        if cid not in p.comparti or pos.quantita <= 0:
            continue
        v = a.valore_posizione(pos, a.oggi, telquel=False)
        if v["valore"] is None:
            continue
        base += v["valore"]
    titoli = base * ALIQUOTA_BOLLO / CENTO
    for k in sorted(p.casse):
        c = a.conti.get(k)
        if not c or c["tipo"] not in ("conto_corrente", "conto_deposito"):
            continue
        g = giacenza_media(con, k, a.oggi.year, a.oggi)
        if not g:
            continue
        media = g["valore"]
        if c["tipo"] == "conto_corrente":
            importo = BOLLO_CONTO_CORRENTE if media > SOGLIA_CONTO_CORRENTE else ZERO
        else:
            importo = max(ZERO, media) * ALIQUOTA_BOLLO / CENTO
        righe.append({"conto_id": k, "nome": c["nome"], "tipo": c["tipo"], "giacenza_media": _n(media), "importo": _n(importo)})
    return {"anno": a.oggi.year, "base_titoli": _n(base), "aliquota": float(ALIQUOTA_BOLLO), "titoli": _n(titoli),
            "conti": righe, "totale": _n(titoli + sum((D(r["importo"]) for r in righe), ZERO))}


def e_fondo(a: Archivio, sid: int) -> bool:
    """ETF, ETC e fondi (anche obbligazionari, come BONDX): gli strumenti che hanno un costo annuo (TER)."""
    s = a.strumenti[sid]
    classe = s.get("classe") or ""
    return classe in CLASSI_CAPITALE or (classe == "obbligazione" and not obbligazioni.e_obbligazione(s))


def costi(a: Archivio, p: Perimetro, bollo_: dict) -> dict:
    """Costi dell'anno: TER dei fondi posseduti (valore di oggi × TER, stima: il TER è già tolto dal prezzo, non si
    paga a parte), bollo stimato (lo stesso della carta del bollo) e commissioni pagate nell'anno in corso (dato vero)."""
    valori: dict[int, Decimal] = {}
    for (sid, cid), pos in a.libro().items():
        if cid not in p.comparti or pos.quantita <= 0 or not e_fondo(a, sid):
            continue
        v = a.valore_posizione(pos, a.oggi, telquel=False)
        if v["valore"] is not None:
            valori[sid] = valori.get(sid, ZERO) + v["valore"]
    fondi = []
    totale_fondi = ZERO
    for sid, valore in sorted(valori.items(), key=lambda x: -x[1]):
        s = a.strumenti[sid]
        ter = D(s["ter"]) if (s.get("ter") or "").strip() else None
        annuo = valore * ter / CENTO if ter is not None else None
        totale_fondi += annuo or ZERO
        fondi.append({"strumento_id": sid, "nome": s["nome"], "sigla": s.get("sigla") or "", "valore": _n(valore),
                      "ter": float(ter) if ter is not None else None, "annuo": _n(annuo) if annuo is not None else None})
    commissioni = ZERO
    quante = 0
    for o in a.operazioni:
        if o["comparto_id"] in p.comparti and o["data"][:4] == str(a.oggi.year):
            c = a.parti_eur(o)["commissioni"]
            if c:
                commissioni += c
                quante += 1
    totale = totale_fondi + D(bollo_["totale"]) + commissioni
    base = D(bollo_["base_titoli"])
    return {"anno": a.oggi.year, "fondi": fondi, "fondi_totale": _n(totale_fondi),
            "ter_mancanti": sum(1 for f in fondi if f["ter"] is None), "bollo": bollo_["totale"],
            "commissioni": _n(commissioni), "operazioni_con_commissioni": quante, "totale": _n(totale),
            "al_mese": _n(totale / 12), "base": _n(base), "percentuale": float(round(totale / base * CENTO, 2)) if base > 0 else None}


def perdite_di_partenza(con: sqlite3.Connection) -> list[dict]:
    return tutte(con, "SELECT * FROM perdite_di_partenza ORDER BY comparto_id, anno, id")


def riepilogo(con: sqlite3.Connection, a: Archivio, p: Perimetro) -> dict:
    tutte_le_vendite = vendite(a, p.comparti)
    partenza = [x for x in perdite_di_partenza(con) if x["comparto_id"] in p.comparti]
    comparti = []
    for cid in sorted(p.comparti, key=lambda c: a.comparti[c]["nome"].lower() if c in a.comparti else ""):
        righe = [r for r in tutte_le_vendite if r["comparto_id"] == cid]
        sue = [x for x in partenza if x["comparto_id"] == cid]
        if (not righe and not sue) or cid not in a.comparti:
            continue
        comparti.append({"id": cid, "nome": a.comparti[cid]["nome"], **riepilogo_comparto(righe, a.oggi, sue)})
    elenco = [{"id": x["id"], "comparto_id": x["comparto_id"], "comparto": a.comparti.get(x["comparto_id"], {}).get("nome", ""),
               "anno": x["anno"], "gruppo": x["gruppo"], "importo": _n(D(x["importo"])), "nota": x["nota"]} for x in partenza]
    scelta = [{"id": c, "nome": a.comparti[c]["nome"]} for c in sorted(p.comparti) if c in a.comparti]
    b = bollo(con, a, p)
    return {"perimetro": p.nome, "anno": a.oggi.year, "comparti": comparti, "bollo": b, "costi": costi(a, p, b), "gruppi": GRUPPI,
            "perdite_di_partenza": elenco, "comparti_perimetro": scelta}
