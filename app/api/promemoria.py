"""Promemoria con data e PAC del mese (carta «Da fare» della Dashboard).

I promemoria stanno nella tabella `promemoria` (già nel database): compaiono dal giorno indicato finché non sono
segnati come fatti; con `ripeti` (mensile, trimestrale, annuale) «Fatto» li sposta alla scadenza successiva.
Il PAC del mese non è salvato: si calcola confrontando gli acquisti del mese con il PAC salvato per il perimetro.
"""
from __future__ import annotations

import calendar
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Body, Request

from app.contabilita import motore, struttura
from app.db import apri, tutte, una
from app.util import D, ZERO, ErroreDati, adesso, data_da, iso, oggi
from app.api import ricorrenti
from app.api.comuni import fatto, testo, trova

router = APIRouter()
RIPETI = {"": 0, "mensile": 1, "trimestrale": 3, "annuale": 12}
PREAVVISO_GIORNI = 7
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre")


def piu_mesi(giorno: date, mesi: int) -> date:
    """Stesso giorno `mesi` mesi dopo; se quel mese è più corto, l'ultimo giorno del mese."""
    indice = giorno.month - 1 + mesi
    anno, mese = giorno.year + indice // 12, indice % 12 + 1
    return date(anno, mese, min(giorno.day, calendar.monthrange(anno, mese)[1]))


def prossima_scadenza(giorno: date, ripeti: str, oggi_: date) -> date:
    """La prima scadenza successiva a `giorno` che cade dopo oggi (un promemoria in ritardo non si ripete a raffica)."""
    passo, volte = RIPETI[ripeti], 1
    nuova = piu_mesi(giorno, passo)
    while nuova <= oggi_:
        volte += 1
        nuova = piu_mesi(giorno, passo * volte)     # sempre dal giorno di partenza: il 31 resta fine mese
    return nuova


def stato(giorno: date, oggi_: date) -> str:
    if giorno <= oggi_:
        return "scaduto"
    return "vicino" if giorno <= oggi_ + timedelta(days=PREAVVISO_GIORNI) else "futuro"


def pac_del_mese(con, p: struttura.Perimetro, oggi_: date) -> dict | None:
    """PAC salvato per il perimetro contro gli acquisti del mese nei suoi comparti (None se non c'è un PAC)."""
    r = una(con, "SELECT importo FROM pac_mensili WHERE aggregazione_id = ?", p.aggregazione_id)
    pac = D(r["importo"]) if r else ZERO
    if pac <= 0:
        return None
    archivio = motore.Archivio(con)
    inizio = oggi_.replace(day=1).isoformat()
    registrato = sum((archivio.totale_eur(o) for o in archivio.operazioni
                      if o["tipo"] == "acquisto" and o["comparto_id"] in p.comparti
                      and inizio <= o["data"][:10] <= oggi_.isoformat()), ZERO)
    mancante = max(pac - registrato, ZERO)
    return {"mese": f"{MESI[oggi_.month - 1]} {oggi_.year}", "importo": float(pac),
            "registrato": float(round(registrato, 2)), "mancante": float(round(mancante, 2)), "fatto": mancante == 0}


def _pubblico(r: dict, oggi_: date) -> dict:
    giorno = date.fromisoformat(r["data"][:10])
    return {"id": r["id"], "data": giorno.isoformat(), "titolo": r["titolo"], "testo": r["testo"],
            "ripeti": r["ripeti"], "stato": stato(giorno, oggi_)}


def spese_vicine(con, oggi_: date) -> list[dict]:
    """Per «Da fare»: spese previste scadute o entro 30 giorni (dati v35)."""
    from app.contabilita import spese
    return spese.vicine(con, oggi_)


def _interessi(con, oggi_: date) -> dict:
    """Per «Da fare»: interessi arrivati e non registrati, tassi garantiti che stanno per finire (dati v34)."""
    from app.contabilita import interessi
    r = interessi.riepilogo(con, oggi_)
    return {"da_registrare": r["da_registrare"], "avvisi_tasso": r["avvisi_tasso"]}


@router.get("/api/v2/promemoria")
async def leggi_promemoria(perimetro: str = "tutto"):
    """Promemoria non fatti (in ordine di data), PAC del mese del perimetro e movimenti che si ripetono."""
    oggi_ = oggi()
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        elenco = [_pubblico(r, oggi_) for r in
                  tutte(con, "SELECT * FROM promemoria WHERE fatto_il IS NULL ORDER BY data, id")]
        return {"oggi": oggi_.isoformat(), "preavviso_giorni": PREAVVISO_GIORNI, "perimetro": p.nome,
                "pac": pac_del_mese(con, p, oggi_), "promemoria": elenco,
                "ricorrenti": ricorrenti.elenco(con, oggi_), "interessi": _interessi(con, oggi_),
                "spese_previste": spese_vicine(con, oggi_)}


def _campi(dati: dict) -> tuple[str, str, str, str]:
    giorno = data_da(dati.get("data"), "Data", futuro=True).isoformat()
    ripeti = str(dati.get("ripeti") or "").strip()
    if ripeti not in RIPETI:
        raise ErroreDati("Ripeti: scegli mai, ogni mese, ogni trimestre oppure ogni anno")
    return (giorno, testo(dati, "titolo", "Titolo", obbligatorio=True, massimo=120),
            testo(dati, "testo", "Nota", massimo=500), ripeti)


@router.post("/api/v2/promemoria")
async def aggiungi_promemoria(request: Request, dati: dict = Body(...)):
    giorno, titolo, nota, ripeti = _campi(dati)
    with apri() as con:
        ident = con.execute("""INSERT INTO promemoria (data, titolo, testo, ripeti, fatto_il, creato_il)
                               VALUES (?, ?, ?, ?, NULL, ?)""", (giorno, titolo, nota, ripeti, iso(adesso()))).lastrowid
    return await fatto(request, id=ident)


@router.put("/api/v2/promemoria/{promemoria_id}")
async def modifica_promemoria(promemoria_id: int, request: Request, dati: dict = Body(...)):
    giorno, titolo, nota, ripeti = _campi(dati)
    with apri() as con:
        trova(con, "promemoria", promemoria_id, "Il promemoria")
        con.execute("UPDATE promemoria SET data = ?, titolo = ?, testo = ?, ripeti = ? WHERE id = ?",
                    (giorno, titolo, nota, ripeti, promemoria_id))
    return await fatto(request)


@router.post("/api/v2/promemoria/{promemoria_id}/fatto")
async def segna_fatto(promemoria_id: int, request: Request):
    """Una volta sola: resta nel database come fatto. Con ripetizione: passa alla prossima scadenza dopo oggi."""
    with apri() as con:
        r = trova(con, "promemoria", promemoria_id, "Il promemoria")
        if r["fatto_il"]:
            raise ErroreDati("Il promemoria è già segnato come fatto")
        if RIPETI.get(r["ripeti"] or ""):
            nuova = prossima_scadenza(date.fromisoformat(r["data"][:10]), r["ripeti"], oggi())
            con.execute("UPDATE promemoria SET data = ? WHERE id = ?", (nuova.isoformat(), promemoria_id))
            return await fatto(request, prossima=nuova.isoformat())
        con.execute("UPDATE promemoria SET fatto_il = ? WHERE id = ?", (iso(adesso()), promemoria_id))
    return await fatto(request, prossima=None)


@router.delete("/api/v2/promemoria/{promemoria_id}")
async def elimina_promemoria(promemoria_id: int, request: Request):
    with apri() as con:
        trova(con, "promemoria", promemoria_id, "Il promemoria")
        con.execute("DELETE FROM promemoria WHERE id = ?", (promemoria_id,))
    return await fatto(request)
