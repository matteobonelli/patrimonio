"""Importazione degli estratti conto di Broker Demo e BancaDemo (anteprima e importazione)."""
from __future__ import annotations

import base64
import binascii
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Body, Request

from app.contabilita import chiusura
from app.portafoglio import cartella_estratti, estratti
from app.sicurezza import copie
from app.db import apri, tutte
from app.util import dec, ErroreDati, oggi
from app.api.comuni import fatto, mercato, solo_dal_computer, verifica_coerenza


router = APIRouter()


def _contenuto(dati: dict) -> bytes:
    try:
        grezzo = base64.b64decode(str(dati.get("contenuto") or ""), validate=True)
    except (binascii.Error, ValueError):
        raise ErroreDati("Il file non è arrivato bene: riprova a sceglierlo") from None
    if not grezzo or len(grezzo) > 5_000_000:
        raise ErroreDati("Il file è vuoto o troppo grande")
    return grezzo


def _piano(con, dati: dict) -> dict:
    grezzo = _contenuto(dati)
    conto_id = int(dati["conto_id"]) if dati.get("conto_id") not in (None, "") else None
    saldo = dec(dati.get("saldo_reale"), "Saldo reale", obbligatorio=False) if dati.get("saldo_reale") not in (None, "") else None
    return estratti.piano_da_contenuto(con, grezzo, conto_id, saldo)


@router.post("/api/estratti/anteprima")
async def anteprima(dati: dict = Body(...)):
    """Che cosa cambierebbe importando l'estratto (non modifica nulla)."""
    with apri() as con:
        piano = _piano(con, dati)
        esito = estratti.descrivi(piano)
        esito["conto_suggerito"] = piano["conto_suggerito"]
        return esito


@router.post("/api/estratti/importa")
async def importa(request: Request, dati: dict = Body(...)):
    """Importa l'estratto. Prima salva una copia dei dati («prima dell'importazione»)."""
    if not dati.get("conferma"):
        raise ErroreDati("Serve la conferma dell'importazione")
    with apri() as con:
        piano = _piano(con, dati)
    if any("non importo" in p.lower() for p in piano["problemi"]) or piano["problemi"] and piano["saldo"] is None:
        raise ErroreDati("L'estratto ha problemi da risolvere prima: " + " ".join(piano["problemi"]))
    m = mercato(request)
    cambi: dict[tuple[str, str], Decimal] = {}
    for o in piano["operazioni_nuove"]:
        if o["valuta_strumento"] != "EUR" and (o["valuta_strumento"], o["data"]) not in cambi:
            cambi[(o["valuta_strumento"], o["data"])] = await m.cambio_del_giorno(o["valuta_strumento"], date.fromisoformat(o["data"]))
    copia = copie.prima_dell_importazione()
    with apri() as con:
        contatori = estratti.applica(con, piano, cambi)
        chiusura.annota_estratto(con, piano.get("conto_id"), oggi())     # per la chiusura del mese
        for s in tutte(con, "SELECT * FROM strumenti"):         # una vendita non può superare ciò che si possiede
            verifica_coerenza(con, s)
        saldo = piano.get("saldo")
    return await fatto(request, copia=copia.name, scritto=contatori, saldo=saldo)


# ------------------------------------------------------------ cartella degli estratti (dal 2/12/2026)

@router.get("/api/estratti/cartella")
async def estratti_trovati():
    """Gli estratti scaricati di recente nella cartella scelta che porterebbero qualcosa di nuovo (non modifica nulla)."""
    with apri() as con:
        return cartella_estratti.trovati(con)


@router.put("/api/estratti/cartella")
async def scegli_cartella(request: Request, dati: dict = Body(...)):
    """Sceglie la cartella da guardare (vuota = non guardare nessuna cartella)."""
    solo_dal_computer(request)
    with apri() as con:
        cartella_estratti.imposta(con, str(dati.get("cartella") or ""))
        return cartella_estratti.trovati(con)


@router.post("/api/estratti/cartella/file")
async def file_della_cartella(dati: dict = Body(...)):
    """Il contenuto di un estratto della cartella, da mandare all'anteprima come quello scelto a mano."""
    with apri() as con:
        grezzo = cartella_estratti.contenuto(con, str(dati.get("nome") or ""))
    return {"nome": dati.get("nome"), "contenuto": base64.b64encode(grezzo).decode()}


@router.post("/api/estratti/cartella/ignora")
async def ignora_file(dati: dict = Body(...)):
    """Non proporre più questo file (torna se il file cambia)."""
    with apri() as con:
        cartella_estratti.ignora(con, str(dati.get("nome") or ""))
        return cartella_estratti.trovati(con)
