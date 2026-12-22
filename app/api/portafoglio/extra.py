"""Profilo (paese, settore, nota) degli strumenti."""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from app.db import apri
from app.api.comuni import fatto, testo, trova


router = APIRouter()


@router.put("/api/strumenti/{strumento_id}/profilo")
async def salva_profilo(strumento_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        trova(con, "strumenti", strumento_id, "La posizione")
        con.execute("UPDATE strumenti SET paese = ?, settore = ?, nota_libera = ? WHERE id = ?",
                    (testo(dati, "paese", "Paese", massimo=40), testo(dati, "settore", "Settore", massimo=40),
                     testo(dati, "nota_libera", "Nota", massimo=500), strumento_id))
    return await fatto(request)


@router.post("/api/profili/automatici")
async def profili_automatici(request: Request):
    """Compila paese e settore delle posizioni che non li hanno: società da Yahoo, fondi e cripto dal nome.
    Non tocca mai ciò che hai scritto tu."""
    from app.db import tutte
    from app.fornitori import ErroreFornitore
    from app.portafoglio import profili
    from app.api.comuni import mercato

    yahoo = mercato(request).yahoo
    with apri() as con:
        da_fare = tutte(con, "SELECT * FROM strumenti WHERE paese = '' AND settore = '' AND candidato = 0")
    risolti = 0
    for s in da_fare:
        paese = settore = ""
        if s["classe"] == "azione" and s["fonte"] in ("finnhub", "yahoo") and s["simbolo"]:
            try:
                paese, settore = profili.da_yahoo(*await yahoo.profilo(s["simbolo"]))
            except ErroreFornitore:
                continue                                  # Yahoo non risponde: riprovo alla prossima apertura
        else:
            paese, settore = profili.dal_nome(s["nome"], s["classe"])
        if paese or settore:
            with apri() as con:
                con.execute("UPDATE strumenti SET paese = ?, settore = ? WHERE id = ? AND paese = '' AND settore = ''",
                            (paese, settore, s["id"]))
            risolti += 1
    return await fatto(request, risolti=risolti) if risolti else {"ok": True, "risolti": 0}
