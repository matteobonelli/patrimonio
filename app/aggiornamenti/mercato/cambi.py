"""Cambi tra valute (BCE) e prezzo dell'indice di confronto."""
from __future__ import annotations

import math
import time
from datetime import date, datetime, timedelta

from app.db import apri, tutte
from app.fornitori import ErroreFornitore
from app.portafoglio import calcoli, rendimento
from app.util import (adesso, cambi_aperti, D, da_iso, data_it, ErroreDati, iso, oggi, testo_dec, ultima_chiusura_cambi, UNO)
from .costanti import INTERVALLO_CAMBI_MINIMO, MAI, RICHIESTE_CAMBI_AL_GIORNO


class CambiMercato:
    """Cambi tra valute (BCE) e prezzo dell'indice di confronto."""

    async def _aggiorna_cambi(self, ora: datetime, valute: list[str], forzato: bool) -> None:
        if not valute:
            return
        # Cambi BCE: riferimento giornaliero, usato anche come riserva.
        if ora >= self._prossimo.get("bce", MAI):
            try:
                await self.scarica_cambi_bce(oggi() - timedelta(days=10), oggi(), valute)
                self._ok("BCE")
                self._prossimo["bce"] = ora + timedelta(hours=1)
            except ErroreFornitore as e:
                self._errore("BCE", e)
                self._prossimo["bce"] = ora + timedelta(minutes=5)
        if not self.twelvedata.attivo:
            return
        # Con più valute l'intervallo si allunga per restare nel limite giornaliero.
        secondi = 86400 * len(valute) / RICHIESTE_CAMBI_AL_GIORNO
        self.intervallo_cambi = max(INTERVALLO_CAMBI_MINIMO, math.ceil(secondi / 60) * 60)
        with apri() as con:
            scaricati = {r["valuta"]: da_iso(r["ora_scaricamento"])
                         for r in tutte(con, "SELECT valuta, ora_scaricamento FROM cambi_attuali")}
        scaduto = forzato or ora >= self._prossimo.get("cambi", MAI)
        if cambi_aperti(ora):
            da_fare = valute if scaduto else [v for v in valute if v not in scaricati]
        else:
            # A mercato dei cambi chiuso basta l'ultima chiusura, scaricata una volta.
            chiusura = ultima_chiusura_cambi(ora)
            da_fare = [v for v in valute if scaricati.get(v, MAI) < chiusura] if scaduto else \
                      [v for v in valute if v not in scaricati]
        if not da_fare:
            return
        self._prossimo["cambi"] = ora + timedelta(seconds=self.intervallo_cambi - 5)
        for valuta in da_fare:
            try:
                c = await self.twelvedata.cambio(valuta)
            except ErroreFornitore as e:
                self._errore("Twelve Data", e)
                if e.limite:
                    self._prossimo["cambi"] = ora + timedelta(minutes=30)
                return
            self._ok("Twelve Data")
            with apri() as con:
                con.execute("""
                    INSERT INTO cambi_attuali (valuta, tasso, chiusura_prec, data_quotazione, ora_quotazione, ora_scaricamento)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(valuta) DO UPDATE SET tasso = excluded.tasso, chiusura_prec = excluded.chiusura_prec,
                        data_quotazione = excluded.data_quotazione, ora_quotazione = excluded.ora_quotazione,
                        ora_scaricamento = excluded.ora_scaricamento""",
                    (valuta, testo_dec(c.tasso), testo_dec(c.chiusura_prec) if c.chiusura_prec else None,
                     c.data, iso(c.ora), iso(adesso())))

    async def scarica_cambi_bce(self, dal: date, al: date, valute: list[str]) -> None:
        tassi = await self.bce.intervallo(dal, al, valute)
        with apri() as con:
            for giorno, per_valuta in tassi.items():
                for valuta, tasso in per_valuta.items():
                    con.execute("INSERT OR REPLACE INTO cambi (valuta, data, tasso) VALUES (?, ?, ?)",
                                (valuta, giorno, testo_dec(tasso)))

    async def cambio_del_giorno(self, valuta: str, giorno: date):
        """Cambio (unità di valuta per 1 euro) da usare per un'operazione fatta in `giorno`."""
        if valuta == "EUR":
            return UNO
        if giorno == oggi():
            # Per le operazioni di oggi il cambio BCE non c'è ancora: si usa quello corrente.
            with apri() as con:
                corrente = calcoli.cambio_corrente(con, valuta, self.contesto())
            if corrente and corrente["fonte"] == "twelvedata" and corrente["stato"] == "ok":
                return corrente["tasso"]
        with apri() as con:
            r = con.execute("SELECT tasso FROM cambi WHERE valuta = ? AND data = ?",
                            (valuta, giorno.isoformat())).fetchone()
        if r:
            return D(r["tasso"])
        try:
            await self.scarica_cambi_bce(giorno - timedelta(days=7), giorno, [valuta])
        except ErroreFornitore as e:
            raise ErroreDati(
                f"Non riesco a scaricare il cambio EUR/{valuta} del {data_it(giorno)} ({e}). "
                "Riprova tra poco oppure inserisci il cambio a mano.", "cambio_non_disponibile") from e
        with apri() as con:
            r = con.execute(
                "SELECT tasso FROM cambi WHERE valuta = ? AND data <= ? AND data >= ? ORDER BY data DESC LIMIT 1",
                (valuta, giorno.isoformat(), (giorno - timedelta(days=7)).isoformat())).fetchone()
        if not r:
            raise ErroreDati(f"La BCE non pubblica un cambio EUR/{valuta} per il {data_it(giorno)}: "
                             "inseriscilo a mano.", "cambio_non_disponibile")
        return D(r["tasso"])

    async def prezzi_benchmark(self, dal: date) -> tuple[dict | None, str | None]:
        """Chiusure del benchmark (Yahoo) dal giorno indicato, con una cache di 15 minuti; se Yahoo non ha ancora la
        chiusura dell'ultima seduta, si aggiunge l'ultimo prezzo, così il confronto finisce alla stessa data del tuo valore.
        Restituisce (prezzi, messaggio d'errore)."""
        if not self.yahoo.attivo:
            return None, "Yahoo Finance è disattivato nel file .env: il confronto non è disponibile"
        dal = dal - timedelta(days=10)
        cache = self._benchmark
        if cache and cache["dal"] <= dal and time.monotonic() - cache["quando"] < 15 * 60 and cache["giorno"] == oggi():
            return cache["prezzi"], None
        try:
            prezzi = await self.yahoo.chiusure(rendimento.BENCHMARK["simbolo"], dal, oggi())
        except ErroreFornitore as e:
            return (cache["prezzi"] if cache else None), f"Prezzi del benchmark non scaricati ({e})"
        try:
            ultimo = (await self.yahoo.dettagli(rendimento.BENCHMARK["simbolo"])).quotazione
            giorno = ultimo.ora.date().isoformat() if ultimo.ora else oggi().isoformat()
            if prezzi and giorno > max(prezzi) and giorno <= oggi().isoformat():
                prezzi[giorno] = ultimo.prezzo
        except ErroreFornitore:
            pass                      # senza l'ultimo prezzo restano le chiusure: il confronto è solo un po' più indietro
        self._benchmark = {"dal": dal, "quando": time.monotonic(), "giorno": oggi(), "prezzi": prezzi}
        return prezzi, None

