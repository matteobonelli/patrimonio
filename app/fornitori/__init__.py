"""Accesso alle API di mercato. Ogni fornitore sta in un modulo a sé, sostituibile."""
from __future__ import annotations

import asyncio
import logging
import time
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

import httpx

log = logging.getLogger("patrimonio")


class ErroreFornitore(Exception):
    """Errore di un servizio esterno."""

    def __init__(self, messaggio: str, *, rete: bool = False, limite: bool = False,
                 chiave: bool = False, non_trovato: bool = False, stato: int | None = None) -> None:
        super().__init__(messaggio)
        self.rete = rete              # servizio non raggiungibile: riprovare
        self.limite = limite          # limite di richieste del piano gratuito
        self.chiave = chiave          # chiave API mancante o non valida
        self.non_trovato = non_trovato
        self.stato = stato


@dataclass
class Quotazione:
    prezzo: Decimal
    chiusura_prec: Decimal | None = None
    ora: datetime | None = None


class Limitatore:
    """Al massimo `massimo` chiamate ogni `periodo` secondi (finestra mobile)."""

    def __init__(self, massimo: int, periodo: float, nome: str = "") -> None:
        self.massimo = massimo
        self.periodo = periodo
        self.nome = nome
        self.totale = 0                       # chiamate fatte da quando l'app è accesa (serve a contarle per richiesta)
        self._tempi: deque[float] = deque()
        self._blocco = asyncio.Lock()

    def liberi(self) -> int:
        """Quante chiamate si possono fare adesso senza aspettare (serve ai lavori in background, che cedono il passo)."""
        ora = time.monotonic()
        return self.massimo - sum(1 for t in self._tempi if ora - t < self.periodo)

    async def attendi(self) -> None:
        inizio = time.monotonic()
        async with self._blocco:
            avvisato = False
            while True:
                ora = time.monotonic()
                while self._tempi and ora - self._tempi[0] >= self.periodo:
                    self._tempi.popleft()
                if len(self._tempi) < self.massimo:
                    self._tempi.append(ora)
                    self.totale += 1
                    if avvisato:
                        log.warning("%s: ho aspettato %.1f s il limite di %d chiamate ogni %d s", self.nome or "Fornitore", ora - inizio,
                                 self.massimo, self.periodo)
                    return
                attesa = self.periodo - (ora - self._tempi[0]) + 0.05
                if not avvisato:
                    log.warning("%s: limite di %d chiamate ogni %d s raggiunto, aspetto %.1f s", self.nome or "Fornitore",
                             self.massimo, self.periodo, attesa)
                    avvisato = True
                await asyncio.sleep(attesa)


async def scarica(http: httpx.AsyncClient, nome: str, url: str, *, params=None, headers=None) -> httpx.Response:
    try:
        return await http.get(url, params=params, headers=headers)
    except httpx.HTTPError as e:
        raise ErroreFornitore(f"{nome} non raggiungibile", rete=True) from e


def controlla(nome: str, risposta: httpx.Response):
    """Trasforma gli errori HTTP in ErroreFornitore e restituisce il JSON."""
    stato = risposta.status_code
    if stato == 429:
        raise ErroreFornitore(f"{nome}: limite di richieste raggiunto", limite=True, stato=stato)
    if stato == 401:
        raise ErroreFornitore(f"{nome}: chiave API non valida", chiave=True, stato=stato)
    if stato == 403:
        raise ErroreFornitore(f"{nome}: accesso non consentito dal piano gratuito", stato=stato)
    if stato == 404:
        raise ErroreFornitore(f"{nome}: dato non trovato", non_trovato=True, stato=stato)
    if stato >= 500:
        raise ErroreFornitore(f"{nome}: servizio momentaneamente non disponibile", rete=True, stato=stato)
    if stato >= 400:
        raise ErroreFornitore(f"{nome}: richiesta rifiutata ({stato})", stato=stato)
    try:
        return risposta.json()
    except ValueError:
        raise ErroreFornitore(f"{nome}: risposta non leggibile", rete=True, stato=stato) from None


async def richiesta(http: httpx.AsyncClient, nome: str, url: str, *, params=None, headers=None):
    return controlla(nome, await scarica(http, nome, url, params=params, headers=headers))


def numero(valore) -> Decimal | None:
    """Decimal da un numero JSON (o None se assente o non valido)."""
    if valore is None or valore == "":
        return None
    try:
        d = Decimal(str(valore))
    except ArithmeticError:
        return None
    return d if d.is_finite() else None
