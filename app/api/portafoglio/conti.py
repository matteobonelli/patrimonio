"""Conti correnti, contanti e saldi."""
from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Body, Request

from app.portafoglio.calcoli import TIPI_CONTO
from app.db import apri
from app.util import adesso, data_da, dec, ErroreDati, in_cent, iso, oggi, testo_dec, ZERO
from app.api.comuni import fatto, inserisci_movimento, scelta, testo, tocca_conto, trova


router = APIRouter()


def _leggi_tassi(dati: dict) -> dict:
    """Tasso annuo, eventuale cambio di tasso programmato e soglia di giacenza media per il bollo."""
    def percentuale(campo, etichetta):
        n = dec(dati.get(campo), etichetta, obbligatorio=False, non_negativo=True)
        if n is not None and n > 100:
            raise ErroreDati(f"{etichetta}: non può superare il 100%")
        return testo_dec(n) if n is not None else ""

    tasso = percentuale("tasso", "Tasso annuo")
    tasso_nuovo = percentuale("tasso_nuovo", "Nuovo tasso")
    tasso_dal = ""
    if tasso_nuovo:
        tasso_dal = data_da(dati.get("tasso_dal"), "Nuovo tasso dal", futuro=True).isoformat()
    soglia = dec(dati.get("soglia_bollo"), "Soglia per il bollo", obbligatorio=False, non_negativo=True)
    return {"tasso": tasso, "tasso_nuovo": tasso_nuovo, "tasso_dal": tasso_dal,
            "soglia_bollo_cent": in_cent(soglia) if soglia is not None else None}


def _leggi_interessi(dati: dict) -> dict:
    """Campi degli interessi (dati versione 34), solo quelli inviati: un'interfaccia vecchia non li tocca."""
    campi = {}
    if "tasso_fino_al" in dati:
        campi["tasso_fino_al"] = data_da(dati["tasso_fino_al"], "Tasso garantito fino al", futuro=True).isoformat()             if dati["tasso_fino_al"] else ""
    if "interessi_giorno" in dati:
        giorno = dati["interessi_giorno"]
        if giorno in (None, ""):
            campi["interessi_giorno"] = None
        else:
            try:
                giorno = int(giorno)
            except (TypeError, ValueError):
                raise ErroreDati("Giorno dell'accredito: scrivi un numero da 1 a 31") from None
            if not 1 <= giorno <= 31:
                raise ErroreDati("Giorno dell'accredito: scrivi un numero da 1 a 31")
            campi["interessi_giorno"] = giorno
    if "interessi_netti" in dati:
        campi["interessi_netti"] = 1 if dati["interessi_netti"] else 0
    return campi


def _salva_interessi(con, conto_id: int, campi: dict) -> None:
    for nome, valore in campi.items():           # nomi fissi da _leggi_interessi
        con.execute(f"UPDATE conti SET {nome} = ? WHERE id = ?", (valore, conto_id))


@router.post("/api/conti")
async def crea_conto(request: Request, dati: dict = Body(...)):
    nome = testo(dati, "nome", "Nome", obbligatorio=True, massimo=80)
    tipo = scelta(dati, "tipo", "Tipo", TIPI_CONTO)
    saldo = dec(dati.get("saldo"), "Saldo", obbligatorio=False) or ZERO
    t = _leggi_tassi(dati)
    interessi = _leggi_interessi(dati)
    with apri() as con:
        try:
            conto_id = con.execute(
                """INSERT INTO conti (nome, tipo, creato_il, saldo_aggiornato_il, tasso, tasso_nuovo, tasso_dal, soglia_bollo_cent)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (nome, tipo, iso(adesso()), iso(adesso()), t["tasso"], t["tasso_nuovo"], t["tasso_dal"],
                 t["soglia_bollo_cent"])).lastrowid
        except sqlite3.IntegrityError:
            raise ErroreDati("Esiste già un conto con questo nome") from None
        _salva_interessi(con, conto_id, interessi)
        if saldo != 0:
            inserisci_movimento(con, conto_id, oggi().isoformat(), in_cent(saldo), "saldo_iniziale", "Saldo iniziale")
    return await fatto(request, id=conto_id)


@router.put("/api/conti/{conto_id}")
async def modifica_conto(conto_id: int, request: Request, dati: dict = Body(...)):
    nome = testo(dati, "nome", "Nome", obbligatorio=True, massimo=80)
    tipo = scelta(dati, "tipo", "Tipo", TIPI_CONTO)
    t = _leggi_tassi(dati)
    interessi = _leggi_interessi(dati)
    with apri() as con:
        trova(con, "conti", conto_id, "Il conto")
        try:
            con.execute("""UPDATE conti SET nome = ?, tipo = ?, tasso = ?, tasso_nuovo = ?, tasso_dal = ?,
                                  soglia_bollo_cent = ? WHERE id = ?""",
                        (nome, tipo, t["tasso"], t["tasso_nuovo"], t["tasso_dal"], t["soglia_bollo_cent"], conto_id))
        except sqlite3.IntegrityError:
            raise ErroreDati("Esiste già un conto con questo nome") from None
        _salva_interessi(con, conto_id, interessi)
    return await fatto(request)


@router.delete("/api/conti/{conto_id}")
async def elimina_conto(conto_id: int, request: Request):
    with apri() as con:
        trova(con, "conti", conto_id, "Il conto")
        con.execute("DELETE FROM conti WHERE id = ?", (conto_id,))
    return await fatto(request)


@router.post("/api/conti/{conto_id}/saldo")
async def aggiorna_saldo(conto_id: int, request: Request, dati: dict = Body(...)):
    """Aggiornamento rapido: la differenza diventa un movimento di tipo «rettifica»."""
    nuovo = in_cent(dec(dati.get("saldo"), "Nuovo saldo"))
    with apri() as con:
        trova(con, "conti", conto_id, "Il conto")
        attuale = con.execute("SELECT COALESCE(SUM(importo_cent), 0) FROM movimenti WHERE conto_id = ?",
                              (conto_id,)).fetchone()[0]
        differenza = nuovo - attuale
        if differenza:
            inserisci_movimento(con, conto_id, oggi().isoformat(), differenza, "rettifica", "Aggiornamento saldo")
        tocca_conto(con, conto_id)
    return await fatto(request, differenza=differenza / 100)
