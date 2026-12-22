"""Paese, settore e nota di ogni posizione e ripartizione per paese e settore (Dashboard → «Paesi e settori»).

I riepiloghi di dividendi e altri beni sono stati tolti il 30/11/2026. La tabella `dividendi` resta in uso: la scrive
l'importazione degli estratti conto e la legge il motore contabile."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.db import tutte


def profili(con: sqlite3.Connection) -> dict[int, dict]:
    return {r["id"]: {"paese": r["paese"], "settore": r["settore"], "nota_libera": r["nota_libera"]}
            for r in tutte(con, "SELECT id, paese, settore, nota_libera FROM strumenti")}


def ripartizione(posizioni: list[dict], profilo: dict[int, dict], campo: str) -> list[dict]:
    """Quote del valore delle posizioni aperte per paese o settore; chi non è classificato va in «Non indicato»."""
    somme: dict[str, float] = {}
    for p in posizioni:
        if p.get("chiusa") or p.get("candidato") or p.get("valore_eur") is None:
            continue
        nome = (profilo.get(p["id"], {}).get(campo) or "").strip() or "Non indicato"
        somme[nome] = somme.get(nome, 0.0) + float(p["valore_eur"])
    totale = sum(somme.values())
    return [{"nome": n, "valore": v, "quota": (v / totale * 100) if totale else 0.0}
            for n, v in sorted(somme.items(), key=lambda x: (x[0] == "Non indicato", -x[1]))]


def aggiungi_alla_panoramica(con: sqlite3.Connection, dati: dict, oggi: date) -> None:
    profilo = profili(con)
    for p in dati["posizioni"]:
        p["paese"] = profilo.get(p["id"], {}).get("paese", "")
        p["settore"] = profilo.get(p["id"], {}).get("settore", "")
        p["nota_libera"] = profilo.get(p["id"], {}).get("nota_libera", "")
    dati["per_paese"] = ripartizione(dati["posizioni"], profilo, "paese")
    dati["per_settore"] = ripartizione(dati["posizioni"], profilo, "settore")
