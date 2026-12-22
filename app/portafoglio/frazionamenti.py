"""Frazionamenti (split) e raggruppamenti: rettificano le operazioni passate di una posizione.

Per ogni `da` azioni vecchie se ne ricevono `a` nuove (8 per 1 = «per ogni 1 ne ricevi 8»; un
raggruppamento 1 nuova ogni 10 vecchie = da 10 a 1). Le operazioni precedenti alla data di efficacia
cambiano quantità (× a/da) e prezzo (× da/a): il controvalore e quindi il costo di carico restano
uguali. Quelle dello stesso giorno o successive sono già al prezzo nuovo e non si toccano.
"""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal, localcontext

from app.db import tutte
from app.util import D, ErroreDati, data_da, iso, adesso, oggi, testo_dec

MASSIMO = 1000


def _intero(valore, etichetta: str) -> int:
    try:
        n = int(str(valore).strip())
    except ValueError:
        raise ErroreDati(f"{etichetta}: scrivi un numero intero (per esempio 8)") from None
    if not 1 <= n <= MASSIMO:
        raise ErroreDati(f"{etichetta}: deve essere tra 1 e {MASSIMO}")
    return n


def leggi(dati: dict) -> dict:
    """Rapporto e data scritti dall'utente: {da, a, data}."""
    da, a = _intero(dati.get("da"), "Azioni vecchie"), _intero(dati.get("a"), "Azioni nuove")
    if da == a:
        raise ErroreDati("Il rapporto 1 a 1 non cambia nulla")
    giorno = data_da(dati.get("data"), "Data del frazionamento")
    if giorno > oggi():
        raise ErroreDati("Il frazionamento si registra dal giorno in cui è efficace: la data non può essere futura")
    return {"da": da, "a": a, "data": giorno.isoformat()}


def _rettifica(valore: str, moltiplicatore: Decimal, divisore: Decimal) -> str:
    with localcontext() as ctx:
        ctx.prec = 40
        return testo_dec(D(valore) * moltiplicatore / divisore)


def _operazioni_prima(con: sqlite3.Connection, strumento_id: int, giorno: str) -> list[dict]:
    return tutte(con, "SELECT * FROM operazioni WHERE strumento_id = ? AND data < ? ORDER BY data, id",
                 strumento_id, giorno)


def controlla(con: sqlite3.Connection, strumento: dict, f: dict) -> list[dict]:
    """Le operazioni che verrebbero rettificate; solleva ErroreDati se il frazionamento non ha senso."""
    if strumento["quotazione"] == "percentuale":
        raise ErroreDati("Le obbligazioni quotate in percentuale del nominale non hanno frazionamenti")
    if con.execute("SELECT 1 FROM frazionamenti WHERE strumento_id = ? AND data = ? AND da = ? AND a = ?",
                   (strumento["id"], f["data"], f["da"], f["a"])).fetchone():
        raise ErroreDati("Questo frazionamento è già stato registrato per questa posizione")
    operazioni = _operazioni_prima(con, strumento["id"], f["data"])
    if not operazioni:
        raise ErroreDati("Non ci sono operazioni precedenti a quella data: non c'è nulla da rettificare")
    return operazioni


def anteprima(con: sqlite3.Connection, strumento: dict, f: dict) -> dict:
    operazioni = controlla(con, strumento, f)
    a, da = Decimal(f["a"]), Decimal(f["da"])
    righe = [{"data": o["data"], "tipo": o["tipo"], "quantita_prima": o["quantita"],
              "quantita_dopo": _rettifica(o["quantita"], a, da),
              "prezzo_prima": o["prezzo"], "prezzo_dopo": _rettifica(o["prezzo"], da, a)} for o in operazioni]
    manuali = con.execute("SELECT COUNT(*) FROM prezzi_manuali WHERE strumento_id = ? AND data < ?",
                          (strumento["id"], f["data"])).fetchone()[0]
    soglie = [{"lato": lato, "prima": strumento[chiave], "dopo": _rettifica(strumento[chiave], da, a)}
              for lato, chiave in (("sotto", "soglia_sotto"), ("sopra", "soglia_sopra")) if strumento[chiave]]
    return {"operazioni": righe, "prezzi_manuali": manuali, "soglie": soglie,
            "da": f["da"], "a": f["a"], "data": f["data"]}


def applica(con: sqlite3.Connection, strumento: dict, f: dict) -> int:
    """Rettifica operazioni e prezzi manuali precedenti alla data e le soglie degli avvisi di prezzo, svuota le
    chiusure scaricate (si riscaricano già rettificate) e registra il frazionamento. Restituisce quante operazioni ha rettificato."""
    operazioni = controlla(con, strumento, f)
    a, da = Decimal(f["a"]), Decimal(f["da"])
    for o in operazioni:
        con.execute("UPDATE operazioni SET quantita = ?, prezzo = ? WHERE id = ?",
                    (_rettifica(o["quantita"], a, da), _rettifica(o["prezzo"], da, a), o["id"]))
    for p in tutte(con, "SELECT id, prezzo FROM prezzi_manuali WHERE strumento_id = ? AND data < ?",
                   strumento["id"], f["data"]):
        con.execute("UPDATE prezzi_manuali SET prezzo = ? WHERE id = ?", (_rettifica(p["prezzo"], da, a), p["id"]))
    # Anche gli avvisi di prezzo sono prezzi: senza rettifica un avviso «sotto» scatterebbe subito.
    if strumento["soglia_sotto"] or strumento["soglia_sopra"]:
        con.execute("UPDATE strumenti SET soglia_sotto = ?, soglia_sopra = ?, soglia_vista = '' WHERE id = ?",
                    (_rettifica(strumento["soglia_sotto"], da, a) if strumento["soglia_sotto"] else "",
                     _rettifica(strumento["soglia_sopra"], da, a) if strumento["soglia_sopra"] else "", strumento["id"]))
    con.execute("DELETE FROM chiusure WHERE strumento_id = ?", (strumento["id"],))
    con.execute("""INSERT INTO frazionamenti (strumento_id, data, da, a, operazioni_rettificate, applicato_il)
                   VALUES (?, ?, ?, ?, ?, ?)""", (strumento["id"], f["data"], f["da"], f["a"], len(operazioni),
                                                   iso(adesso())))
    return len(operazioni)


def elenco(con: sqlite3.Connection, strumento_id: int) -> list[dict]:
    return [{"id": r["id"], "data": r["data"], "da": r["da"], "a": r["a"], "operazioni": r["operazioni_rettificate"],
             "applicato_il": r["applicato_il"]}
            for r in tutte(con, "SELECT * FROM frazionamenti WHERE strumento_id = ? ORDER BY data DESC, id DESC",
                           strumento_id)]
