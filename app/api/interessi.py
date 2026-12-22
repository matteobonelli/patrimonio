"""Interessi dei conti (dati versione 34): GET /api/v2/interessi (attesi contro incassati, maturati nel mese, da
registrare, avvisi sul tasso garantito) e POST /api/v2/interessi/registra (entrata classificata come interessi)."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from app.contabilita import interessi
from app.db import apri
from app.util import ErroreDati, data_da, dec, in_cent, iso, adesso, oggi
from app.api.comuni import fatto, testo, tocca_conto, trova

router = APIRouter()


@router.get("/api/v2/interessi")
async def leggi_interessi():
    with apri() as con:
        return interessi.riepilogo(con, oggi())


@router.post("/api/v2/interessi/registra")
async def registra_interessi(request: Request, dati: dict = Body(...)):
    giorno = data_da(dati.get("data"), "Data").isoformat()
    importo = dec(dati.get("importo"), "Importo", positivo=True)
    descrizione = testo(dati, "descrizione", "Descrizione", massimo=80) or "Interessi"
    with apri() as con:
        conto = trova(con, "conti", int(dati.get("conto_id") or 0), "Il conto")
        cent = in_cent(importo)
        if cent <= 0:
            raise ErroreDati("Importo: deve essere almeno 0,01 €")
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, natura)
                       VALUES (?, ?, ?, 'entrata', ?, '', ?, 'interessi')""",
                    (conto["id"], giorno, cent, descrizione, iso(adesso())))
        tocca_conto(con, conto["id"])
    return await fatto(request)
