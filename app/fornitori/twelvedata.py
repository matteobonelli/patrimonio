"""Twelve Data: cambi durante la giornata e chiusure storiche dei titoli USA.

Piano gratuito: 8 richieste al minuto, 800 al giorno, una richiesta per simbolo.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

import httpx

from ..util import UTC, adesso
from . import ErroreFornitore, Limitatore, controlla, numero, scarica

BASE = "https://api.twelvedata.com"
NOME = "Twelve Data"
MASSIMO_GIORNALIERO = 780


@dataclass
class Cambio:
    tasso: Decimal
    chiusura_prec: Decimal | None
    data: str | None            # giorno a cui si riferisce la quotazione
    ora: datetime | None


class TwelveData:
    def __init__(self, http: httpx.AsyncClient, chiave: str) -> None:
        self.http = http
        self.chiave = chiave
        self._limite = Limitatore(7, 60)
        self._giorno: date | None = None
        self.usate_oggi = 0

    @property
    def attivo(self) -> bool:
        return bool(self.chiave)

    async def _get(self, percorso: str, **parametri) -> dict:
        if not self.chiave:
            raise ErroreFornitore(f"{NOME}: chiave API mancante", chiave=True)
        giorno = adesso().date()            # il conteggio si azzera a mezzanotte UTC
        if giorno != self._giorno:
            self._giorno, self.usate_oggi = giorno, 0
        if self.usate_oggi >= MASSIMO_GIORNALIERO:
            raise ErroreFornitore(f"{NOME}: limite giornaliero di richieste raggiunto", limite=True)
        await self._limite.attendi()
        self.usate_oggi += 1
        risposta = await scarica(self.http, NOME, BASE + percorso, params=parametri,
                                 headers={"Authorization": f"apikey {self.chiave}"})
        # Twelve Data descrive gli errori nel corpo JSON, spesso con stato HTTP 200.
        try:
            d = risposta.json()
        except ValueError:
            d = None
        if isinstance(d, dict) and d.get("status") == "error":
            codice = d.get("code")
            messaggio = f"{NOME}: {d.get('message') or 'errore'}"
            if codice == 429:
                raise ErroreFornitore(f"{NOME}: limite di richieste raggiunto", limite=True, stato=429)
            if codice == 401:
                raise ErroreFornitore(f"{NOME}: chiave API non valida", chiave=True, stato=401)
            if codice in (400, 404):
                raise ErroreFornitore(messaggio, non_trovato=True, stato=codice)
            if codice == 403:
                raise ErroreFornitore(f"{NOME}: dato non incluso nel piano gratuito", non_trovato=True, stato=403)
            raise ErroreFornitore(messaggio, rete=bool(codice and codice >= 500), stato=codice)
        d = controlla(NOME, risposta)
        if not isinstance(d, dict):
            raise ErroreFornitore(f"{NOME}: risposta non leggibile", rete=True)
        return d

    async def cambio(self, valuta: str) -> Cambio:
        """Cambio corrente: unità di `valuta` per 1 euro."""
        d = await self._get("/quote", symbol=f"EUR/{valuta}")
        tasso = numero(d.get("close"))
        if not tasso or tasso <= 0:
            raise ErroreFornitore(f"{NOME}: cambio EUR/{valuta} non disponibile", non_trovato=True)
        prec = numero(d.get("previous_close"))
        istante = d.get("last_quote_at") or d.get("timestamp")
        return Cambio(
            tasso=tasso,
            chiusura_prec=prec if prec and prec > 0 else None,
            data=str(d.get("datetime") or "")[:10] or None,
            ora=datetime.fromtimestamp(int(istante), UTC) if istante else None,
        )

    async def chiusure(self, simbolo: str, dal: date, al: date) -> dict[str, Decimal]:
        """Chiusure giornaliere {aaaa-mm-gg: prezzo} nell'intervallo richiesto."""
        d = await self._get("/time_series", symbol=simbolo, interval="1day",
                            start_date=dal.isoformat(), end_date=al.isoformat(),
                            outputsize=5000)
        risultato: dict[str, Decimal] = {}
        for riga in d.get("values") or []:
            giorno = str(riga.get("datetime") or "")[:10]
            prezzo = numero(riga.get("close"))
            if giorno and prezzo and prezzo > 0:
                risultato[giorno] = prezzo
        return risultato
