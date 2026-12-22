"""Ricerca di titoli e controllo dei prezzi europei prima di un acquisto."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.portafoglio.calcoli import VALUTE
from app.db import apri
from app.fornitori import ErroreFornitore
from app.util import ErroreDati, virgola
from app.api.comuni import mercato, trova


router = APIRouter()


@router.get("/api/ricerca")
async def ricerca(request: Request, q: str = "", tipo: str = "titoli"):
    q = q.strip()
    if len(q) < 2:
        raise ErroreDati("Scrivi almeno due caratteri")
    m = mercato(request)
    esito = await (m.cerca_cripto(q) if tipo == "cripto" else m.cerca_titoli(q))
    esito["trovati"] = len(esito["risultati"])
    return esito


@router.get("/api/strumenti/{strumento_id}/scegli-europea")
async def scegli_europea(request: Request, strumento_id: int):
    """La quotazione europea (in euro) con lo scambio più recente per un titolo USA. Non salva nulla."""
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
    if s["fonte"] != "finnhub":
        raise ErroreDati("La quotazione europea serve solo ai titoli USA con prezzo automatico")
    trovata = await mercato(request).scegli_quotazione_europea(s["nome"], s["sigla"] or s["simbolo"])
    return {"trovata": trovata}


@router.get("/api/quotazione-europea")
async def quotazione_europea(request: Request, simbolo: str = ""):
    """Valuta e prezzo di un titolo europeo su Yahoo, prima di compilare l'acquisto."""
    simbolo = simbolo.strip().upper()
    if not simbolo or len(simbolo) > 30:
        raise ErroreDati("Simbolo mancante")
    try:
        d = await mercato(request).yahoo.dettagli(simbolo)
    except ErroreFornitore as e:
        if e.non_trovato:
            raise ErroreDati(f"Yahoo Finance non ha un prezzo per {simbolo}. "
                             "Puoi inserirlo come strumento con prezzo manuale.", "prezzo_non_disponibile") from e
        raise ErroreDati(f"Non riesco a verificare il prezzo in questo momento ({e}). Riprova tra poco.",
                         "verifica_impossibile") from e
    if d.valuta not in VALUTE:
        raise ErroreDati(f"{simbolo} è quotato in {d.valuta}, una valuta che l'app non gestisce. "
                         "Puoi inserirlo come strumento con prezzo manuale.", "valuta_non_gestita")
    return {"simbolo": simbolo, "valuta": d.valuta, "prezzo": virgola(d.quotazione.prezzo, 6), "borsa": d.borsa}
