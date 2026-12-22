"""Archivio delle chiusure storiche dei titoli posseduti: scarica una cronologia lunga (circa 2 anni), la rinnova
al massimo una volta al giorno e la salva nella tabella `chiusure`. Serve al grafico del prezzo, ai massimi dopo
l'acquisto.
"""
from __future__ import annotations

import asyncio
import logging
import time
from datetime import date, timedelta
from decimal import Decimal

from app.db import apri, tutte
from app.fornitori import ErroreFornitore
from app.fornitori.coingecko import GIORNI_STORICO
from app.util import oggi, testo_dec

log = logging.getLogger("patrimonio")

GIORNI_DA_SCARICARE = 800            # un po' più di 2 anni: bastano per la media a 200 giorni e i 52 settimane
PAUSA_DOPO_ERRORE = 30 * 60          # secondi prima di riprovare un titolo che ha dato errore
PAUSA_FORZATO = 60                   # «forza» al massimo una volta al minuto

# --------------------------------------------------------------------- scaricamento

async def _scarica_chiusure(m, s: dict, dal: date, al: date) -> dict[str, Decimal]:
    fonte = s["fonte"]
    if fonte == "finnhub":
        if not m.twelvedata.attivo:
            raise ErroreFornitore("serve la chiave Twelve Data per i prezzi storici")
        return await m.twelvedata.chiusure(s["simbolo"], dal, al)
    if fonte == "yahoo":
        if not m.yahoo.attivo:
            raise ErroreFornitore("Yahoo Finance è disattivato nel file .env")
        return await m.yahoo.chiusure(s["simbolo"], dal, al)
    if fonte == "kraken":
        return await m.kraken.chiusure(s["simbolo"], dal)
    if fonte == "coingecko":
        return await m.coingecko.chiusure(s["simbolo"], min((oggi() - dal).days + 1, GIORNI_STORICO))
    raise ErroreFornitore("prezzo manuale: nessuno storico")


def da_rinnovare(con) -> list[dict]:
    """I titoli con fonte automatica che si possiedono o si sono posseduti (almeno un'operazione): le loro chiusure
    servono alla serie giornaliera della Dashboard (rendimenti, allocazione storica). Senza, quei giorni sono «stimati»."""
    return tutte(con, """SELECT * FROM strumenti
                         WHERE candidato = 0 AND fonte != 'manuale' AND COALESCE(simbolo, '') != ''
                           AND id IN (SELECT strumento_id FROM operazioni)
                         ORDER BY id""")


class Archivio:
    """Tiene il conto di quando ogni titolo è stato scaricato (in memoria) e scarica solo se serve."""

    def __init__(self) -> None:
        self._giorno: dict[int, date] = {}
        self._errori: dict[int, tuple[float, str]] = {}
        self._blocchi: dict[int, asyncio.Lock] = {}        # uno per titolo: chi vuole un altro titolo non aspetta
        self._ultimo_forzato = -PAUSA_FORZATO

    def errore(self, ident: int) -> str:
        e = self._errori.get(ident)
        return e[1] if e else ""

    async def aggiorna(self, m, strumenti: list[dict], forzato: bool = False) -> None:
        """Rinnova le chiusure dei titoli con fonte automatica: al massimo una volta al giorno
        (e una volta ogni 30 minuti per quelli che hanno dato errore). Si scarica TUTTA la cronologia,
        così anche dopo un frazionamento i prezzi vecchi tornano coerenti. «Forza» vale al massimo una volta
        al minuto (riscaricare 2 anni di tutti i titoli consuma le richieste giornaliere dei fornitori)."""
        ora = time.monotonic()
        if forzato:
            if ora - self._ultimo_forzato < PAUSA_FORZATO:
                forzato = False
            else:
                self._ultimo_forzato = ora
        for s in strumenti:
            async with self._blocchi.setdefault(s["id"], asyncio.Lock()):
                await self._aggiorna_uno(m, s, forzato)

    async def _aggiorna_uno(self, m, s: dict, forzato: bool) -> None:
        sid, giorno = s["id"], oggi()
        if s["fonte"] == "manuale" or (self._giorno.get(sid) == giorno and not forzato):
            return
        errore = self._errori.get(sid)
        if errore and time.monotonic() - errore[0] < PAUSA_DOPO_ERRORE and not forzato:
            return
        try:
            nuove = await _scarica_chiusure(m, s, giorno - timedelta(days=GIORNI_DA_SCARICARE), giorno)
            if not nuove:
                self._errori[sid] = (time.monotonic(), "nessuna chiusura ricevuta")
                return
            with apri() as con:
                con.executemany("INSERT OR REPLACE INTO chiusure (strumento_id, data, prezzo) VALUES (?, ?, ?)",
                                [(sid, g, testo_dec(p)) for g, p in nuove.items()])
        except ErroreFornitore as e:
            self._errori[sid] = (time.monotonic(), str(e))
            return
        except Exception as e:                      # un errore imprevisto su un titolo non deve fermare gli altri
            log.exception("Scaricamento delle chiusure non riuscito (strumento %s)", sid)
            self._errori[sid] = (time.monotonic(), f"errore imprevisto ({type(e).__name__})")
            return
        self._giorno[sid] = giorno
        self._errori.pop(sid, None)


# --------------------------------------------------------------------- riepilogo

