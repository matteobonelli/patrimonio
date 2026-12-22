"""Movimenti che si ripetono ogni mese (dati versione 33), per esempio il bonifico del PAC da BancaDemo a Broker Demo.

Non si registrano da soli, perché la banca non li esegue sempre lo stesso giorno (un 28 di sabato passa al lunedì):
dalla data `prossima` compaiono nella carta «Da fare» con «Registra», che crea il trasferimento (o l'entrata o
l'uscita) con data e importo confermati dall'utente, e «Salta». Tutte e due spostano la scadenza al mese dopo.
"""
from __future__ import annotations

import calendar
import secrets
from datetime import date

from fastapi import APIRouter, Body, Request

from app.db import apri, tutte
from app.util import ErroreDati, adesso, data_da, dec, in_cent, iso, oggi, testo_dec
from app.api.comuni import fatto, inserisci_movimento, scelta, testo, tocca_conto, trova

router = APIRouter()
TIPI = ("trasferimento", "entrata", "uscita")


def nel_mese_dopo(giorno: date, giorno_del_mese: int) -> date:
    """Il mese dopo `giorno`, nel giorno `giorno_del_mese` (o l'ultimo del mese, se è più corto: il 31 resta fine mese)."""
    anno, mese = (giorno.year + 1, 1) if giorno.month == 12 else (giorno.year, giorno.month + 1)
    return date(anno, mese, min(giorno_del_mese, calendar.monthrange(anno, mese)[1]))


def _pubblico(r: dict, oggi_: date) -> dict:
    from app.api.promemoria import stato
    prossima = date.fromisoformat(r["prossima"][:10])
    return {"id": r["id"], "tipo": r["tipo"], "conto_id": r["conto_id"], "conto": r["conto"],
            "a_conto_id": r["a_conto_id"], "a_conto": r["a_conto"], "importo": float(r["importo"]),
            "descrizione": r["descrizione"], "giorno": r["giorno"], "prossima": prossima.isoformat(),
            "stato": stato(prossima, oggi_)}


def elenco(con, oggi_: date) -> list[dict]:
    """Tutti i movimenti che si ripetono, in ordine di prossima scadenza, con i nomi dei conti."""
    return [_pubblico(r, oggi_) for r in tutte(con, """
        SELECT r.*, c.nome AS conto, a.nome AS a_conto FROM ricorrenti r
        JOIN conti c ON c.id = r.conto_id LEFT JOIN conti a ON a.id = r.a_conto_id
        ORDER BY r.prossima, r.id""")]


def _campi(con, dati: dict) -> dict:
    tipo = scelta(dati, "tipo", "Tipo", TIPI)
    conto = trova(con, "conti", int(dati.get("conto_id") or 0), "Il conto")
    a_conto_id = None
    if tipo == "trasferimento":
        a_conto_id = trova(con, "conti", int(dati.get("a_conto_id") or 0), "Il conto di arrivo")["id"]
        if a_conto_id == conto["id"]:
            raise ErroreDati("Scegli due conti diversi")
    prossima = data_da(dati.get("prossima"), "Prossima volta", futuro=True)
    return {"tipo": tipo, "conto_id": conto["id"], "a_conto_id": a_conto_id,
            "importo": testo_dec(dec(dati.get("importo"), "Importo", positivo=True)),
            "descrizione": testo(dati, "descrizione", "Descrizione", obbligatorio=True, massimo=120),
            "giorno": prossima.day, "prossima": prossima.isoformat()}


@router.get("/api/v2/ricorrenti")
async def leggi_ricorrenti():
    with apri() as con:
        return {"oggi": oggi().isoformat(), "ricorrenti": elenco(con, oggi())}


@router.post("/api/v2/ricorrenti")
async def aggiungi_ricorrente(request: Request, dati: dict = Body(...)):
    with apri() as con:
        c = _campi(con, dati)
        ident = con.execute("""INSERT INTO ricorrenti (tipo, conto_id, a_conto_id, importo, descrizione, giorno, prossima,
                                                       creato_il) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                            (c["tipo"], c["conto_id"], c["a_conto_id"], c["importo"], c["descrizione"], c["giorno"],
                             c["prossima"], iso(adesso()))).lastrowid
    return await fatto(request, id=ident)


@router.put("/api/v2/ricorrenti/{ricorrente_id}")
async def modifica_ricorrente(ricorrente_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        trova(con, "ricorrenti", ricorrente_id, "Il movimento che si ripete")
        c = _campi(con, dati)
        con.execute("""UPDATE ricorrenti SET tipo = ?, conto_id = ?, a_conto_id = ?, importo = ?, descrizione = ?,
                       giorno = ?, prossima = ? WHERE id = ?""",
                    (c["tipo"], c["conto_id"], c["a_conto_id"], c["importo"], c["descrizione"], c["giorno"],
                     c["prossima"], ricorrente_id))
    return await fatto(request)


@router.delete("/api/v2/ricorrenti/{ricorrente_id}")
async def elimina_ricorrente(ricorrente_id: int, request: Request):
    """Toglie solo la ripetizione: i movimenti già registrati restano nei conti."""
    with apri() as con:
        trova(con, "ricorrenti", ricorrente_id, "Il movimento che si ripete")
        con.execute("DELETE FROM ricorrenti WHERE id = ?", (ricorrente_id,))
    return await fatto(request)


def _avanza(con, r: dict) -> str:
    nuova = nel_mese_dopo(date.fromisoformat(r["prossima"][:10]), r["giorno"]).isoformat()
    con.execute("UPDATE ricorrenti SET prossima = ? WHERE id = ?", (nuova, r["id"]))
    return nuova


@router.post("/api/v2/ricorrenti/{ricorrente_id}/registra")
async def registra(ricorrente_id: int, request: Request, dati: dict = Body(...)):
    """Registra la scadenza con la data e l'importo confermati (di solito quelli proposti) e passa al mese dopo.
    Un trasferimento crea i due lati legati dallo stesso gruppo, come «Trasferimento» in Movimenti."""
    giorno = data_da(dati.get("data"), "Data").isoformat()
    with apri() as con:
        r = trova(con, "ricorrenti", ricorrente_id, "Il movimento che si ripete")
        cent = in_cent(dec(dati.get("importo") or r["importo"], "Importo", positivo=True))
        descrizione = r["descrizione"]
        if r["tipo"] == "trasferimento":
            gruppo = secrets.token_hex(8)
            for conto_id, segno in ((r["conto_id"], -1), (r["a_conto_id"], 1)):
                trova(con, "conti", conto_id, "Il conto")
                con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                                      gruppo) VALUES (?, ?, ?, 'trasferimento', ?, '', ?, ?)""",
                            (conto_id, giorno, segno * cent, descrizione, iso(adesso()), gruppo))
                tocca_conto(con, conto_id)
        else:
            inserisci_movimento(con, r["conto_id"], giorno, cent if r["tipo"] == "entrata" else -cent, r["tipo"],
                                descrizione)
            tocca_conto(con, r["conto_id"])
        prossima = _avanza(con, r)
    return await fatto(request, prossima=prossima)


@router.post("/api/v2/ricorrenti/{ricorrente_id}/salta")
async def salta(ricorrente_id: int, request: Request):
    """Questo mese non c'è stato: nessun movimento, la scadenza passa al mese dopo."""
    with apri() as con:
        prossima = _avanza(con, trova(con, "ricorrenti", ricorrente_id, "Il movimento che si ripete"))
    return await fatto(request, prossima=prossima)
