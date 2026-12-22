"""Annulla delle eliminazioni, esportazione e importazione CSV, copia completa dei dati."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

from fastapi import APIRouter, Body, Request
from fastapi.responses import FileResponse, Response
from starlette.background import BackgroundTask

from app.portafoglio import csv_io
from app.sicurezza import cestino, copie
from app.db import apri
from app.util import ErroreDati, oggi
from app.api.comuni import fatto, mercato, tocca_conto, trova, verifica_coerenza


router = APIRouter()


@router.post("/api/annulla/{chiave}")
async def annulla_eliminazione(chiave: str, request: Request):
    """Rimette una riga eliminata da poco (movimento, operazione, prezzo manuale o promemoria)."""
    with apri() as con:
        try:
            tabella, righe, movimenti = cestino.rimetti(con, chiave)
        except cestino.NonRipristinabile as e:
            raise ErroreDati(str(e), "non_annullabile") from None
        for mov in movimenti:
            tocca_conto(con, mov["conto_id"])
        for riga in righe:
            if tabella == "movimenti":
                tocca_conto(con, riga["conto_id"])
            elif tabella == "operazioni":
                verifica_coerenza(con, trova(con, "strumenti", riga["strumento_id"], "La posizione"))
    cestino.togli(chiave)
    return await fatto(request, tabella=tabella)


@router.get("/api/csv/{nome}")
async def esporta_csv(nome: str):
    with apri() as con:
        contenuto = csv_io.esporta(con, nome)
    # Il BOM iniziale fa aprire correttamente il file a Excel (lettere accentate comprese).
    return Response(("﻿" + contenuto).encode("utf-8"), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="{nome}.csv"'})


@router.post("/api/csv/{nome}/anteprima")
async def anteprima_csv(nome: str, dati: dict = Body(...)):
    with apri() as con:
        return csv_io.anteprima(con, nome, str(dati.get("testo") or ""))


@router.post("/api/csv/{nome}/importa")
async def importa_csv(nome: str, request: Request, dati: dict = Body(...)):
    with apri() as con:
        esito = await csv_io.importa(con, nome, str(dati.get("testo") or ""), str(dati.get("modalita") or ""),
                                     mercato(request))
    return await fatto(request, **esito)


@router.get("/api/backup")
async def copia_di_sicurezza():
    """Scarica una copia coerente del database, anche con l'app in funzione."""
    descrittore, percorso = tempfile.mkstemp(suffix=".db")
    os.close(descrittore)
    copie.scrivi(Path(percorso))
    return FileResponse(percorso, media_type="application/octet-stream",
                        filename=f"patrimonio-{oggi().isoformat()}.db",
                        background=BackgroundTask(os.remove, percorso))
