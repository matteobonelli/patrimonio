"""Kraken: prezzi delle criptovalute in euro. Interfaccia pubblica, senza chiave.

Kraken consiglia al massimo una richiesta al secondo; l'app ne fa una al minuto
per tutte le coppie insieme.
"""
from __future__ import annotations

import time
from datetime import date, datetime
from decimal import Decimal

import httpx

from ..util import UTC, adesso
from . import ErroreFornitore, Limitatore, Quotazione, numero, richiesta

BASE = "https://api.kraken.com/0/public"
NOME = "Kraken"
ALIAS = {"XBT": "BTC", "XDG": "DOGE"}      # sigle storiche di Kraken


class Kraken:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self._limite = Limitatore(1, 1.2)
        self._coppie: dict[str, dict] | None = None
        self._coppie_il = 0.0

    async def _get(self, percorso: str, **parametri) -> dict:
        await self._limite.attendi()
        d = await richiesta(self.http, NOME, BASE + percorso, params=parametri)
        errori = d.get("error") if isinstance(d, dict) else ["risposta non valida"]
        if errori:
            testo = "; ".join(str(e) for e in errori)
            raise ErroreFornitore(
                f"{NOME}: {testo}",
                non_trovato="Unknown asset pair" in testo,
                limite="Rate limit" in testo or "Too many requests" in testo,
            )
        return d.get("result") or {}

    async def coppie_eur(self) -> dict[str, dict]:
        """Le coppie in euro negoziabili: {SIGLA: {coppia, nome}}. In memoria per 24 ore."""
        if self._coppie is not None and time.monotonic() - self._coppie_il < 86400:
            return self._coppie
        risultato = await self._get("/AssetPairs")
        indice: dict[str, dict] = {}
        for chiave, c in risultato.items():
            if c.get("quote") not in ("ZEUR", "EUR") or c.get("status", "online") != "online":
                continue
            nome = c.get("wsname") or ""
            base = nome.split("/")[0] if "/" in nome else str(c.get("base") or "")
            sigla = ALIAS.get(base, base).upper()
            if sigla:
                indice[sigla] = {"coppia": chiave, "nome": f"{sigla}/EUR"}
        self._coppie, self._coppie_il = indice, time.monotonic()
        return indice

    async def quotazioni(self, coppie: list[str]) -> dict[str, Quotazione]:
        """Ultimo prezzo di ogni coppia; la "chiusura precedente" è l'apertura di oggi (00:00 UTC)."""
        if not coppie:
            return {}
        try:
            risultato = await self._get("/Ticker", pair=",".join(coppie))
        except ErroreFornitore as e:
            if not e.non_trovato or len(coppie) == 1:
                raise
            # Una coppia non esiste più: le altre non devono restare senza prezzo.
            risultato = {}
            for coppia in coppie:
                try:
                    risultato.update(await self._get("/Ticker", pair=coppia))
                except ErroreFornitore as singolo:
                    if not singolo.non_trovato:
                        raise
        ora = adesso()
        quotazioni: dict[str, Quotazione] = {}
        for chiave, v in risultato.items():
            ultimo = v.get("c") or []
            prezzo = numero(ultimo[0]) if ultimo else None
            if prezzo and prezzo > 0:
                apertura = numero(v.get("o"))
                quotazioni[chiave] = Quotazione(prezzo, apertura if apertura and apertura > 0 else None, ora)
        return quotazioni

    async def chiusure(self, coppia: str, dal: date) -> dict[str, Decimal]:
        """Chiusure giornaliere (giorno UTC), al massimo gli ultimi 720 giorni. Oggi è escluso."""
        inizio = int(datetime(dal.year, dal.month, dal.day, tzinfo=UTC).timestamp()) - 86400
        risultato = await self._get("/OHLC", pair=coppia, interval=1440, since=inizio)
        oggi_utc = adesso().date().isoformat()
        chiusure: dict[str, Decimal] = {}
        for chiave, candele in risultato.items():
            if chiave == "last" or not isinstance(candele, list):
                continue
            for candela in candele:
                giorno = datetime.fromtimestamp(int(candela[0]), UTC).date().isoformat()
                prezzo = numero(candela[4])
                if giorno < oggi_utc and prezzo and prezzo > 0:
                    chiusure[giorno] = prezzo
        return chiusure
