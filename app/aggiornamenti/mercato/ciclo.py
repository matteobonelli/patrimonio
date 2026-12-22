"""Il ciclo che gira sempre: ogni minuto decide cosa aggiornare e lo fa partire."""
from __future__ import annotations

import logging

import asyncio
import time
from datetime import datetime

from app.db import apri
from app.fornitori import ErroreFornitore
from app.portafoglio import calcoli, storico
from app.rischio_e_timing import timing
from app.sicurezza import copie
from app.titoli import aggiornamento_giornaliero
from app.util import adesso, mercato_usa_aperto, oggi
from .costanti import INTERVALLO


log = logging.getLogger("patrimonio")


class CicloMercato:
    """Il ciclo che gira sempre: ogni minuto decide cosa aggiornare e lo fa partire."""

    def forza(self) -> bool:
        """Richiesta manuale di aggiornamento (al massimo una ogni 30 secondi)."""
        if time.monotonic() - self._ultima_forzatura < 30:
            return False
        self._ultima_forzatura = time.monotonic()
        self._forzato = True
        self._sveglia.set()
        return True

    async def ciclo(self) -> None:
        while True:
            inizio = time.monotonic()
            self._sveglia.clear()
            self._copia_del_giorno()
            try:
                await self.aggiorna()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Errore durante l'aggiornamento dei prezzi")
            await self.pubblica()
            self._programma_valore_equo()
            attesa = max(5.0, INTERVALLO - (time.monotonic() - inizio))
            try:
                await asyncio.wait_for(self._sveglia.wait(), timeout=attesa)
            except asyncio.TimeoutError:
                pass

    def _programma_valore_equo(self) -> None:
        """Una volta al giorno (e dopo un errore, non prima di un'ora) avvia in un compito a parte l'aggiornamento delle stime
        degli analisti: scarica da Yahoo con calma e non deve fermare il ciclo dei prezzi."""
        if not self.yahoo.attivo or time.monotonic() < self._valore_equo_riprova:
            return
        if self._valore_equo_compito is not None and not self._valore_equo_compito.done():
            return
        if self._valore_equo_giorno == oggi():
            return
        self._valore_equo_compito = asyncio.create_task(self._valore_equo_del_giorno())

    async def _valore_equo_del_giorno(self) -> None:
        giorno = oggi()
        try:
            esito = await aggiornamento_giornaliero.aggiorna_tutto(self.yahoo, giorno, apri)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Aggiornamento delle stime degli analisti non riuscito")
            self._valore_equo_riprova = time.monotonic() + 3600
            return
        errori = esito["stime"]["errori"]
        if errori:
            log.warning("Stime degli analisti: alcuni titoli non aggiornati: %s", "; ".join(f"{e['nome']} ({e['motivo']})" for e in errori))
            self._valore_equo_riprova = time.monotonic() + 3600       # con errori si riprova tra un'ora, poi di nuovo ogni ora
            return
        self._valore_equo_giorno = giorno

    def _copia_del_giorno(self) -> None:
        """Una copia di sicurezza al giorno: all'avvio e, se l'app resta accesa, al cambio di data."""
        try:
            copie.copia_del_giorno()
        except Exception:
            log.exception("Copia di sicurezza automatica non riuscita")
        try:
            with apri() as con:
                copie.copia_esterna(con)
        except Exception:
            log.exception("Copia di sicurezza esterna non riuscita")

    async def aggiorna(self) -> None:
        ora = adesso()
        forzato, self._forzato = self._forzato, False
        with apri() as con:
            aperti = calcoli.strumenti_aperti(con)
        per_fonte: dict[str, list[dict]] = {}
        for s in aperti:
            per_fonte.setdefault(s["fonte"], []).append(s)
        valute = sorted({s["valuta"] for s in aperti if s["valuta"] != "EUR"})

        await self._aggiorna_stato_mercato(ora)
        esiti = await asyncio.gather(
            self._aggiorna_azioni(ora, per_fonte.get("finnhub", []), forzato),
            self._aggiorna_yahoo(ora, per_fonte.get("yahoo", []), forzato),
            self._aggiorna_europei(ora, per_fonte.get("finnhub", []), forzato),
            self._aggiorna_kraken(per_fonte.get("kraken", [])),
            self._aggiorna_coingecko(ora, per_fonte.get("coingecko", []), forzato),
            self._aggiorna_cambi(ora, valute, forzato),
            return_exceptions=True,
        )
        for esito in esiti:
            if isinstance(esito, Exception):
                log.error("Aggiornamento non riuscito: %r", esito)
        # Le chiusure servono alla serie giornaliera (rendimenti della Dashboard) e al trailing stop: si rinnovano una volta
        # al giorno per tutti i titoli con fonte automatica posseduti ora o in passato.
        # Parte come attività separata: lo scarico può durare minuti (limiti dei fornitori) e il ciclo dei prezzi non deve aspettarlo.
        with apri() as con:
            da_rinnovare = timing.da_rinnovare(con)
        if da_rinnovare and (self._chiusure_in_corso is None or self._chiusure_in_corso.done()):
            self._chiusure_in_corso = asyncio.create_task(self._aggiorna_chiusure(da_rinnovare))
        self.ultimo_aggiornamento = adesso()
        self.salva_storico()

    async def _aggiorna_chiusure(self, strumenti: list[dict]) -> None:
        try:
            await self.archivio_timing.aggiorna(self, strumenti)
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Aggiornamento delle chiusure storiche non riuscito")

    def salva_storico(self) -> None:
        """Registra il valore di oggi: a ogni aggiornamento dei prezzi e dopo ogni modifica."""
        try:
            with apri() as con:
                storico.salva_oggi(con, calcoli.panoramica(con, self.contesto()))
        except Exception:
            log.exception("Impossibile salvare il valore di oggi nello storico")

    async def _aggiorna_stato_mercato(self, ora: datetime) -> None:
        if self.finnhub.attivo:
            try:
                stato = await self.finnhub.stato_mercato()
                self.aperto, self.sessione, self.festivita = stato["aperto"], stato["sessione"], stato["festivita"]
                self.stato_da = "finnhub"
                self._ok("Finnhub")
                return
            except ErroreFornitore as e:
                self._errore("Finnhub", e)
        # Senza Finnhub: orario regolare di New York (le festività non sono note).
        self.aperto = mercato_usa_aperto(ora)
        self.sessione, self.festivita, self.stato_da = None, None, "orario"

