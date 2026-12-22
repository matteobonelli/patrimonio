"""Ultimi dodici mesi (TTM) dai fatti depositati alla SEC: solo calcolo, nessuna rete.

I moduli 10-Q danno i flussi (ricavi, flusso di cassa...) solo da inizio anno, e il 10-K solo per l'anno intero: gli
ultimi 12 mesi si ricostruiscono come «ultimo anno fiscale + da inizio anno ad oggi − lo stesso periodo dell'anno
prima». Se l'ultimo documento è un 10-K, gli ultimi 12 mesi coincidono con l'anno fiscale. Se manca un pezzo, il valore
resta vuoto: non si inventa nulla.

I saldi (debito, cassa) sono quelli alla fine dell'ultimo periodo. Sono CALCOLI dai prospetti, non dati dichiarati dalle
aziende: chi li mostra deve dirlo."""
from __future__ import annotations

from datetime import date, timedelta

# Concetti US-GAAP, in ordine di preferenza: aziende diverse chiamano in modo diverso la stessa voce.
RICAVI = ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax",
          "RevenueFromContractWithCustomerIncludingAssessedTax", "SalesRevenueNet", "SalesRevenueGoodsNet")
FLUSSO_OPERATIVO = ("NetCashProvidedByUsedInOperatingActivities", "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations")
INVESTIMENTI = ("PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets", "PaymentsForCapitalImprovements")
COMPENSI = ("ShareBasedCompensation", "AllocatedShareBasedCompensationExpense")
UTILE_OPERATIVO = ("OperatingIncomeLoss",)
AMMORTAMENTI = ("DepreciationDepletionAndAmortization", "DepreciationAndAmortization",
                "DepreciationAmortizationAndAccretionNet", "DepreciationAmortizationAndOther")
DEBITO_TOTALE = ("LongTermDebt",)                        # già comprende la parte in scadenza entro l'anno
DEBITO_LUNGO = ("LongTermDebtNoncurrent", "LongTermDebtAndCapitalLeaseObligations")      # solo la parte oltre l'anno
DEBITO_BREVE = ("LongTermDebtCurrent", "LongTermDebtAndCapitalLeaseObligationsCurrent", "DebtCurrent", "ShortTermBorrowings")
CASSA = ("CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents",
         "CashAndCashEquivalentsAndShortTermInvestments")
AZIONI_DILUITE = ("WeightedAverageNumberOfDilutedSharesOutstanding",)
AZIONI_COPERTINA = "dei:EntityCommonStockSharesOutstanding"
UTILE_NETTO = ("NetIncomeLoss", "ProfitLoss")
UTILE_PER_AZIONE = ("EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted")

# Tutti i concetti da chiedere al fornitore.
CONCETTI = tuple(dict.fromkeys(RICAVI + FLUSSO_OPERATIVO + INVESTIMENTI + COMPENSI + UTILE_OPERATIVO + AMMORTAMENTI
                               + DEBITO_TOTALE + DEBITO_LUNGO + DEBITO_BREVE + CASSA + AZIONI_DILUITE
                               + UTILE_NETTO + UTILE_PER_AZIONE))

# Durate (giorni tra inizio e fine del periodo): intervalli larghi per gli anni di 52/53 settimane.
_ANNO = (350, 380)
_PARZIALE = (80, 290)       # trimestre, semestre o nove mesi
_TRIMESTRE = (80, 100)
_NOVE_MESI = (260, 290)
TOLLERANZA = 10             # giorni di scarto accettati per riconoscere «lo stesso periodo un anno prima»


def _d(testo: str) -> date:
    return date.fromisoformat(testo[:10])


def _durata(f: dict) -> int:
    return (_d(f["fine"]) - _d(f["inizio"])).days


def _flussi(serie: list[dict]) -> list[dict]:
    """Solo i periodi con inizio e fine, uno per periodo (vale il deposito più recente)."""
    migliori: dict[tuple[str, str], dict] = {}
    for f in serie:
        if f.get("inizio") and f.get("fine"):
            chiave = (f["inizio"], f["fine"])
            if chiave not in migliori or f.get("depositato", "") >= migliori[chiave].get("depositato", ""):
                migliori[chiave] = f
    return list(migliori.values())


def _vicino(candidati: list[dict], fine: date) -> dict | None:
    """Il periodo che finisce più vicino a `fine`, entro la tolleranza."""
    ok = [f for f in candidati if abs((_d(f["fine"]) - fine).days) <= TOLLERANZA]
    return min(ok, key=lambda f: abs((_d(f["fine"]) - fine).days)) if ok else None


def _ttm(serie: list[dict], fine: str) -> float | None:
    """Ultimi 12 mesi di un flusso che finiscono alla data `fine`, o None se manca un pezzo."""
    flussi = _flussi(serie)
    fine_d = _d(fine)
    anni = [f for f in flussi if _ANNO[0] <= _durata(f) <= _ANNO[1]]
    intero = next((f for f in anni if f["fine"] == fine), None)
    if intero:
        return intero["valore"]
    parziali = [f for f in flussi if f["fine"] == fine and _PARZIALE[0] <= _durata(f) <= _PARZIALE[1]]
    if not parziali:
        return None
    corrente = max(parziali, key=_durata)
    # L'anno fiscale che finisce subito prima dell'inizio del periodo corrente.
    anno = _vicino(anni, _d(corrente["inizio"]) - timedelta(days=1))
    # Lo stesso periodo (stessa durata) dell'anno prima.
    prima = _vicino([f for f in flussi if abs(_durata(f) - _durata(corrente)) <= TOLLERANZA], fine_d - timedelta(days=365))
    if not anno or not prima:
        return None
    return anno["valore"] + corrente["valore"] - prima["valore"]


def _fine_ultima(serie: list[dict]) -> str | None:
    """L'ultima data di fine per cui si riescono a calcolare gli ultimi 12 mesi."""
    for fine in sorted({f["fine"] for f in _flussi(serie) if _durata(f) >= _PARZIALE[0]}, reverse=True):
        if _ttm(serie, fine) is not None:
            return fine
    return None


def _valore_ttm(serie: dict, nomi: tuple[str, ...], fine: str) -> tuple[float | None, str | None]:
    for nome in nomi:
        if nome in serie and (v := _ttm(serie[nome], fine)) is not None:
            return v, nome
    return None, None


def _saldo(serie: dict, nomi: tuple[str, ...], fine: str) -> float | None:
    """Il saldo di fine periodo (periodi senza inizio) più vicino a `fine`."""
    for nome in nomi:
        saldi = [f for f in serie.get(nome, []) if not f.get("inizio")]
        trovato = _vicino(saldi, _d(fine))
        if trovato:
            return trovato["valore"]
    return None


def _confronto_azioni(serie: list[dict], fine: str) -> tuple[float | None, float | None]:
    """Azioni diluite medie dell'ultimo periodo e dello stesso periodo un anno prima (periodo più breve disponibile)."""
    flussi = [f for f in _flussi(serie) if f["fine"] == fine and _durata(f) >= _PARZIALE[0]]
    if not flussi:
        return None, None
    corrente = min(flussi, key=_durata)
    prima = _vicino([f for f in _flussi(serie) if abs(_durata(f) - _durata(corrente)) <= TOLLERANZA],
                    _d(fine) - timedelta(days=365))
    return corrente["valore"], prima["valore"] if prima else None


def _azioni_in_circolazione(serie: list[dict]) -> tuple[float | None, int, str | None]:
    """Le azioni in copertina all'ultimo deposito. Con più classi (stesso deposito) si sommano; ritorna anche quante classi."""
    voci = [f for f in serie if not f.get("inizio")]
    if not voci:
        return None, 0, None
    ultimo = max(f["fine"] for f in voci)
    dello_stesso_giorno = [f for f in voci if f["fine"] == ultimo]
    deposito = max(f.get("depositato", "") for f in dello_stesso_giorno)
    classi = [f for f in dello_stesso_giorno if f.get("depositato", "") == deposito]
    return sum(f["valore"] for f in classi), len(classi), ultimo


def _ttm_anno_prima(serie: dict, nome: str | None, fine: str) -> float | None:
    """Gli ultimi 12 mesi di un concetto, un anno prima di `fine` (None se manca il concetto o un pezzo)."""
    if not nome:
        return None
    prima = _vicino(_flussi(serie[nome]), _d(fine) - timedelta(days=365))
    return _ttm(serie[nome], prima["fine"]) if prima else None


def ultimi_12_mesi(fatti: dict) -> dict | None:
    """Dai fatti della SEC (vedi `Sec.fatti`) i valori degli ultimi 12 mesi, tutti in dollari o azioni (None se mancano).

    Chiavi: `fine` (ultimo periodo coperto), `tipo` («ttm» o «annuale»), `ricavi`, `ricavi_prima`, `operativo`, `investimenti`,
    `sbc`, `utile_operativo`, `ammortamenti`, `debito`, `cassa`, `azioni_diluite`, `azioni_diluite_prima`, `azioni`
    (in circolazione, dalla copertina), `classi_azioni`, `fine_azioni`. None se non si trova nemmeno un periodo."""
    serie = fatti.get("serie") or {}
    # L'ultimo periodo coperto: tra tutti i nomi possibili dei ricavi e del flusso di cassa vince quello con i dati più
    # recenti (un'azienda può aver smesso di usare un nome anni fa, per esempio «Revenues» dopo il 2018).
    fine = max((f for f in (_fine_ultima(serie[n]) for n in RICAVI + FLUSSO_OPERATIVO if n in serie) if f), default=None)
    if not fine:
        return None
    r: dict = {"fine": fine}
    r["ricavi"], nome_ricavi = _valore_ttm(serie, RICAVI, fine)
    # Ricavi di un anno prima per la crescita: stesso concetto, fine di un anno prima.
    r["ricavi_prima"] = _ttm_anno_prima(serie, nome_ricavi, fine)
    concetti_usati = {}
    for chiave, nomi in (("operativo", FLUSSO_OPERATIVO), ("investimenti", INVESTIMENTI), ("sbc", COMPENSI),
                         ("utile_operativo", UTILE_OPERATIVO), ("ammortamenti", AMMORTAMENTI), ("utile_netto", UTILE_NETTO)):
        r[chiave], concetti_usati[chiave] = _valore_ttm(serie, nomi, fine)
    # Utile operativo e utile netto di un anno prima: servono a confrontare quanto crescono (l'utile è «vero»?).
    r["utile_operativo_prima"] = _ttm_anno_prima(serie, concetti_usati["utile_operativo"], fine)
    r["utile_netto_prima"] = _ttm_anno_prima(serie, concetti_usati["utile_netto"], fine)
    # Il tipo: «annuale» se l'ultimo periodo è un anno fiscale intero, «ttm» se ricostruito con i trimestri.
    r["tipo"] = "ttm"
    if nome_ricavi:
        r["tipo"] = "annuale" if any(f["fine"] == fine and _ANNO[0] <= _durata(f) <= _ANNO[1] for f in _flussi(serie[nome_ricavi])) else "ttm"
    debito = _saldo(serie, DEBITO_TOTALE, fine)
    if debito is None and (lungo := _saldo(serie, DEBITO_LUNGO, fine)) is not None:
        debito = lungo + (_saldo(serie, DEBITO_BREVE, fine) or 0)
    r["debito"], r["cassa"] = debito, _saldo(serie, CASSA, fine)
    r["azioni_diluite"] = r["azioni_diluite_prima"] = None
    for nome in AZIONI_DILUITE:
        if nome in serie:
            r["azioni_diluite"], r["azioni_diluite_prima"] = _confronto_azioni(serie[nome], fine)
            break
    r["azioni"], r["classi_azioni"], r["fine_azioni"] = _azioni_in_circolazione(serie.get(AZIONI_COPERTINA, []))
    return r


# ------------------------------------------------------------------ crescita degli utili (solo informativa)

def trimestri(serie: list[dict]) -> dict[str, float]:
    """I singoli trimestri di un flusso, per data di fine. I primi tre di ogni anno si leggono dai 10-Q; il quarto non è
    depositato da solo: è l'anno fiscale meno i primi nove mesi (stesso inizio). Se manca un pezzo, quel trimestre manca."""
    flussi = _flussi(serie)
    r = {f["fine"]: f["valore"] for f in flussi if _TRIMESTRE[0] <= _durata(f) <= _TRIMESTRE[1]}
    for anno in (f for f in flussi if _ANNO[0] <= _durata(f) <= _ANNO[1] and f["fine"] not in r):
        nove = next((f for f in flussi if f["inizio"] == anno["inizio"] and _NOVE_MESI[0] <= _durata(f) <= _NOVE_MESI[1]), None)
        if nove:
            r[anno["fine"]] = anno["valore"] - nove["valore"]
    return r


def _trimestre_vicino(trim: dict[str, float], fine: date, tolleranza: int = TOLLERANZA) -> tuple[str, float] | None:
    ok = [(g, v) for g, v in trim.items() if abs((_d(g) - fine).days) <= tolleranza]
    return min(ok, key=lambda x: abs((_d(x[0]) - fine).days)) if ok else None


def _crescita_pct(ora: float, prima: float | None) -> float | None:
    """Variazione % tra due periodi di utile. Con una base nulla o negativa, o con un periodo attuale in perdita, la percentuale
    non ha senso (da utile a perdita sarebbe sotto -100%) e si lascia vuota."""
    if prima is None or prima <= 0 or ora < 0:
        return None
    return (ora / prima - 1) * 100


def utili_trimestrali(fatti: dict, nomi: tuple[str, ...] = UTILE_NETTO) -> dict | None:
    """Utile netto dell'ultimo trimestre contro lo stesso trimestre dell'anno prima, e lo stesso confronto per il trimestre
    prima: serve a dire se la crescita accelera o rallenta. None se mancano i trimestri. Chiavi: `fine`, `utile`,
    `utile_anno_prima`, `crescita_pct` (None se la base non è positiva), e gli stessi per il trimestre precedente
    (`prec_*`). Con `nomi=RICAVI` la stessa funzione dà i ricavi trimestrali (le chiavi si chiamano comunque `utile...`)."""
    serie = fatti.get("serie") or {}
    for nome in nomi:
        trim = trimestri(serie.get(nome, []))
        if not trim:
            continue
        fine = max(trim)
        corrente_prima = _trimestre_vicino(trim, _d(fine) - timedelta(days=365))
        prec = _trimestre_vicino(trim, _d(fine) - timedelta(days=91), 15)
        r = {"concetto": nome, "fine": fine, "utile": trim[fine], "utile_anno_prima": corrente_prima[1] if corrente_prima else None,
             "prec_fine": prec[0] if prec else None, "prec_utile": prec[1] if prec else None, "prec_utile_anno_prima": None}
        r["crescita_pct"] = _crescita_pct(trim[fine], r["utile_anno_prima"])
        if prec:
            p_prima = _trimestre_vicino(trim, _d(prec[0]) - timedelta(days=365))
            r["prec_utile_anno_prima"] = p_prima[1] if p_prima else None
        r["prec_crescita_pct"] = _crescita_pct(r["prec_utile"], r["prec_utile_anno_prima"]) if prec else None
        return r
    return None


def utile_per_azione(fatti: dict) -> dict | None:
    """Utile per azione diluito degli ultimi 12 mesi contro i 12 mesi di un anno prima (somma dei periodi: è una stima, perché
    il numero di azioni cambia nel tempo). None se non si trova. Chiavi: `fine`, `eps`, `eps_prima`, `crescita_pct`."""
    serie = fatti.get("serie") or {}
    for nome in UTILE_PER_AZIONE:
        if nome not in serie:
            continue
        fine = _fine_ultima(serie[nome])
        if not fine:
            continue
        eps = _ttm(serie[nome], fine)
        anno_prima = _vicino(_flussi(serie[nome]), _d(fine) - timedelta(days=365))
        eps_prima = _ttm(serie[nome], anno_prima["fine"]) if anno_prima else None
        return {"concetto": nome, "fine": fine, "eps": eps, "eps_prima": eps_prima,
                "crescita_pct": _crescita_pct(eps, eps_prima) if eps is not None else None}
    return None
