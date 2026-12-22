"""Panoramica, aggiornamenti in tempo reale, storico, rendimento e mese per mese."""
from __future__ import annotations

import asyncio
from datetime import date

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from app.portafoglio import regole, rendimento
from app.db import apri
from app.util import oggi
from app.api.comuni import mercato


router = APIRouter()


@router.get("/api/panoramica")
async def panoramica(request: Request):
    return mercato(request).istantanea()


@router.get("/api/eventi")
async def eventi(request: Request):
    """Flusso continuo: il browser riceve i nuovi prezzi senza ricaricare la pagina."""
    m = mercato(request)

    async def flusso():
        coda = m.abbona()
        try:
            while not m.in_chiusura:
                try:
                    dati = await asyncio.wait_for(coda.get(), timeout=20)
                except asyncio.TimeoutError:
                    yield ": attivo\n\n"
                else:
                    if dati is None:        # l'app si sta chiudendo
                        break
                    yield f"data: {dati}\n\n"
                if await request.is_disconnected():
                    break
        finally:
            m.disabbona(coda)

    return StreamingResponse(flusso(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.post("/api/aggiorna")
async def aggiorna(request: Request):
    return {"ok": True, "avviato": mercato(request).forza()}


@router.get("/api/rendimento")
async def leggi_rendimento(request: Request):
    """Il rendimento di ogni posizione, per la sua scheda. Come prima, niente posizioni se mancano operazioni
    («vuoto») o il prezzo di qualche posizione («parziale»)."""
    m = mercato(request)
    with apri() as con:
        primo = con.execute("SELECT MIN(data) FROM operazioni WHERE tipo <> 'trasferimento'").fetchone()[0]
    if not primo:
        return {"stato": "vuoto"}
    dati = m.istantanea()
    if dati["parziale"]:
        return {"stato": "parziale"}
    prezzi, errore = await m.prezzi_benchmark(date.fromisoformat(primo))
    with apri() as con:
        posizioni = rendimento.per_posizione(con, dati["posizioni"], prezzi, regole.leggi_impostazioni(con), oggi())
    return {"stato": "ok", "posizioni": posizioni,
            "errore_benchmark": None if prezzi else (errore or "Benchmark non disponibile")}

