"""Server locale: crea l'app, la protezione, e collega le API (cartella api/) e i file statici."""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app import db
from app.portafoglio import storico
from .config import cfg
from app.aggiornamenti.mercato import Mercato
from app.sicurezza.protezione import Protezione
from .util import ErroreDati

from .api.sicurezza import copie_e_accesso
from .api.portafoglio import conti, dati, estratti, extra, movimenti, panoramica, posizioni
from .api.titoli import controllo
from .api.rischio_e_timing import timing
from .api.aggiornamenti import ricerca
from .api import contabilita, interessi, pac, promemoria, ricorrenti, spese


log = logging.getLogger("patrimonio")


@asynccontextmanager
async def ciclo_di_vita(app: FastAPI):
    db.inizializza()
    http = httpx.AsyncClient(timeout=httpx.Timeout(12, connect=6),
                             headers={"User-Agent": "patrimonio-locale/1.0"}, follow_redirects=True)
    mercato = Mercato(http)
    app.state.mercato = mercato
    app.state.ciclo_eventi = asyncio.get_running_loop()
    compiti = [asyncio.create_task(mercato.ciclo()), asyncio.create_task(storico.ricostruisci(mercato)),
              asyncio.create_task(controllo.precarica(app))]
    try:
        yield
    finally:
        for compito in compiti:
            compito.cancel()
        await asyncio.gather(*compiti, return_exceptions=True)
        await http.aclose()


app = FastAPI(title="Patrimonio", lifespan=ciclo_di_vita, docs_url=None, redoc_url=None, openapi_url=None)


def avvisa_chiusura() -> None:
    """Chiamata quando arriva Ctrl+C: chiude i flussi aperti, così l'app si ferma subito e senza errori."""
    m = getattr(app.state, "mercato", None)
    ciclo = getattr(app.state, "ciclo_eventi", None)
    if m and ciclo and not ciclo.is_closed():
        ciclo.call_soon_threadsafe(m.ferma_flussi)


app.add_middleware(Protezione)


@app.exception_handler(ErroreDati)
async def _errore_dati(request: Request, e: ErroreDati):
    return JSONResponse({"errore": str(e), "codice": e.codice}, status_code=422)


@app.exception_handler(Exception)
async def _errore_interno(request: Request, e: Exception):
    log.exception("Errore interno su %s", request.url.path)
    return JSONResponse({"errore": "Errore interno del server. I dettagli sono nella finestra del terminale."},
                        status_code=500)


class Statici(StaticFiles):
    async def get_response(self, path, scope):
        risposta = await super().get_response(path, scope)
        risposta.headers["Cache-Control"] = "no-cache"      # dopo un aggiornamento dell'app niente file vecchi
        return risposta


app.include_router(panoramica.router)
app.include_router(conti.router)
app.include_router(movimenti.router)
app.include_router(ricerca.router)
app.include_router(posizioni.router)
app.include_router(timing.router)
app.include_router(controllo.router)
app.include_router(copie_e_accesso.router)
app.include_router(dati.router)
app.include_router(extra.router)
app.include_router(estratti.router)
app.include_router(contabilita.router)
app.include_router(promemoria.router)
app.include_router(ricorrenti.router)
app.include_router(spese.router)
app.include_router(pac.router)
app.include_router(interessi.router)


app.mount("/", Statici(directory=cfg.cartella_web, html=True), name="web")
