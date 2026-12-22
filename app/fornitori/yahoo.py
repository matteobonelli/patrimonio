"""Yahoo Finance: prezzi e chiusure storiche dei titoli quotati sulle borse europee, e stime degli analisti.

Non è un servizio ufficiale: niente chiave, nessun limite dichiarato, formato che può
cambiare senza preavviso. Per questo l'app lo interroga con calma (al massimo ogni
5 minuti per titolo) e lo usa solo dove le fonti ufficiali gratuite non arrivano.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from time import monotonic as time_monotonic

import httpx

from ..util import UTC
from . import ErroreFornitore, Limitatore, Quotazione, numero, scarica
from .cache import CacheDisco

GRAFICO = "https://query1.finance.yahoo.com/v8/finance/chart/"
RICERCA = "https://query2.finance.yahoo.com/v1/finance/search"
NOME = "Yahoo Finance"
# Intestazione generica da browser: senza, Yahoo rifiuta spesso le richieste.
INTESTAZIONI = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json"}
# Valute quotate in centesimi: (valuta vera, divisore).
CENTESIMI = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}


@dataclass
class Dettagli:
    quotazione: Quotazione
    valuta: str
    nome: str
    borsa: str


def _valuta(meta: dict) -> tuple[str, int]:
    valuta = str(meta.get("currency") or "")
    return CENTESIMI.get(valuta, (valuta.upper(), 1))


# ---------------------------------------------------------------- stime degli analisti

BIGLIETTO = "https://fc.yahoo.com"                                   # serve solo a ricevere il cookie
CHIAVINO = "https://query1.finance.yahoo.com/v1/test/getcrumb"
RIEPILOGO = "https://query2.finance.yahoo.com/v10/finance/quoteSummary/"
SERIE = "https://query1.finance.yahoo.com/ws/fundamentals-timeseries/v1/finance/timeseries/"
DURATA_CACHE_BILANCI = 1800                     # secondi
# Durata della cache su disco (secondi): bilanci e serie cambiano a ogni trimestrale, il profilo quasi mai.
DURATA_BILANCI_DISCO = 24 * 3600
DURATA_SIMILI = 24 * 3600
DURATA_COMPARABILE = 6 * 3600                   # prezzo e utili attesi di un titolo simile (come la cache dei comparabili)
DURATA_PROFILO = 7 * 24 * 3600
# Voci dei bilanci che servono alla scheda «Controllo» (con il prefisso annual o quarterly).
TIPI_BILANCIO = ("TotalRevenue", "OperatingIncome", "NetIncome", "DilutedEPS", "OperatingCashFlow", "CapitalExpenditure",
                 "StockBasedCompensation", "TotalDebt", "CashAndCashEquivalents", "DilutedAverageShares", "OrdinarySharesNumber")
PERIODI_STIME = ("0q", "+1q", "0y", "+1y")      # trimestre in corso e prossimo, anno in corso e prossimo
MESI_MINIMI_ANNO = 6                            # l'anno «prossimo» è il primo che finisce tra almeno 6 mesi


@dataclass
class StimaPeriodo:
    periodo: str                  # 0q, +1q, 0y, +1y
    fine: date | None             # ultimo giorno del periodo
    utile: Decimal | None         # utile per azione atteso (media degli analisti), nella valuta del titolo
    ricavi: Decimal | None        # ricavi attesi (totali, non per azione)
    analisti: int                 # quanti analisti hanno contribuito alla stima dell'utile
    analisti_ricavi: int = 0      # quanti hanno stimato i ricavi (per i titoli in perdita contano questi)


@dataclass
class ObiettiviAnalisti:
    media: Decimal | None
    mediana: Decimal | None
    minimo: Decimal | None
    massimo: Decimal | None
    analisti: int                  # quanti analisti hanno dato un target (può differire da quelli che stimano l'utile)


@dataclass
class Stime:
    simbolo: str
    periodi: dict[str, StimaPeriodo]
    azioni: Decimal | None = None       # azioni in circolazione secondo Yahoo (serve a portare i ricavi per azione)
    crescita_5_anni_decimale: Decimal | None = None   # crescita annua attesa dell'EPS a 5 anni, come la dà Yahoo: 0,25 = 25% (periodo «+5y»); None se manca
    obiettivi: ObiettiviAnalisti | None = None   # target price degli analisti (da `financialData`)

    @property
    def trimestre(self) -> date | None:
        """Fine del trimestre in corso secondo Yahoo: dopo una trimestrale passa al successivo."""
        p = self.periodi.get("0q")
        return p.fine if p else None

    def anno_di_riferimento(self, oggi: date) -> StimaPeriodo | None:
        """L'anno fiscale delle stime da usare per il valore equo: il primo che finisce almeno 6 mesi dopo oggi.
        Per un titolo con anno solare a novembre è l'anno dopo (il corrente finisce tra poche settimane);
        per uno con anno fiscale a giugno è quello in corso."""
        limite = oggi + timedelta(days=round(MESI_MINIMI_ANNO * 30.4))
        for chiave in ("0y", "+1y"):
            p = self.periodi.get(chiave)
            if p and p.fine and p.fine >= limite:
                return p
        return None


@dataclass
class DatiMercato:
    pe: Decimal | None                 # prezzo ÷ utile atteso dell'anno di riferimento (None se in perdita o senza stime)
    ps: Decimal | None                 # capitalizzazione ÷ ricavi attesi dell'anno di riferimento
    capitalizzazione: Decimal | None   # in dollari
    prezzo: Decimal | None
    azioni: Decimal | None             # capitalizzazione ÷ prezzo
    fine_anno: date | None             # fine dell'anno fiscale delle stime usate


def leggi_stime(simbolo: str, d: dict) -> Stime:
    """Legge la risposta `quoteSummary?modules=earningsTrend` di Yahoo. Solleva ErroreFornitore se il formato non è quello atteso."""
    riepilogo = d.get("quoteSummary") if isinstance(d, dict) else None
    risultati = (riepilogo or {}).get("result") or []
    if not risultati or not isinstance(risultati[0], dict):
        errore = (riepilogo or {}).get("error") or {}
        raise ErroreFornitore(f"{NOME}: {errore.get('description') or 'stime non trovate'}", non_trovato=True)
    righe = ((risultati[0].get("earningsTrend") or {}).get("trend")) or []
    if not righe:
        raise ErroreFornitore(f"{NOME}: nessuna stima per {simbolo}", non_trovato=True)

    def grezzo(blocco, chiave):
        v = (blocco or {}).get(chiave)
        return numero(v.get("raw")) if isinstance(v, dict) else None

    periodi: dict[str, StimaPeriodo] = {}
    for r in righe:
        if not isinstance(r, dict) or r.get("period") not in PERIODI_STIME:
            continue
        try:
            fine = date.fromisoformat(str(r.get("endDate")))
        except ValueError:
            fine = None
        analisti = grezzo(r.get("earningsEstimate"), "numberOfAnalysts")
        analisti_ricavi = grezzo(r.get("revenueEstimate"), "numberOfAnalysts")
        periodi[r["period"]] = StimaPeriodo(
            periodo=r["period"], fine=fine,
            utile=grezzo(r.get("earningsEstimate"), "avg"),
            ricavi=grezzo(r.get("revenueEstimate"), "avg"),
            analisti=int(analisti) if analisti is not None else 0,
            analisti_ricavi=int(analisti_ricavi) if analisti_ricavi is not None else 0,
        )
    if not periodi:
        raise ErroreFornitore(f"{NOME}: formato delle stime non riconosciuto", rete=True)
    statistiche = risultati[0].get("defaultKeyStatistics") or {}
    azioni = grezzo(statistiche, "impliedSharesOutstanding") or grezzo(statistiche, "sharesOutstanding")
    # crescita a 5 anni: resta in decimale (0,25) come la dà Yahoo; la conversione in % la fa solo peg_valore_teorico.decimale_in_pct
    crescita_5 = None
    for r in righe:
        if isinstance(r, dict) and r.get("period") == "+5y":
            crescita_5 = grezzo(r, "growth")
    dati = risultati[0].get("financialData") or {}
    obiettivi = None
    if any(grezzo(dati, k) is not None for k in ("targetMeanPrice", "targetMedianPrice", "targetLowPrice", "targetHighPrice")):
        n = grezzo(dati, "numberOfAnalystOpinions")
        obiettivi = ObiettiviAnalisti(media=grezzo(dati, "targetMeanPrice"), mediana=grezzo(dati, "targetMedianPrice"),
                                      minimo=grezzo(dati, "targetLowPrice"), massimo=grezzo(dati, "targetHighPrice"),
                                      analisti=int(n) if n is not None else 0)
    return Stime(simbolo, periodi, azioni if azioni and azioni > 0 else None, crescita_5, obiettivi)


class Yahoo:
    def __init__(self, http: httpx.AsyncClient, attivo: bool = True, cache: CacheDisco | None = None) -> None:
        self.http = http
        self.attivo = attivo
        self.cache = cache                 # cache su disco dei dati lenti (None = niente, come nei test)
        self._limite = Limitatore(30, 60, NOME)
        self._crumb: str | None = None
        self._cache_bilanci: dict[str, tuple[float, dict | None]] = {}

    async def _get(self, url: str, **parametri) -> dict:
        if not self.attivo:
            raise ErroreFornitore(f"{NOME}: disattivato nel file .env")
        await self._limite.attendi()
        risposta = await scarica(self.http, NOME, url, params=parametri, headers=INTESTAZIONI)
        stato = risposta.status_code
        if stato == 404:
            raise ErroreFornitore(f"{NOME}: simbolo non trovato", non_trovato=True, stato=stato)
        if stato == 429:
            raise ErroreFornitore(f"{NOME}: troppe richieste, accesso sospeso per un po'", limite=True, stato=stato)
        if stato >= 500:
            raise ErroreFornitore(f"{NOME}: servizio momentaneamente non disponibile", rete=True, stato=stato)
        if stato >= 400:
            # 401/403: Yahoo ha cambiato le regole d'accesso o blocca le richieste automatiche.
            raise ErroreFornitore(f"{NOME}: richiesta rifiutata ({stato})", rete=True, stato=stato)
        try:
            d = risposta.json()
        except ValueError:
            raise ErroreFornitore(f"{NOME}: risposta non leggibile", rete=True, stato=stato) from None
        if not isinstance(d, dict):
            raise ErroreFornitore(f"{NOME}: risposta non leggibile", rete=True, stato=stato)
        return d

    async def _grafico(self, simbolo: str, **parametri) -> dict:
        d = await self._get(GRAFICO + simbolo, interval="1d", **parametri)
        grafico = d.get("chart") or {}
        risultati = grafico.get("result") or []
        if not risultati or not isinstance(risultati[0], dict):
            errore = grafico.get("error") or {}
            raise ErroreFornitore(f"{NOME}: {errore.get('description') or 'dato non trovato'}", non_trovato=True)
        return risultati[0]

    async def dettagli(self, simbolo: str) -> Dettagli:
        """Ultimo prezzo con valuta, nome e borsa. Solleva ErroreFornitore se il simbolo non c'è."""
        meta = (await self._grafico(simbolo, range="1d")).get("meta") or {}
        valuta, divisore = _valuta(meta)
        prezzo = numero(meta.get("regularMarketPrice"))
        if not prezzo or prezzo <= 0 or not valuta:
            raise ErroreFornitore(f"{NOME}: nessun prezzo per {simbolo}", non_trovato=True)
        # Con range=1d, chartPreviousClose è la chiusura della seduta precedente.
        prec = numero(meta.get("chartPreviousClose")) or numero(meta.get("previousClose"))
        istante = meta.get("regularMarketTime")
        return Dettagli(
            quotazione=Quotazione(
                prezzo=prezzo / divisore,
                chiusura_prec=prec / divisore if prec and prec > 0 else None,
                ora=datetime.fromtimestamp(int(istante), UTC) if istante else None,
            ),
            valuta=valuta,
            nome=str(meta.get("longName") or meta.get("shortName") or simbolo),
            borsa=str(meta.get("fullExchangeName") or meta.get("exchangeName") or ""),
        )

    async def chiusure(self, simbolo: str, dal: date, al: date) -> dict[str, Decimal]:
        """Chiusure giornaliere {aaaa-mm-gg: prezzo} nell'intervallo richiesto."""
        inizio = int(datetime.combine(dal, time(0), UTC).timestamp())
        fine = int(datetime.combine(al + timedelta(days=1), time(0), UTC).timestamp())
        r = await self._grafico(simbolo, period1=inizio, period2=fine)
        _, divisore = _valuta(r.get("meta") or {})
        fuso = timezone(timedelta(seconds=int((r.get("meta") or {}).get("gmtoffset") or 0)))
        tempi = r.get("timestamp") or []
        quote = ((r.get("indicators") or {}).get("quote") or [{}])[0].get("close") or []
        risultato: dict[str, Decimal] = {}
        for istante, chiusura in zip(tempi, quote):
            prezzo = numero(chiusura)
            if istante is None or not prezzo or prezzo <= 0:
                continue
            giorno = datetime.fromtimestamp(int(istante), fuso).date()
            if dal <= giorno <= al:
                risultato[giorno.isoformat()] = prezzo / divisore
        return risultato

    async def _chiavino(self, rinnova: bool = False) -> str:
        """Il «crumb» che Yahoo chiede per le stime: si ottiene col cookie e vale a lungo, quindi si tiene in memoria."""
        if self._crumb and not rinnova:
            return self._crumb
        if not self.attivo:
            raise ErroreFornitore(f"{NOME}: disattivato nel file .env")
        await self._limite.attendi()
        # Il crumb è testo semplice: con «Accept: application/json» Yahoo risponde 406, quindi solo lo User-Agent.
        solo_agente = {"User-Agent": INTESTAZIONI["User-Agent"]}
        await scarica(self.http, NOME, BIGLIETTO, headers=solo_agente)       # lo stato non conta: serve il cookie
        await self._limite.attendi()
        risposta = await scarica(self.http, NOME, CHIAVINO, headers=solo_agente)
        testo = risposta.text.strip() if risposta.status_code == 200 else ""
        if not testo or len(testo) > 40 or "<" in testo or "{" in testo:
            raise ErroreFornitore(f"{NOME}: accesso alle stime non riuscito", rete=True, stato=risposta.status_code)
        self._crumb = testo
        return testo

    async def _con_chiavino(self, url: str, *, durata: float = 0, **parametri) -> dict:
        """Una richiesta che vuole il crumb: se è scaduto (401/403) se ne chiede uno nuovo e si riprova una volta.
        Con `durata` (secondi) la risposta si tiene anche su disco: dopo un riavvio non si rifà la richiesta."""
        chiave = None
        if durata and self.cache is not None:
            chiave = "yahoo|" + url + "|" + "&".join(f"{k}={parametri[k]}" for k in sorted(parametri) if k not in ("period2",))
            trovato, valore = self.cache.leggi(chiave, durata)
            if trovato and isinstance(valore, dict):
                return valore
        d = await self._con_chiavino_diretto(url, **parametri)
        if chiave:
            self.cache.scrivi(chiave, d)
        return d

    async def _con_chiavino_diretto(self, url: str, **parametri) -> dict:
        for tentativo in (0, 1):
            chiavino = await self._chiavino(rinnova=tentativo == 1)
            try:
                return await self._get(url, crumb=chiavino, **parametri)
            except ErroreFornitore as e:
                if tentativo == 0 and e.stato in (401, 403):
                    continue
                raise
        raise ErroreFornitore(f"{NOME}: accesso rifiutato", rete=True)

    async def stime(self, simbolo: str) -> Stime:
        """Utili e ricavi attesi dagli analisti (trimestre e anno, in corso e prossimo). Non ufficiale: può mancare o cambiare."""
        return leggi_stime(simbolo, await self._con_chiavino(RIEPILOGO + simbolo, modules="earningsTrend,defaultKeyStatistics,financialData"))

    async def simili(self, simbolo: str) -> list[str]:
        """Le sigle che Yahoo consiglia come titoli simili (non sono concorrenti certi: è un suggerimento). Vuoto se non ne ha."""
        d = await self._con_chiavino("https://query2.finance.yahoo.com/v6/finance/recommendationsbysymbol/" + simbolo, durata=DURATA_SIMILI)
        risultati = ((d.get("finance") or {}).get("result")) or []
        elenco = (risultati[0].get("recommendedSymbols") if risultati and isinstance(risultati[0], dict) else None) or []
        return [str(x["symbol"]) for x in elenco if isinstance(x, dict) and x.get("symbol")]

    async def per_comparabile(self, simbolo: str) -> dict:
        """Prezzo e utili per azione attesi (esercizio corrente e prossimo) di un titolo simile, per il suo P/E forward.
        {"simbolo", "prezzo", "utile_0y", "utile_1y"}; None dove Yahoo non ha il dato."""
        d = await self._con_chiavino(RIEPILOGO + simbolo, modules="earningsTrend,financialData", durata=DURATA_COMPARABILE)
        stime = leggi_stime(simbolo, d)
        r = (((d.get("quoteSummary") or {}).get("result")) or [None])[0] or {}
        v = (r.get("financialData") or {}).get("currentPrice")
        prezzo = numero(v.get("raw")) if isinstance(v, dict) else None

        def utile(chiave):
            p = stime.periodi.get(chiave)
            return p.utile if p else None
        return {"simbolo": simbolo, "prezzo": prezzo, "utile_0y": utile("0y"), "utile_1y": utile("+1y")}

    async def profilo(self, simbolo: str) -> tuple[str, str]:
        """(paese, settore) della società secondo Yahoo, in inglese; stringhe vuote se mancano. Non ufficiale."""
        d = await self._con_chiavino(RIEPILOGO + simbolo, modules="assetProfile", durata=DURATA_PROFILO)
        r = (((d.get("quoteSummary") or {}).get("result")) or [None])[0] or {}
        p = r.get("assetProfile") or {}
        return str(p.get("country") or ""), str(p.get("sector") or "")

    async def dati_di_mercato(self, simbolo: str, oggi: date) -> DatiMercato:
        """Prezzo, capitalizzazione e multipli attesi di oggi, calcolati come quelli del titolo: prezzo ÷ utile atteso (o ricavi
        attesi) dello stesso anno di riferimento. Così titolo e concorrenti sono confrontabili anche se hanno l'anno fiscale
        in mesi diversi. Se Yahoo non ha le stime si ripiega sul suo «forwardPE» (anno non noto)."""
        d = await self._con_chiavino(RIEPILOGO + simbolo, modules="summaryDetail,price,earningsTrend,financialData")
        r = (((d.get("quoteSummary") or {}).get("result")) or [None])[0] or {}

        def grezzo(blocco, chiave):
            v = (r.get(blocco) or {}).get(chiave)
            return numero(v.get("raw")) if isinstance(v, dict) else None
        capitalizzazione = grezzo("summaryDetail", "marketCap")
        prezzo = grezzo("price", "regularMarketPrice") or grezzo("summaryDetail", "previousClose")
        try:
            anno = leggi_stime(simbolo, d).anno_di_riferimento(oggi)
        except ErroreFornitore:
            anno = None
        utile = anno.utile if anno else None
        if anno is not None and prezzo and utile is not None:
            pe = prezzo / utile if utile > 0 else None                         # utile non positivo: nessun P/E
        else:
            pe = grezzo("summaryDetail", "forwardPE")                          # senza stime o prezzo: quello di Yahoo (anno non noto)
        ricavi = anno.ricavi if anno else None
        moneta_prezzo = (r.get("price") or {}).get("currency")
        moneta_conti = (r.get("financialData") or {}).get("financialCurrency")
        stessa_moneta = not moneta_prezzo or not moneta_conti or moneta_prezzo == moneta_conti     # ricavi in un'altra valuta (TSM): niente P/S
        ps = capitalizzazione / ricavi if capitalizzazione and ricavi and ricavi > 0 and stessa_moneta else None
        azioni = capitalizzazione / prezzo if capitalizzazione and prezzo else None
        return DatiMercato(pe=pe, ps=ps, capitalizzazione=capitalizzazione, prezzo=prezzo, azioni=azioni,
                           fine_anno=anno.fine if anno else None)

    async def bilanci(self, simbolo: str) -> dict | None:
        """I bilanci di una società (anche non USA): voci annuali e trimestrali, in una sola chiamata. NON ufficiali.

        {"valuta": «EUR»..., "serie": {«annualTotalRevenue»: [{"fine": «aaaa-mm-gg», "valore": numero}], ...}} (dal più vecchio
        al più recente). Yahoo dà solo circa 4 anni e 5 trimestri, e può saltare un periodo. None se non ha niente.
        La risposta si tiene in memoria per mezz'ora: i bilanci cambiano solo a ogni trimestrale."""
        chiave = simbolo.strip().upper()
        gia = self._cache_bilanci.get(chiave)
        if gia and time_monotonic() - gia[0] < DURATA_CACHE_BILANCI:
            return gia[1]
        tipi = ",".join(p + t for p in ("annual", "quarterly") for t in TIPI_BILANCIO)
        d = await self._con_chiavino(SERIE + chiave, type=tipi, period1=1400000000, period2=int(datetime.now(UTC).timestamp()) + 86400, durata=DURATA_BILANCI_DISCO)
        serie: dict[str, list[dict]] = {}
        valute: list[str] = []
        for r in ((d.get("timeseries") or {}).get("result")) or []:
            if not isinstance(r, dict):
                continue
            for nome, punti in r.items():
                if nome in ("meta", "timestamp") or not isinstance(punti, list):
                    continue
                righe = []
                for x in punti:
                    valore = numero(((x or {}).get("reportedValue") or {}).get("raw")) if isinstance(x, dict) else None
                    if valore is None or not str(x.get("asOfDate") or ""):
                        continue
                    righe.append({"fine": str(x["asOfDate"]), "valore": float(valore)})
                    if x.get("currencyCode"):
                        valute.append(str(x["currencyCode"]).upper())
                if righe:
                    serie[nome] = sorted(righe, key=lambda f: f["fine"])
        esito = {"valuta": max(set(valute), key=valute.count) if valute else "", "serie": serie} if serie else None
        self._cache_bilanci[chiave] = (time_monotonic(), esito)
        return esito

    async def serie_pe_atteso(self, simbolo: str) -> list[tuple[date, Decimal]]:
        """P/E atteso a fine trimestre, dal più vecchio al più recente (Yahoo ne tiene circa cinque)."""
        tipo = "quarterlyForwardPeRatio"
        d = await self._con_chiavino(SERIE + simbolo, type=tipo, period1=1500000000, period2=int(datetime.now(UTC).timestamp()) + 86400, durata=DURATA_BILANCI_DISCO)
        risultati = ((d.get("timeseries") or {}).get("result")) or []
        punti: list[tuple[date, Decimal]] = []
        for r in risultati:
            for x in (r.get(tipo) or []) if isinstance(r, dict) else []:
                try:
                    valore = numero(((x or {}).get("reportedValue") or {}).get("raw"))
                    giorno = date.fromisoformat(str(x.get("asOfDate")))
                except (ValueError, AttributeError):
                    continue
                if valore is not None:
                    punti.append((giorno, valore))
        return sorted(punti)

    async def cerca(self, testo: str) -> list[dict]:
        """Titoli ed ETF per sigla o nome: [{simbolo, nome, tipo}]."""
        d = await self._get(RICERCA, q=testo, quotesCount=20, newsCount=0, listsCount=0)
        risultati = []
        for q in d.get("quotes") or []:
            if not isinstance(q, dict) or not q.get("symbol"):
                continue
            if q.get("quoteType") not in ("ETF", "EQUITY"):
                continue
            risultati.append({"simbolo": str(q["symbol"]), "tipo": q["quoteType"],
                              "nome": str(q.get("longname") or q.get("shortname") or q["symbol"]).strip()})
        return risultati
