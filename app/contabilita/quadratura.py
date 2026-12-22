"""Controllo col broker: le quantità di ogni strumento e il saldo di ogni conto
secondo l'app, confrontati con quelli che l'utente legge nell'app della banca o del broker.

- Quantità: tutti i comparti sommati, come nella scheda Strumenti (le operazioni non dicono a quale broker
  appartengono). Il saldo dei conti è quello di oggi, con i movimenti a data futura già compresi.
- Tolleranza: metà dell'ultima cifra scritta. Chi scrive «12,35» perché il broker mostra due decimali non riceve
  un falso allarme su 12,3456; chi scrive tutte le cifre ha il controllo più stretto.
- Solo le righe compilate si confrontano. L'ultimo controllo si salva nella tabella `impostazioni`
  (chiave `quadratura_ultima`, in JSON): nessuna migrazione.
"""
from __future__ import annotations

import json
import sqlite3
from decimal import Decimal

from app.db import una
from app.util import ZERO, ErroreDati, adesso, dec, iso

from .motore import EPS, Archivio

CHIAVE = "quadratura_ultima"
MINIMO = Decimal("0.000001")


def _quantita(a: Archivio) -> dict[int, Decimal]:
    totali: dict[int, Decimal] = {}
    for pos in a.libro(a.oggi).values():
        totali[pos.strumento_id] = totali.get(pos.strumento_id, ZERO) + pos.quantita
    return {sid: q for sid, q in totali.items() if q > EPS}


def _ultimo(con: sqlite3.Connection) -> dict | None:
    r = una(con, "SELECT valore FROM impostazioni WHERE chiave = ?", CHIAVE)
    if not r or not r["valore"]:
        return None
    try:
        return json.loads(r["valore"])
    except ValueError:
        return None


def stato(con: sqlite3.Connection, a: Archivio) -> dict:
    """Le righe da controllare (quantità e saldi secondo l'app) e l'esito dell'ultimo controllo salvato."""
    quantita = _quantita(a)
    strumenti = sorted(({"id": sid, "nome": a.strumenti[sid]["nome"], "sigla": a.strumenti[sid]["sigla"],
                         "isin": a.strumenti[sid]["isin"], "app": float(q)} for sid, q in quantita.items()),
                       key=lambda x: x["nome"].lower())
    saldi = a.saldi_al(a.oggi)
    conti = [{"id": cid, "nome": c["nome"], "app": float(saldi.get(cid, ZERO))}
             for cid, c in sorted(a.conti.items(), key=lambda kv: kv[1]["nome"].lower())]
    return {"oggi": a.oggi.isoformat(), "strumenti": strumenti, "conti": conti, "ultimo": _ultimo(con)}


def _tolleranza(numero: Decimal, minima: Decimal) -> Decimal:
    esponente = numero.as_tuple().exponent
    mezza = Decimal(5).scaleb(esponente - 1) if isinstance(esponente, int) else minima
    return max(mezza, minima)


def _riga(tipo: str, ident: int, nome: str, app_valore: Decimal, scritto, minima: Decimal, campo: str) -> dict:
    visto = dec(scritto, campo)
    if tipo == "strumento" and visto < 0:
        raise ErroreDati(f"{campo}: non può essere negativa")
    differenza = app_valore - visto
    return {"tipo": tipo, "id": ident, "nome": nome, "app": float(app_valore), "broker": float(visto),
            "differenza": float(differenza), "torna": abs(differenza) <= _tolleranza(visto, minima)}


def _id(chiave) -> int:
    try:
        return int(chiave)
    except (TypeError, ValueError):
        raise ErroreDati("Riga sconosciuta") from None


def confronta(con: sqlite3.Connection, a: Archivio, dati: dict) -> dict:
    """Confronta le righe compilate (`strumenti` e `conti`: {id: valore scritto}) e salva l'esito come ultimo controllo."""
    quantita = _quantita(a)
    saldi = a.saldi_al(a.oggi)
    righe = []
    for chiave, valore in ((dati or {}).get("strumenti") or {}).items():
        if valore in (None, ""):
            continue
        sid = _id(chiave)
        if sid not in a.strumenti:
            raise ErroreDati("Strumento sconosciuto")
        nome = a.strumenti[sid]["nome"]
        righe.append(_riga("strumento", sid, nome, quantita.get(sid, ZERO), valore, MINIMO, f"Quantità di {nome}"))
    for chiave, valore in ((dati or {}).get("conti") or {}).items():
        if valore in (None, ""):
            continue
        cid = _id(chiave)
        if cid not in a.conti:
            raise ErroreDati("Conto sconosciuto")
        nome = a.conti[cid]["nome"]
        righe.append(_riga("conto", cid, nome, saldi.get(cid, ZERO), valore, Decimal("0.005"), f"Saldo di {nome}"))
    if not righe:
        raise ErroreDati("Scrivi almeno una quantità o un saldo da confrontare")
    esito = {"quando": iso(adesso()), "giorno": a.oggi.isoformat(), "righe": righe,
             "differenze": sum(1 for r in righe if not r["torna"])}
    con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (CHIAVE, json.dumps(esito)))
    return esito
