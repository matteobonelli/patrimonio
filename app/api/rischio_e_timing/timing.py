"""Timing: indicatori sulle chiusure storiche dei titoli (solo informazione, nessun consiglio)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from app.rischio_e_timing import grafico

from app.db import apri
from app.util import ErroreDati, oggi
from app.api.comuni import mercato, trova


router = APIRouter()


@router.get("/api/strumenti/{strumento_id}/grafico")
async def grafico_prezzo(strumento_id: int, request: Request, giorni: int = grafico.PERIODO_PREDEFINITO):
    """Chiusure, medie a 50 e 200 giorni e livelli (carico, stop, trailing, target) di una posizione per il grafico.
    Lo storico si scarica al massimo una volta al giorno, come per il Timing."""
    if giorni not in grafico.PERIODI_AMMESSI:
        raise ErroreDati("Periodo non valido: scegli 90, 180, 365 o 730 giorni")
    m = mercato(request)
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
    await m.archivio_timing.aggiorna(m, [s])
    dati = m.istantanea()
    p = next((x for x in dati["posizioni"] if x["id"] == strumento_id), None)
    if p is None:
        raise ErroreDati("La posizione non esiste più (forse è stata eliminata)", "non_trovato")
    with apri() as con:
        return grafico.riepilogo(con, p, oggi(), giorni, m.archivio_timing.errore(strumento_id))

