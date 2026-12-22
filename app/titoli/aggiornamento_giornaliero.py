"""Aggiornamento di ogni giorno delle stime degli analisti (da Yahoo).

Servono alla scheda Controllo quando Yahoo è lento o non risponde (stima salvata). I multipli proposti non si
calcolano più (29/11/2026): nessuna schermata li mostrava. Le vecchie forchette di valore equo (tabella `valore_equo`)
restano nel database com'erano, senza essere ricalcolate. Informazione, non un consiglio di investimento.
"""
from __future__ import annotations

from datetime import date

from app.titoli import stime
from app.fornitori.yahoo import Yahoo


async def aggiorna_tutto(yahoo: Yahoo, oggi: date, apri) -> dict:
    """L'aggiornamento di ogni giorno: le stime degli analisti, salvate e confermate a parte."""
    with apri() as con:
        esito_stime = await stime.aggiorna(con, yahoo, oggi)
    return {"stime": esito_stime}
