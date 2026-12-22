"""Finnhub: prezzi in tempo reale di azioni ed ETF quotati negli USA.

Piano gratuito: 60 chiamate al minuto, uso personale. Una chiamata per titolo.
"""
from __future__ import annotations

from datetime import date, datetime

import httpx

from ..util import UTC
from . import ErroreFornitore, Limitatore, Quotazione, numero, richiesta

BASE = "https://finnhub.io/api/v1"
NOME = "Finnhub"


class Finnhub:
    def __init__(self, http: httpx.AsyncClient, chiave: str) -> None:
        self.http = http
        self.chiave = chiave
        # 55 e non 60: resta un margine rispetto al limite dichiarato.
        self._limite = Limitatore(55, 60)

    @property
    def attivo(self) -> bool:
        return bool(self.chiave)

    async def _get(self, percorso: str, **parametri):
        if not self.chiave:
            raise ErroreFornitore(f"{NOME}: chiave API mancante", chiave=True)
        await self._limite.attendi()
        return await richiesta(self.http, NOME, BASE + percorso, params=parametri,
                               headers={"X-Finnhub-Token": self.chiave})

    async def quotazione(self, simbolo: str) -> Quotazione | None:
        """Ultimo prezzo, oppure None se Finnhub non ha un prezzo per il simbolo."""
        try:
            d = await self._get("/quote", symbol=simbolo)
        except ErroreFornitore as e:
            if e.stato == 403:      # simbolo fuori dal piano gratuito (borse non USA)
                return None
            raise
        prezzo = numero(d.get("c")) if isinstance(d, dict) else None
        if not prezzo:              # Finnhub risponde con tutti zeri per i simboli sconosciuti
            return None
        prec = numero(d.get("pc"))
        istante = d.get("t")
        return Quotazione(
            prezzo=prezzo,
            chiusura_prec=prec if prec else None,
            ora=datetime.fromtimestamp(istante, UTC) if istante else None,
        )

    async def calendario_risultati(self, simbolo: str, dal: date, al: date) -> list[dict]:
        """Prossimi risultati trimestrali: [{data, ora, trimestre}]. `ora` è «bmo» (prima dell'apertura), «amc» (dopo la
        chiusura), «dmh» (durante la seduta) o vuota se non indicata. Le date possono essere stime dell'azienda."""
        d = await self._get("/calendar/earnings", **{"from": dal.isoformat(), "to": al.isoformat(), "symbol": simbolo})
        eventi = []
        for e in (d.get("earningsCalendar") if isinstance(d, dict) else None) or []:
            if isinstance(e, dict) and str(e.get("date") or "")[:10]:
                eventi.append({"data": str(e["date"])[:10], "ora": str(e.get("hour") or ""), "trimestre": e.get("quarter")})
        return sorted(eventi, key=lambda x: x["data"])

    async def notizie_generali(self, categoria: str = "general") -> list[dict]:
        """Ultime notizie di mercato («general») o di cripto («crypto»), con link all'articolo originale."""
        d = await self._get("/news", category=categoria)
        return [n for n in (d if isinstance(d, list) else []) if isinstance(n, dict) and n.get("headline")]

    async def notizie_azienda(self, simbolo: str, dal: date, al: date) -> list[dict]:
        d = await self._get("/company-news", symbol=simbolo, **{"from": dal.isoformat(), "to": al.isoformat()})
        return [n for n in (d if isinstance(d, list) else []) if isinstance(n, dict) and n.get("headline")]

    async def utile_trimestrale(self, simbolo: str) -> dict | None:
        """L'ultimo trimestre già pubblicato: utile per azione reale, stima degli analisti e scarto in %."""
        d = await self._get("/stock/earnings", symbol=simbolo, limit=1)
        for e in (d if isinstance(d, list) else []):
            effettivo = numero(e.get("actual")) if isinstance(e, dict) else None
            if effettivo is not None and e.get("period"):
                atteso, scarto = numero(e.get("estimate")), numero(e.get("surprisePercent"))
                return {"periodo": str(e["period"])[:10], "effettivo": float(effettivo),
                        "atteso": float(atteso) if atteso is not None else None,
                        "scarto_pct": float(scarto) if scarto is not None else None}
        return None

    async def metriche(self, simbolo: str) -> dict | None:
        """Rapporti di bilancio degli ultimi dodici mesi (TTM) dal piano gratuito, per precompilare la checklist.

        Restituisce solo i campi che servono, come numeri (None se mancano): crescita dei ricavi sull'anno, ROI
        (la definizione di Finnhub, vicina al ROIC ma non identica), prezzo/flusso di cassa, EV/flusso di cassa,
        capitalizzazione e valore d'impresa in milioni (per un controllo di coerenza). None se Finnhub non ha dati."""
        try:
            d = await self._get("/stock/metric", symbol=simbolo, metric="all")
        except ErroreFornitore as e:
            if e.stato in (403, 404):
                return None
            raise
        m = d.get("metric") if isinstance(d, dict) else None
        if not isinstance(m, dict) or not m:
            return None

        def n(chiave):
            valore = numero(m.get(chiave))
            return float(valore) if valore is not None else None

        return {"crescita_pct": n("revenueGrowthTTMYoy"), "roi_pct": n("roiTTM"), "p_fcf": n("pfcfShareTTM"),
                "ev_fcf": n("currentEv/freeCashFlowTTM"), "cap_mln": n("marketCapitalization"),
                "ev_mln": n("enterpriseValue")}

    async def bilanci_annuali(self, simbolo: str, anni: int = 3) -> list[dict] | None:
        """Gli ultimi bilanci annuali depositati alla SEC («financials as reported» di Finnhub), dal più recente.

        Ogni elemento: {"anno", "fine" (data di chiusura), "ic", "bs", "cf"}, con i tre prospetti come {concetto: valore}
        (i concetti sono quelli US-GAAP dell'azienda, valori in dollari). None se Finnhub non ha dati o il simbolo è
        fuori dal piano gratuito. I nomi dei concetti cambiano da azienda ad azienda: chi usa i dati deve tollerare i
        concetti mancanti."""
        try:
            d = await self._get("/stock/financials-reported", symbol=simbolo, freq="annual")
        except ErroreFornitore as e:
            if e.stato in (403, 404):
                return None
            raise
        righe = d.get("data") if isinstance(d, dict) else None
        risultati = []
        for r in righe or []:
            rapporto = r.get("report") if isinstance(r, dict) else None
            if not isinstance(rapporto, dict):
                continue
            voce = {"anno": r.get("year"), "fine": str(r.get("endDate") or "")[:10]}
            for prospetto in ("ic", "bs", "cf"):
                valori = {}
                for v in rapporto.get(prospetto) or []:
                    # Finnhub scrive «us-gaap_Revenues»: si toglie il prefisso standard; le voci proprie dell'azienda
                    # (per esempio «cls_...») restano come sono.
                    nome = str(v.get("concept") or "").removeprefix("us-gaap_") if isinstance(v, dict) else ""
                    if nome and nome not in valori:
                        valore = numero(v.get("value"))
                        if valore is not None:
                            valori[nome] = float(valore)
                voce[prospetto] = valori
            if voce["fine"] and (voce["ic"] or voce["bs"] or voce["cf"]):
                risultati.append(voce)
        risultati.sort(key=lambda x: x["fine"], reverse=True)
        return risultati[:anni] or None

    async def calendario_ipo(self, dal: date, al: date) -> list[dict]:
        d = await self._get("/calendar/ipo", **{"from": dal.isoformat(), "to": al.isoformat()})
        return [e for e in ((d.get("ipoCalendar") if isinstance(d, dict) else None) or []) if isinstance(e, dict) and e.get("name")]

    async def cerca(self, testo: str, borsa: str | None = None) -> list[dict]:
        """Cerca per ticker, nome o ISIN."""
        parametri = {"q": testo}
        if borsa:
            parametri["exchange"] = borsa
        d = await self._get("/search", **parametri)
        risultati = d.get("result") if isinstance(d, dict) else None
        return [r for r in (risultati or []) if isinstance(r, dict) and r.get("symbol")]

    async def stato_mercato(self) -> dict:
        d = await self._get("/stock/market-status", exchange="US")
        sessione = d.get("session")
        return {
            "aperto": sessione == "regular" if "session" in d else bool(d.get("isOpen")),
            "sessione": sessione,
            "festivita": d.get("holiday"),
        }
