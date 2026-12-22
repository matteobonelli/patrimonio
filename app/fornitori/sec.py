"""SEC EDGAR: i bilanci che le società USA depositano alla SEC (dati XBRL «company facts»).

Gratuito e senza chiave. La SEC chiede solo di dichiararsi con uno `User-Agent` e di restare sotto 10 richieste al
secondo: qui se ne fanno al massimo 8. Non viene inviato nulla di tuo: l'intestazione è il nome generico dell'app
(si può cambiare con `SEC_USER_AGENT` nel file .env, per esempio per aggiungere un contatto).

Una chiamata scarica tutta la storia di una società (da 1 a 20 MB): per questo si filtra subito ai soli concetti che
servono e non si tiene altro in memoria. Valgono solo le società che depositano i moduli 10-K e 10-Q con principi US-GAAP:
le estere (20-F, 40-F, IFRS) restano fuori e il fornitore risponde None."""
from __future__ import annotations

import time

import httpx

from . import ErroreFornitore, Limitatore, richiesta
from .cache import CacheDisco

NOME = "SEC EDGAR"
URL_TICKER = "https://www.sec.gov/files/company_tickers.json"
URL_FATTI = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"
FORME = ("10-K", "10-K/A", "10-KT", "10-Q", "10-Q/A", "10-QT")
INTESTAZIONE_PREDEFINITA = "patrimonio-locale/1.0 (uso personale)"
DURATA_CACHE_DISCO = 24 * 3600     # secondi: su disco i bilanci restano un giorno, così dopo un riavvio non si riscaricano
DURATA_CACHE = 1800        # secondi: i bilanci cambiano solo a ogni trimestrale; la scheda d'analisi li chiede più volte
UNITA = ("USD", "shares", "USD/shares")      # dollari, azioni, e dollari per azione (utile per azione)
# Concetti della copertina del modulo (tassonomia «dei»): le azioni in circolazione alla data del deposito.
CONCETTI_DEI = ("EntityCommonStockSharesOutstanding",)


class Sec:
    def __init__(self, http: httpx.AsyncClient, intestazione: str = "", cache: CacheDisco | None = None) -> None:
        self.http = http
        self.cache = cache                 # cache su disco (None = niente, come nei test)
        self.intestazione = intestazione.strip() or INTESTAZIONE_PREDEFINITA
        self._limite = Limitatore(8, 1, NOME)
        self._tickers: dict[str, tuple[int, str]] | None = None
        self._cache: dict[tuple, tuple[float, dict | None]] = {}

    @property
    def attivo(self) -> bool:
        return True

    async def _get(self, url: str):
        await self._limite.attendi()
        return await richiesta(self.http, NOME, url,
                               headers={"User-Agent": self.intestazione, "Accept": "application/json"})

    async def _societa(self, simbolo: str) -> tuple[int, str] | None:
        """(codice CIK, nome) dal ticker, oppure None. Il ticker «BRK.B» alla SEC è «BRK-B»."""
        if self._tickers is None:
            d = await self._get(URL_TICKER)
            elenco = d.values() if isinstance(d, dict) else []
            tickers: dict[str, tuple[int, str]] = {}
            for r in elenco:
                if isinstance(r, dict) and r.get("ticker") and r.get("cik_str") is not None:
                    tickers.setdefault(str(r["ticker"]).upper(), (int(r["cik_str"]), str(r.get("title") or "")))
            self._tickers = tickers
        return self._tickers.get(simbolo.strip().upper().replace(".", "-"))

    async def fatti(self, simbolo: str, concetti: tuple[str, ...] | list[str]) -> dict | None:
        """I fatti dei soli `concetti` richiesti (nomi US-GAAP senza prefisso) più quelli di copertina.

        Restituisce {"cik", "nome", "serie": {concetto: [{"inizio", "fine", "valore", "forma", "depositato"}]}}; i concetti
        di copertina hanno il prefisso «dei:». Nei periodi «istantanei» (saldi) `inizio` è None. None se la società non
        è alla SEC o non usa gli US-GAAP. Solleva ErroreFornitore se la SEC non risponde."""
        chiave = (simbolo.strip().upper(), tuple(concetti))
        gia = self._cache.get(chiave)
        if gia and time.monotonic() - gia[0] < DURATA_CACHE:
            return gia[1]
        chiave_disco = "sec|" + chiave[0] + "|" + ",".join(chiave[1])
        if self.cache is not None:
            trovato, valore = self.cache.leggi(chiave_disco, DURATA_CACHE_DISCO)
            if trovato:
                self._cache[chiave] = (time.monotonic(), valore)
                return valore
        esito = await self._fatti(simbolo, concetti)
        self._cache[chiave] = (time.monotonic(), esito)
        if self.cache is not None:
            self.cache.scrivi(chiave_disco, esito)
        return esito

    async def _fatti(self, simbolo: str, concetti: tuple[str, ...] | list[str]) -> dict | None:
        societa = await self._societa(simbolo)
        if not societa:
            return None
        cik, nome = societa
        try:
            d = await self._get(URL_FATTI.format(cik=cik))
        except ErroreFornitore as e:
            if e.non_trovato:
                return None
            raise
        fatti = d.get("facts") if isinstance(d, dict) else None
        if not isinstance(fatti, dict) or not isinstance(fatti.get("us-gaap"), dict):
            return None
        serie: dict[str, list[dict]] = {}
        for tassonomia, nomi, prefisso in (("us-gaap", concetti, ""), ("dei", CONCETTI_DEI, "dei:")):
            for concetto in nomi:
                unita = ((fatti.get(tassonomia) or {}).get(concetto) or {}).get("units") or {}
                voci = next((unita[u] for u in UNITA if unita.get(u)), [])
                righe = []
                for v in voci:
                    if not isinstance(v, dict) or v.get("form") not in FORME or not v.get("end") or v.get("val") is None:
                        continue
                    try:
                        valore = float(v["val"])
                    except (TypeError, ValueError):
                        continue
                    righe.append({"inizio": v.get("start"), "fine": v["end"], "valore": valore,
                                  "forma": v["form"], "depositato": v.get("filed") or ""})
                if righe:
                    serie[prefisso + concetto] = righe
        return {"cik": cik, "nome": nome, "serie": serie} if serie else None
