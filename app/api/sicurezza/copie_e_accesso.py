"""Copie di sicurezza, ripristino, password e accesso dal telefono."""
from __future__ import annotations

import base64
import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Body, Request
from fastapi.responses import JSONResponse

from app import db
from app.sicurezza import accesso, cestino, copie
from app.config import cfg
from app.db import apri
from app.sicurezza.protezione import cookie_accesso, dal_computer
from app.util import ErroreDati
from app.api.comuni import fatto, solo_dal_computer


router = APIRouter()


MASSIMO_FILE_RIPRISTINO = 60 * 1024 * 1024


def _copia_scelta(dati: dict) -> tuple[Path, bool]:
    """La copia da ripristinare: una di `dati/copie` (per nome) o un file caricato (base64).
    Restituisce il percorso e se è un file provvisorio da cancellare."""
    if dati.get("nome"):
        try:
            return copie.percorso_di(str(dati["nome"])), False
        except ValueError as e:
            raise ErroreDati(str(e)) from None
    try:
        contenuto = base64.b64decode(str(dati.get("contenuto") or ""), validate=True)
    except ValueError:
        raise ErroreDati("Il file non è stato caricato correttamente") from None
    if not contenuto:
        raise ErroreDati("Scegli una copia dell'elenco o un file .db")
    if len(contenuto) > MASSIMO_FILE_RIPRISTINO:
        raise ErroreDati("Il file è troppo grande per essere una copia di questa app")
    descrittore, percorso = tempfile.mkstemp(suffix=".db")
    with os.fdopen(descrittore, "wb") as f:
        f.write(contenuto)
    return Path(percorso), True


@router.get("/api/copie")
async def elenco_copie():
    return {"copie": copie.elenco()}


@router.put("/api/copia-esterna")
async def copia_esterna(request: Request, dati: dict = Body(...)):
    """Sceglie (o toglie, con `rimuovi`) la cartella fuori dai dati dove copiare ogni giorno il database."""
    solo_dal_computer(request)
    with apri() as con:
        if dati.get("rimuovi"):
            copie.togli_esterna(con)
        else:
            try:
                copie.imposta_esterna(con, str(dati.get("cartella") or ""))
            except ValueError as e:
                raise ErroreDati(str(e)) from None
    return await fatto(request)


@router.post("/api/copia-esterna/prova")
async def prova_copia_esterna(request: Request):
    """Apre in sola lettura l'ultima copia esterna e controlla che si possa ripristinare (non cambia i dati)."""
    solo_dal_computer(request)
    with apri() as con:
        try:
            return copie.prova_esterna(con, len(db.MIGRAZIONI))
        except ValueError as e:
            raise ErroreDati(str(e)) from None


@router.post("/api/ripristino/anteprima")
async def anteprima_ripristino(request: Request, dati: dict = Body(...)):
    """Che cosa c'è nella copia scelta, accanto a quello che c'è ora (non cambia nulla)."""
    solo_dal_computer(request)
    percorso, provvisorio = _copia_scelta(dati)
    try:
        try:
            copia = copie.controlla(percorso, len(db.MIGRAZIONI))
        except ValueError as e:
            raise ErroreDati(str(e)) from None
        return {"copia": copia, "attuale": copie.controlla(cfg.percorso_db, len(db.MIGRAZIONI))}
    finally:
        if provvisorio:
            percorso.unlink(missing_ok=True)


@router.post("/api/ripristino")
async def ripristina(request: Request, dati: dict = Body(...)):
    """Sostituisce i dati con quelli di una copia. Prima salva lo stato attuale come copia «prima del ripristino»."""
    solo_dal_computer(request)
    if not dati.get("conferma"):
        raise ErroreDati("Serve la conferma del ripristino")
    percorso, provvisorio = _copia_scelta(dati)
    try:
        try:
            copie.controlla(percorso, len(db.MIGRAZIONI))
        except ValueError as e:
            raise ErroreDati(str(e)) from None
        salvataggio = copie.ripristina(percorso)
        db.inizializza()            # se la copia è di uno schema più vecchio la porta all'ultimo (con la sua copia)
    finally:
        if provvisorio:
            percorso.unlink(missing_ok=True)
    cestino.svuota()
    return await fatto(request, salvataggio=salvataggio.name)


@router.get("/api/accesso")
async def stato_accesso(request: Request):
    """Serve alla pagina per sapere se deve chiedere la password (senza averne bisogno per saperlo)."""
    with apri() as con:
        richiesta = accesso.impostata(con) and not dal_computer(request.scope)
        valida = accesso.cookie_valido(con, cookie_accesso(dict(request.headers)))
    return {"richiesta": richiesta, "autenticato": valida, "dal_computer": dal_computer(request.scope)}


@router.post("/api/accesso")
async def entra(request: Request, dati: dict = Body(...)):
    indirizzo = (request.client.host if request.client else "?")
    with apri() as con:
        cookie = accesso.verifica(con, str(dati.get("password") or ""), indirizzo)
    risposta = JSONResponse({"ok": True})
    risposta.set_cookie(accesso.NOME_COOKIE, cookie, max_age=accesso.DURATA_COOKIE, httponly=True,
                        samesite="strict", path="/")
    return risposta


@router.post("/api/esci")
async def esci():
    risposta = JSONResponse({"ok": True})
    risposta.delete_cookie(accesso.NOME_COOKIE, path="/")
    return risposta


@router.put("/api/password")
async def cambia_password(request: Request, dati: dict = Body(...)):
    """Imposta, cambia o toglie la password dell'accesso da telefono. Solo dal computer dell'app."""
    if not dal_computer(request.scope):
        raise ErroreDati("La password si cambia solo dal computer su cui gira l'app", "solo_computer")
    with apri() as con:
        if dati.get("rimuovi"):
            accesso.rimuovi(con)
        else:
            accesso.imposta(con, str(dati.get("password") or ""), str(dati.get("conferma") or ""))
    accesso.azzera_tentativi()
    return await fatto(request)
