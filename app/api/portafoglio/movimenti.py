"""Movimenti dei conti e trasferimenti tra conti."""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Body, Request

from app.sicurezza import cestino
from app.db import apri, tutte
from app.util import adesso, data_da, dec, ErroreDati, in_cent, iso
from app.api.comuni import fatto, inserisci_movimento, scelta, testo, tocca_conto, trova


router = APIRouter()


def _leggi_movimento(dati: dict, tipo_fisso: str | None = None) -> dict:
    tipo = tipo_fisso or scelta(dati, "tipo", "Tipo", ("entrata", "uscita"))
    if tipo in ("entrata", "uscita"):
        importo = dec(dati.get("importo"), "Importo", positivo=True)
        cent = in_cent(importo) * (1 if tipo == "entrata" else -1)
    else:
        cent = in_cent(dec(dati.get("importo"), "Importo"))     # rettifica e saldo iniziale: con segno
    if cent == 0:
        raise ErroreDati("Importo: non può essere zero")
    return {
        "tipo": tipo, "importo_cent": cent,
        "data": data_da(dati.get("data"), "Data").isoformat(),
        "descrizione": testo(dati, "descrizione", "Descrizione"),
        "categoria": testo(dati, "categoria", "Categoria", massimo=60),
    }


@router.get("/api/movimenti")
async def elenco_movimenti(conto_id: int | None = None, limite: int = 300):
    limite = max(1, min(limite, 2000))
    filtro, parametri = ("WHERE m.conto_id = ?", [conto_id]) if conto_id else ("", [])
    with apri() as con:
        righe = tutte(con, f"""SELECT m.*, c.nome AS conto,
                                      (SELECT c2.conto_id FROM movimenti c2 WHERE c2.gruppo = m.gruppo AND c2.id <> m.id) AS controparte_id,
                                      (SELECT k.nome FROM movimenti c2 JOIN conti k ON k.id = c2.conto_id
                                        WHERE c2.gruppo = m.gruppo AND c2.id <> m.id) AS controparte
                               FROM movimenti m JOIN conti c ON c.id = m.conto_id
                               {filtro} ORDER BY m.data DESC, m.id DESC LIMIT ?""", *parametri, limite)
        totale = con.execute(f"SELECT COUNT(*) FROM movimenti m {filtro}", parametri).fetchone()[0]
        categorie = [r["categoria"] for r in tutte(
            con, "SELECT DISTINCT categoria FROM movimenti WHERE categoria <> '' ORDER BY categoria COLLATE NOCASE")]
    return {
        "movimenti": [{"id": m["id"], "conto_id": m["conto_id"], "conto": m["conto"], "data": m["data"],
                       "importo": m["importo_cent"] / 100, "tipo": m["tipo"], "descrizione": m["descrizione"],
                       "categoria": m["categoria"], "gruppo": m["gruppo"], "operazione_id": m["operazione_id"],
                       "controparte_id": m["controparte_id"], "controparte": m["controparte"]} for m in righe],
        "totale": totale, "categorie": categorie,
    }


@router.post("/api/movimenti")
async def crea_movimento(request: Request, dati: dict = Body(...)):
    m = _leggi_movimento(dati)
    with apri() as con:
        conto = trova(con, "conti", int(dati.get("conto_id") or 0), "Il conto")
        inserisci_movimento(con, conto["id"], m["data"], m["importo_cent"], m["tipo"], m["descrizione"], m["categoria"])
        tocca_conto(con, conto["id"])
    return await fatto(request)


@router.put("/api/movimenti/{movimento_id}")
async def modifica_movimento(movimento_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        esistente = trova(con, "movimenti", movimento_id, "Il movimento")
        _solo_movimento_libero(esistente, modifica=True)
        fisso = esistente["tipo"] if esistente["tipo"] in ("rettifica", "saldo_iniziale") else None
        m = _leggi_movimento(dati, fisso)
        conto = trova(con, "conti", int(dati.get("conto_id") or esistente["conto_id"]), "Il conto")
        con.execute("""UPDATE movimenti SET conto_id = ?, data = ?, importo_cent = ?, tipo = ?, descrizione = ?, categoria = ?
                       WHERE id = ?""",
                    (conto["id"], m["data"], m["importo_cent"], m["tipo"], m["descrizione"], m["categoria"], movimento_id))
        tocca_conto(con, conto["id"])
        if conto["id"] != esistente["conto_id"]:
            tocca_conto(con, esistente["conto_id"])
    return await fatto(request)


def _solo_movimento_libero(movimento: dict, modifica: bool) -> None:
    """I movimenti generati da un acquisto o da una vendita si cambiano solo dall'operazione;
    i lati di un trasferimento si modificano insieme, dal trasferimento."""
    if movimento["operazione_id"]:
        raise ErroreDati("Questo movimento è collegato a un'operazione sugli investimenti: apri la posizione "
                         "e modifica o elimina l'operazione", "collegato")
    if movimento["gruppo"] and modifica:
        raise ErroreDati("Questo movimento fa parte di un trasferimento: modifica il trasferimento", "collegato")


@router.delete("/api/movimenti/{movimento_id}")
async def elimina_movimento(movimento_id: int, request: Request):
    """Elimina un movimento; per un trasferimento elimina entrambi i lati (e «Annulla» li rimette entrambi)."""
    with apri() as con:
        esistente = trova(con, "movimenti", movimento_id, "Il movimento")
        _solo_movimento_libero(esistente, modifica=False)
        righe = (tutte(con, "SELECT * FROM movimenti WHERE gruppo = ? ORDER BY id", esistente["gruppo"])
                 if esistente["gruppo"] else [esistente])
        for r in righe:
            con.execute("DELETE FROM movimenti WHERE id = ?", (r["id"],))
            tocca_conto(con, r["conto_id"])
    return await fatto(request, annulla=cestino.metti("movimenti", righe), eliminati=len(righe))


def _leggi_trasferimento(con, dati: dict) -> dict:
    da = trova(con, "conti", int(dati.get("da_conto_id") or 0), "Il conto di partenza")
    a = trova(con, "conti", int(dati.get("a_conto_id") or 0), "Il conto di arrivo")
    if da["id"] == a["id"]:
        raise ErroreDati("Scegli due conti diversi")
    return {
        "da": da, "a": a,
        "cent": in_cent(dec(dati.get("importo"), "Importo", positivo=True)),
        "data": data_da(dati.get("data"), "Data").isoformat(),
        "descrizione": testo(dati, "descrizione", "Descrizione"),
    }


def _scrivi_lati(con, gruppo: str, t: dict) -> None:
    for conto, segno in ((t["da"], -1), (t["a"], 1)):
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, gruppo)
                       VALUES (?, ?, ?, 'trasferimento', ?, '', ?, ?)""",
                    (conto["id"], t["data"], segno * t["cent"], t["descrizione"], iso(adesso()), gruppo))
        tocca_conto(con, conto["id"])


@router.post("/api/trasferimenti")
async def crea_trasferimento(request: Request, dati: dict = Body(...)):
    """Spostamento tra due conti propri: un'uscita da uno e un'entrata nell'altro, legate dallo stesso gruppo.
    La liquidità totale non cambia."""
    with apri() as con:
        t = _leggi_trasferimento(con, dati)
        gruppo = secrets.token_hex(8)
        _scrivi_lati(con, gruppo, t)
    return await fatto(request, gruppo=gruppo)


@router.put("/api/trasferimenti/{gruppo}")
async def modifica_trasferimento(gruppo: str, request: Request, dati: dict = Body(...)):
    with apri() as con:
        lati = tutte(con, "SELECT * FROM movimenti WHERE gruppo = ?", gruppo)
        if not lati:
            raise ErroreDati("Il trasferimento non esiste più (forse è stato eliminato)", "non_trovato")
        t = _leggi_trasferimento(con, dati)
        # Le due righe restano le stesse (stesso id): cambia il contenuto. Il lato negativo è la partenza.
        for r in lati:
            conto, segno = (t["da"], -1) if r["importo_cent"] < 0 else (t["a"], 1)
            con.execute("UPDATE movimenti SET conto_id = ?, data = ?, importo_cent = ?, descrizione = ? WHERE id = ?",
                        (conto["id"], t["data"], segno * t["cent"], t["descrizione"], r["id"]))
            tocca_conto(con, r["conto_id"])
            tocca_conto(con, conto["id"])
    return await fatto(request, gruppo=gruppo)
