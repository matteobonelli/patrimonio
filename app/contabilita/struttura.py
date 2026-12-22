"""Struttura patrimoniale: comparti, casse, aggregazioni e perimetri di analisi.

Un perimetro è un insieme di comparti (le loro posizioni) e di casse (i conti, cioè la liquidità). Le chiavi:
  "tutto"   tutti i comparti e tutte le casse
  "c<id>"   un comparto con le casse che usa
  "a<id>"   un'aggregazione definita dall'utente
I movimenti interni al perimetro non sono apporti di capitale; quelli che ne attraversano il confine sì.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field

from app.db import tutte, una
from app.util import ErroreDati, adesso, iso

TUTTO = "tutto"


@dataclass
class Perimetro:
    chiave: str
    nome: str
    comparti: set[int] = field(default_factory=set)
    casse: set[int] = field(default_factory=set)
    aggregazione_id: int = 0          # dove si memorizzano gli obiettivi del ribilanciamento (0 = tutto)
    riserva_pct: str = "1"
    riserva_fissa: str = "0"          # euro tolti dalla liquidità usabile del perimetro, oltre alla riserva in %
    riserva_spese: str = "0"          # euro da tenere da parte oggi per le spese previste sulle casse del perimetro (v35)


def comparti(con: sqlite3.Connection) -> list[dict]:
    elenco = tutte(con, "SELECT * FROM comparti ORDER BY nome")
    legami = tutte(con, "SELECT * FROM comparti_casse")
    for c in elenco:
        c["casse"] = sorted({l["conto_id"] for l in legami if l["comparto_id"] == c["id"]}
                            | ({c["cassa_id"]} if c["cassa_id"] else set()))
    return elenco


def tipo_cassa(con: sqlite3.Connection) -> dict[int, dict]:
    """Per ogni conto: 'esclusiva' (un comparto), 'condivisa' (più comparti) o 'indipendente' (nessuno)."""
    uso: dict[int, set[int]] = {}
    for c in comparti(con):
        for k in c["casse"]:
            uso.setdefault(k, set()).add(c["id"])
    risultato = {}
    for conto in tutte(con, "SELECT id FROM conti"):
        quali = uso.get(conto["id"], set())
        risultato[conto["id"]] = {"tipo": "indipendente" if not quali else "esclusiva" if len(quali) == 1 else "condivisa",
                                  "comparti": sorted(quali)}
    return risultato


def aggregazioni(con: sqlite3.Connection) -> list[dict]:
    elenco = tutte(con, "SELECT * FROM aggregazioni ORDER BY nome")
    membri = tutte(con, "SELECT * FROM aggregazioni_membri")
    for a in elenco:
        a["comparti"] = sorted({m["comparto_id"] for m in membri if m["aggregazione_id"] == a["id"] and m["comparto_id"]})
        a["casse"] = sorted({m["conto_id"] for m in membri if m["aggregazione_id"] == a["id"] and m["conto_id"]})
    return elenco


def perimetro(con: sqlite3.Connection, chiave: str | None) -> Perimetro:
    p = _perimetro(con, chiave)
    r = una(con, "SELECT importo FROM riserve_fisse WHERE aggregazione_id = ?", p.aggregazione_id)
    p.riserva_fissa = r["importo"] if r else "0"
    from app.util import oggi
    from .spese import per_casse
    p.riserva_spese = str(round(per_casse(con, p.casse, oggi()), 2))
    return p


def _perimetro(con: sqlite3.Connection, chiave: str | None) -> Perimetro:
    chiave = (chiave or TUTTO).strip()
    if chiave == TUTTO:
        p = Perimetro(TUTTO, "Tutto il patrimonio",
                      {r["id"] for r in tutte(con, "SELECT id FROM comparti")},
                      {r["id"] for r in tutte(con, "SELECT id FROM conti")})
        r = una(con, "SELECT valore FROM impostazioni WHERE chiave = 'riserva_pct_tutto'")
        p.riserva_pct = r["valore"] if r else "1"
        return p
    try:
        ident = int(chiave[1:])
    except ValueError:
        raise ErroreDati(f"Perimetro sconosciuto: {chiave}") from None
    if chiave[0] == "c":
        c = next((x for x in comparti(con) if x["id"] == ident), None)
        if c is None:
            raise ErroreDati("Il comparto non esiste più")
        return Perimetro(chiave, c["nome"], {ident}, set(c["casse"]), aggregazione_id=-ident)
    if chiave[0] == "a":
        a = next((x for x in aggregazioni(con) if x["id"] == ident), None)
        if a is None:
            raise ErroreDati("L'aggregazione non esiste più")
        return Perimetro(chiave, a["nome"], set(a["comparti"]), set(a["casse"]), aggregazione_id=ident,
                         riserva_pct=a["riserva_pct"])
    raise ErroreDati(f"Perimetro sconosciuto: {chiave}")


def elenco_perimetri(con: sqlite3.Connection) -> list[dict]:
    voci = [{"chiave": TUTTO, "nome": "Tutto il patrimonio", "tipo": "tutto"}]
    voci += [{"chiave": f"a{a['id']}", "nome": a["nome"], "tipo": "aggregazione"} for a in aggregazioni(con)]
    voci += [{"chiave": f"c{c['id']}", "nome": c["nome"], "tipo": "comparto"} for c in comparti(con)]
    return voci


def comparto_predefinito(con: sqlite3.Connection) -> int:
    """Il comparto a cui va un'operazione quando non è indicato: l'unico che c'è, oppure il più vecchio.
    Se non ce n'è nessuno lo crea («Principale», senza cassa)."""
    r = una(con, "SELECT id FROM comparti ORDER BY id LIMIT 1")
    if r:
        return r["id"]
    return con.execute("INSERT INTO comparti (nome, descrizione, cassa_id, creato_il) VALUES ('Principale', '', NULL, ?)",
                       (iso(adesso()),)).lastrowid


def cassa_del_comparto(con: sqlite3.Connection, comparto_id: int | None) -> int | None:
    if not comparto_id:
        return None
    r = una(con, "SELECT cassa_id FROM comparti WHERE id = ?", comparto_id)
    return r["cassa_id"] if r else None
