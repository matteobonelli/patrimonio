"""Controllo di un titolo in sei passi: la rotta che legge i dati e li passa a `app/titoli/controllo.py`.

La scheda è in SOLA LETTURA: non scrive niente nei tuoi dati (l'unica scrittura è `PUT /api/controllo/{id}/scelte`, che salva il
P/E e il margine scelti per il valore equo). Legge i bilanci dalla SEC (gratis, con una cache in memoria nel server), le
stime degli analisti salvate dall'app (o, se mancano, da Yahoo, senza salvarle) e l'ultimo prezzo salvato."""
from __future__ import annotations

import asyncio
import logging
import re
import time
from decimal import Decimal
from types import SimpleNamespace

from fastapi import APIRouter, Body, Request

from app.api.comuni import mercato, trova
from app.db import apri, una
from app.fornitori import ErroreFornitore
from app.titoli import bilanci_sec, bilanci_yahoo, controllo, peg_valore_teorico, valore_equo_semplice
from app.util import D, oggi

router = APIRouter()
log = logging.getLogger("patrimonio")


async def _misurata(nome: str, m, lavoro):
    """Esegue la lettura e scrive nel log quanto ha richiesto e quante chiamate a Yahoo ha usato (più di 1 s = vale la pena saperlo)."""
    inizio, prima = time.monotonic(), m.yahoo._limite.totale
    try:
        return await lavoro
    finally:
        durata = time.monotonic() - inizio
        if durata >= 1:
            log.warning("Controllo %s: %.1f s, %d chiamate a Yahoo", nome, durata, m.yahoo._limite.totale - prima)


def _stima_salvata(con, strumento_id: int) -> dict | None:
    """L'ultima stima degli analisti salvata dall'app per questo titolo, già in numeri."""
    r = una(con, "SELECT * FROM stime_analisti WHERE strumento_id = ?", strumento_id)
    if not r:
        return None
    return {"periodo": r["periodo"], "fine": r["fine"], "giorno": r["giorno"], "analisti": r["analisti"], "origine": "salvata", "utile_0y": None, "utile_1y": None,
            "utile": float(D(r["utile"])) if r["utile"] != "" else None,
            "ricavi": float(D(r["ricavi"])) if r["ricavi"] != "" else None}


MAX_COMPARABILI = 5
DURATA_CACHE_COMPARABILI = 6 * 3600          # i comparabili cambiano poco: un'ora di lavoro (6 chiamate a Yahoo) si fa ogni sei ore al massimo
_cache_comparabili: dict[str, tuple[float, list[dict]]] = {}


def _comparabili_in_cache(simbolo: str) -> list[dict] | None:
    """I comparabili già cercati di recente (None se non ci sono): leggerli non costa nessuna chiamata a Yahoo."""
    nota = _cache_comparabili.get(simbolo)
    return nota[1] if nota and time.monotonic() - nota[0] < DURATA_CACHE_COMPARABILI else None


async def _comparabili(m, simbolo: str, cerca: bool = True) -> list[dict]:
    """Prezzo e utili attesi dei titoli che Yahoo consiglia come simili (al massimo 5), già con P/E forward e PEG annuale.
    Un titolo che non risponde si salta; se Yahoo sospende l'accesso ci si ferma. Mai un errore: al peggio, elenco vuoto.
    Con `cerca=False` non si chiama Yahoo (sono circa 6 chiamate, e il limite è di 30 al minuto): si usano solo quelli in cache."""
    gia = _comparabili_in_cache(simbolo)
    if gia is not None:
        return gia
    if not cerca:
        return []
    ora = time.monotonic()
    righe: list[dict] = []
    try:
        for altro in [x for x in await m.yahoo.simili(simbolo) if x != simbolo][:MAX_COMPARABILI]:
            try:
                dati = await m.yahoo.per_comparabile(altro)
            except ErroreFornitore as e:
                if e.limite:
                    break
                continue
            righe.append(peg_valore_teorico.riga_comparabile({k: (float(v) if isinstance(v, Decimal) else v) for k, v in dati.items()}))
    except ErroreFornitore:
        return []
    if righe:                                   # un elenco vuoto non si tiene: potrebbe essere un errore passeggero
        _cache_comparabili[simbolo] = (ora, righe)
    return righe


async def _stima_da_yahoo(m, simbolo: str, cerca_comparabili: bool = True) -> dict | None:
    """Le stime di oggi da Yahoo (senza salvarle), con l'utile atteso dell'anno in corso e del prossimo: servono alla crescita
    attesa. Se Yahoo non risponde (o ha sospeso l'accesso) si torna None e si usa la stima salvata dall'app."""
    if not m.yahoo.attivo:
        return None
    try:
        stime = await m.yahoo.stime(simbolo)
    except ErroreFornitore:
        return None
    p = stime.anno_di_riferimento(oggi())
    if p is None or (p.utile is None and p.ricavi is None):
        return None

    def utile(chiave: str) -> float | None:
        periodo = stime.periodi.get(chiave)
        return float(periodo.utile) if periodo and periodo.utile is not None else None
    eps_per_anno = {periodo.fine.year: float(periodo.utile) for chiave in ("0y", "+1y")
                    if (periodo := stime.periodi.get(chiave)) and periodo.fine and periodo.utile is not None}
    prossimo = stime.periodi.get("+1y")
    o = stime.obiettivi
    return {"comparabili": await _comparabili(m, simbolo, cerca_comparabili),
            "periodo": p.periodo, "fine": p.fine.isoformat() if p.fine else "", "giorno": oggi().isoformat(),
            "analisti": p.analisti, "origine": "yahoo", "utile_0y": utile("0y"), "utile_1y": utile("+1y"),
            "utile": float(p.utile) if p.utile is not None else None,
            "ricavi": float(p.ricavi) if p.ricavi is not None else None,
            # per il blocco «PEG e valore teorico»: la crescita di Yahoo è in decimale, qui diventa % (un solo punto di conversione)
            "analisti_1y": prossimo.analisti if prossimo else None, "eps_per_anno": eps_per_anno,
            "crescita_5_anni_pct": peg_valore_teorico.decimale_in_pct(float(stime.crescita_5_anni_decimale)) if stime.crescita_5_anni_decimale is not None else None,
            "obiettivi": None if o is None else {k: (float(v) if v is not None else None) for k, v in
                                                 (("media", o.media), ("mediana", o.mediana), ("minimo", o.minimo), ("massimo", o.massimo))} | {"analisti": o.analisti}}


def _segna_comparabili(scheda: dict, simbolo: str, cerca: bool) -> dict:
    """Se i comparabili non sono stati cercati (e non erano in cache) lo dice alla pagina: lei li chiede con una seconda lettura
    (`?comparabili=1`), così la scheda compare subito e i comparabili arrivano dopo. Un server vecchio non manda il segno."""
    if not cerca and scheda.get("peg_valore_teorico") and _comparabili_in_cache(simbolo) is None:
        scheda["comparabili_in_arrivo"] = True
    return scheda


async def _scheda_yahoo(m, s: dict, scelte: dict | None, cerca: bool, prezzo_salvato: float | None = None, margine: str = "") -> dict:
    """La scheda di un'azione che non è alla SEC (europea, ADR con 20-F), con bilanci, prezzo e stime di Yahoo.

    I bilanci restano nella loro valuta. Se il prezzo è in un'altra valuta (o il titolo è un ADR e il numero di azioni dei
    bilanci non torna con la capitalizzazione di Yahoo) i rapporti prezzo/bilancio non si calcolano e la scheda lo dice: niente
    conversioni e niente stime mie. Per un titolo non in portafoglio (`s['id']` vuoto) il prezzo si legge ora e non si salva."""
    simbolo = s["simbolo"]
    try:
        dati = await m.yahoo.bilanci(simbolo)
    except ErroreFornitore as e:
        return controllo.non_disponibile(s, f"Yahoo non risponde ({e}). Riprova tra poco.")
    if not dati:
        return controllo.non_disponibile(s, f"Non trovo bilanci per «{simbolo}»: né alla SEC né su Yahoo. Il controllo vale per le azioni "
                                            "(non per ETF, oro o cripto); per un titolo non USA scrivi la sigla con la borsa, per esempio SAP.DE.")
    s = dict(s)
    valuta_bilanci = dati.get("valuta") or ""
    prezzo, valuta_prezzo, avvisi = prezzo_salvato, s.get("valuta", "") if prezzo_salvato is not None else "", []
    if prezzo_salvato is None:
        try:
            dettagli = await m.yahoo.dettagli(simbolo)
            prezzo, valuta_prezzo = float(dettagli.quotazione.prezzo), dettagli.valuta
            s["nome"] = dettagli.nome or s["nome"]
        except ErroreFornitore:
            prezzo = None
    if s.get("id") is None:
        try:
            s["paese"], s["settore"] = await m.yahoo.profilo(simbolo)
        except ErroreFornitore:
            pass
    try:
        dm = await m.yahoo.dati_di_mercato(simbolo, oggi())
    except ErroreFornitore:
        dm = None
    stessa_valuta = bool(prezzo) and bool(valuta_prezzo) and (not valuta_bilanci or valuta_prezzo == valuta_bilanci)
    capitalizzazione = float(dm.capitalizzazione) if stessa_valuta and dm and dm.capitalizzazione else None
    if prezzo and valuta_bilanci and valuta_prezzo and not stessa_valuta:
        avvisi.append(f"Il prezzo è in {valuta_prezzo} ma i bilanci sono in {valuta_bilanci}: non li confronto (niente conversioni), "
                      "quindi capitalizzazione, P/E e PEG non sono calcolabili.")
        prezzo = None
    stima = await _stima_da_yahoo(m, simbolo, cerca) if stessa_valuta else None
    sintesi = bilanci_yahoo.ultimi_12_mesi(dati)
    azioni = sintesi["azioni"] if sintesi else None
    if stessa_valuta and prezzo and azioni and capitalizzazione and abs(prezzo * azioni / capitalizzazione - 1) > 0.15:
        avvisi.append("Il numero di azioni dei bilanci non torna con la capitalizzazione di Yahoo (può essere un ADR, che rappresenta più azioni "
                      "o una frazione): uso la capitalizzazione di Yahoo e non calcolo P/E e PEG, perché gli utili attesi potrebbero essere "
                      "per un'altra unità.")
        stima = None
    elif stessa_valuta and prezzo and not capitalizzazione:
        avvisi.append("Yahoo non dà la capitalizzazione: non la ricostruisco dal numero di azioni dei bilanci (potrebbe essere sbagliata).")
    if s.get("id") is None:
        nuove = valore_equo_semplice.leggi({"margine": margine} if margine != "" else {})
        scelte = {"margine": float(nuove["margine"]) if nuove.get("margine") is not None else None}
    scheda = controllo.costruisci(s, None, prezzo, stima, oggi(), scelte, yahoo=dati, capitalizzazione=capitalizzazione, avvisi=avvisi)
    if scheda.get("fonti") and s.get("id") is None:
        scheda["fonti"][-1] = "Prezzo: letto ora da Yahoo Finance (il titolo non è nel tuo portafoglio, quindi non è salvato)."
    return _segna_comparabili(scheda, simbolo, cerca)


@router.get("/api/controllo/{strumento_id}")
async def controlla_titolo(strumento_id: int, request: Request, comparabili: int = 0):
    return await _misurata(f"#{strumento_id}", mercato(request), _controlla_titolo(strumento_id, request, comparabili))


async def _controlla_titolo(strumento_id: int, request: Request, comparabili: int = 0):
    """La scheda di controllo di un'azione USA (posseduta o in valutazione). I comparabili (molte chiamate a Yahoo) si cercano
    solo con `?comparabili=1`; senza, ci sono solo se già in cache e la scheda lo segnala con `comparabili_in_arrivo`."""
    m = mercato(request)
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "Il titolo")
        riga_prezzo = una(con, "SELECT prezzo FROM prezzi_attuali WHERE strumento_id = ?", strumento_id)
        stima = _stima_salvata(con, strumento_id)
    if s["classe"] == "azione" and s["fonte"] == "yahoo" and s["simbolo"]:       # azione europea: bilanci da Yahoo, non dalla SEC
        prezzo_salvato = float(D(riga_prezzo["prezzo"])) if riga_prezzo and riga_prezzo["prezzo"] else None
        with apri() as con:
            scelte = valore_equo_semplice.carica(con, strumento_id)
        return await _scheda_yahoo(m, s, scelte, bool(comparabili), prezzo_salvato=prezzo_salvato)
    if s["classe"] != "azione" or s["fonte"] != "finnhub" or s["valuta"] != "USD" or not s["simbolo"]:
        return controllo.non_disponibile(s, "Il controllo vale per le azioni (USA dalla SEC, le altre da Yahoo). "
                                            "Per ETF, oro e cripto non esiste.")
    try:
        fatti = await m.sec.fatti(s["simbolo"], bilanci_sec.CONCETTI)
    except ErroreFornitore as e:
        return controllo.non_disponibile(s, f"La SEC non risponde ({e}). Riprova tra poco.")
    cerca = bool(comparabili)
    stima = await _stima_da_yahoo(m, s["simbolo"], cerca) or stima          # prima Yahoo (ha anche la crescita attesa), poi quella salvata
    prezzo = float(D(riga_prezzo["prezzo"])) if riga_prezzo and riga_prezzo["prezzo"] else None
    with apri() as con:
        scelte = valore_equo_semplice.carica(con, strumento_id)
    return _segna_comparabili(controllo.costruisci(s, fatti, prezzo, stima, oggi(), scelte), s["simbolo"], cerca)


RISERVA_YAHOO = 16          # il precarico parte con almeno 16 chiamate libere su 30 e non prende tutto il limite ai prezzi


async def precarica(app, attesa: float = 8) -> None:
    """Dopo l'avvio, in background: legge la scheda (comparabili compresi) delle azioni che hai in portafoglio, un titolo alla volta.
    Così bilanci, simili e comparabili sono già in cache quando apri il Controllo. Parte dopo `attesa` secondi, per lasciare
    ai prezzi il limite di Yahoo (30 chiamate al minuto) nei primi istanti; un errore su un titolo non ferma gli altri."""
    try:
        await asyncio.sleep(attesa)
        with apri() as con:
            ids = [r["id"] for r in con.execute(
                "SELECT s.id FROM strumenti s WHERE s.classe = 'azione' AND s.simbolo <> '' "
                "AND EXISTS (SELECT 1 FROM operazioni o WHERE o.strumento_id = s.id) ORDER BY s.id")]
        richiesta = SimpleNamespace(app=app)               # le letture vogliono solo `request.app.state.mercato`
        inizio = time.monotonic()
        limite = mercato(richiesta).yahoo._limite
        for strumento_id in ids:
            while limite.liberi() < RISERVA_YAHOO:         # una scheda con i comparabili usa ~6 chiamate: si lascia il resto ai prezzi
                await asyncio.sleep(2)
            try:
                await _controlla_titolo(strumento_id, richiesta, 1)
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("Precarico del Controllo: titolo #%s saltato", strumento_id)
        log.info("Precarico del Controllo: %d titoli in %.1f s", len(ids), time.monotonic() - inizio)
    except asyncio.CancelledError:
        raise
    except Exception:
        log.exception("Precarico del Controllo non riuscito")


SIGLA_VALIDA = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")          # anche «1COV.DE» o «0700.HK»: la cifra iniziale è ammessa


@router.get("/api/controllo/sigla/{sigla}")
async def controlla_sigla(sigla: str, request: Request, margine: str = "", comparabili: int = 0):
    return await _misurata(sigla.strip().upper(), mercato(request), _controlla_sigla(sigla, request, margine, comparabili))


async def _controlla_sigla(sigla: str, request: Request, margine: str = "", comparabili: int = 0):
    """La scheda di controllo di un'azione USA che NON è nel portafoglio, cercata per sigla (per esempio OMGX).

    Non scrive niente: il prezzo si chiede a Finnhub, le stime a Yahoo, il profilo (settore e paese) a Yahoo se è attivo.
    Il margine del valore equo (per un titolo in perdita) arriva dall'indirizzo (`?margine=12`) e non viene salvato: per un
    titolo che non è negli investimenti non c'è una riga dove tenerlo."""
    m = mercato(request)
    sigla = sigla.strip().upper()
    s = {"id": None, "nome": sigla, "sigla": sigla, "simbolo": sigla, "classe": "azione", "fonte": "finnhub", "valuta": "USD",
         "settore": "", "paese": "", "nota_libera": ""}
    if not SIGLA_VALIDA.match(sigla):
        return controllo.non_disponibile(s, "Scrivi la sigla di un'azione, per esempio OMGX, MSFT o SAP.DE.")
    try:
        fatti = await m.sec.fatti(sigla, bilanci_sec.CONCETTI)
    except ErroreFornitore as e:
        return controllo.non_disponibile(s, f"La SEC non risponde ({e}). Riprova tra poco.")
    if not fatti:
        # La SEC non ha la società (europea, o ADR che deposita il 20-F): si provano i bilanci di Yahoo, dichiarandolo nella scheda.
        if m.yahoo.attivo:
            return await _scheda_yahoo(m, s | {"fonte": "yahoo"}, None, bool(comparabili), margine=margine)
        return controllo.non_disponibile(s, f"Non trovo bilanci SEC per «{sigla}»: il controllo vale per le azioni (non per ETF o cripto). "
                                            "Per i titoli fuori dagli USA serve Yahoo, spento nel file .env.")
    s["nome"] = fatti.get("nome") or sigla
    prezzo = None
    if m.finnhub.attivo:
        try:
            quota = await m.finnhub.quotazione(sigla)
            prezzo = float(quota.prezzo) if quota else None
        except ErroreFornitore:
            prezzo = None
    cerca = bool(comparabili)
    stima = await _stima_da_yahoo(m, sigla, cerca)
    if m.yahoo.attivo:
        try:
            s["paese"], s["settore"] = await m.yahoo.profilo(sigla)
        except ErroreFornitore:
            pass
    nuove = valore_equo_semplice.leggi({"margine": margine} if margine != "" else {})
    scelte = {"margine": float(nuove["margine"]) if nuove.get("margine") is not None else None}
    scheda = controllo.costruisci(s, fatti, prezzo, stima, oggi(), scelte)
    if scheda.get("fonti"):
        scheda["fonti"][-1] = "Prezzo: letto ora da Finnhub (il titolo non è nel tuo portafoglio, quindi non è salvato)."
    return _segna_comparabili(scheda, sigla, cerca)


@router.put("/api/controllo/{strumento_id}/scelte")
async def salva_scelte(strumento_id: int, dati: dict = Body(...)):
    """Salva il margine netto futuro scelto per il valore equo di un titolo in perdita; un campo vuoto = nessuna scelta."""
    nuove = valore_equo_semplice.leggi(dati)
    with apri() as con:
        trova(con, "strumenti", strumento_id, "Il titolo")
        if "margine" in nuove:
            valore_equo_semplice.salva(con, strumento_id, nuove["margine"])
    return {"ok": True}
