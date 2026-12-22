"""Ultimi dodici mesi dai bilanci di Yahoo Finance, per le società che non depositano alla SEC (europee, molti ADR): solo calcolo.

Stessa forma di `bilanci_sec.ultimi_12_mesi`, così la scheda «Controllo» resta una sola. Ma i dati di Yahoo sono NON ufficiali e
più scarsi: circa 4 anni e 5 trimestri, con qualche buco. Perciò:
- i valori «ultimi 12 mesi» sono la somma di 4 trimestri consecutivi (o l'anno fiscale, se l'ultimo periodo è un anno intero);
- i 12 mesi di un anno prima si ricostruiscono solo se serve un anno fiscale intero: con 5 trimestri non si può altrimenti. Quando
  non si può, il confronto di crescita passa a «anno fiscale contro anno fiscale precedente» per TUTTE le voci insieme (mai un
  numeratore a 12 mesi e un denominatore d'anno fiscale), e la scheda lo dice (`base` = «anno_fiscale»);
- quello che manca resta None («non calcolabile»): non si riempie con stime."""
from __future__ import annotations

from datetime import date, timedelta

TOLLERANZA = 10          # giorni di scarto per riconoscere la stessa data di fine periodo
PASSO_TRIMESTRE = (70, 115)   # giorni tra due trimestri consecutivi
ANNO = (340, 390)        # giorni tra due anni fiscali consecutivi (o «un anno prima»)


def _d(testo: str) -> date:
    return date.fromisoformat(testo[:10])


def _serie(dati: dict, prefisso: str, tipo: str) -> list[dict]:
    return (dati.get("serie") or {}).get(prefisso + tipo, [])


def _vicino(punti: list[dict], giorno: date, tolleranza: int = TOLLERANZA) -> dict | None:
    ok = [p for p in punti if abs((_d(p["fine"]) - giorno).days) <= tolleranza]
    return min(ok, key=lambda p: abs((_d(p["fine"]) - giorno).days)) if ok else None


def _ttm(dati: dict, tipo: str, fine: date) -> float | None:
    """Gli ultimi 12 mesi di un flusso che finiscono a `fine`: il valore annuale di quella data, oppure la somma di 4 trimestri
    consecutivi (ognuno a circa 3 mesi dal precedente). None se manca un pezzo."""
    anno = _vicino(_serie(dati, "annual", tipo), fine)
    if anno:
        return anno["valore"]
    trimestri = _serie(dati, "quarterly", tipo)
    corrente = _vicino(trimestri, fine)
    if not corrente:
        return None
    somma, ultimo = corrente["valore"], _d(corrente["fine"])
    for _ in range(3):
        prima = next((p for p in reversed(trimestri) if PASSO_TRIMESTRE[0] <= (ultimo - _d(p["fine"])).days <= PASSO_TRIMESTRE[1]), None)
        if not prima:
            return None
        somma += prima["valore"]
        ultimo = _d(prima["fine"])
    return somma


def _fine_ultima(dati: dict) -> date | None:
    """L'ultima data per cui si calcolano i ricavi degli ultimi 12 mesi."""
    date_possibili = {_d(p["fine"]) for pref in ("annual", "quarterly") for p in _serie(dati, pref, "TotalRevenue")}
    for fine in sorted(date_possibili, reverse=True):
        if _ttm(dati, "TotalRevenue", fine) is not None:
            return fine
    return None


def _anni_fiscali(dati: dict, tipo: str) -> tuple[dict, dict] | None:
    """Gli ultimi due anni fiscali di un flusso (il più recente e il precedente), se sono davvero consecutivi."""
    annuali = _serie(dati, "annual", tipo)
    if len(annuali) < 2:
        return None
    ultimo, prima = annuali[-1], annuali[-2]
    return (ultimo, prima) if ANNO[0] <= (_d(ultimo["fine"]) - _d(prima["fine"])).days <= ANNO[1] else None


def _saldo(dati: dict, tipo: str, fine: date) -> float | None:
    """Il saldo di fine periodo più vicino a `fine` (trimestrale o annuale)."""
    p = _vicino(_serie(dati, "quarterly", tipo) + _serie(dati, "annual", tipo), fine)
    return p["valore"] if p else None


def ultimi_12_mesi(dati: dict) -> dict | None:
    """Dai bilanci di Yahoo (`Yahoo.bilanci`) i valori degli ultimi 12 mesi, nella stessa forma di `bilanci_sec.ultimi_12_mesi`.

    In più: `valuta` (quella dei bilanci), `base` («ttm» o «anno_fiscale»: su cosa si calcolano le crescite), `fine_anno_fiscale`
    e `confronto` = {voce: (ora, prima)} con le coppie da confrontare per le crescite, tutte sulla stessa base.
    None se non si trovano nemmeno i ricavi."""
    if not dati or not dati.get("serie"):
        return None
    fine = _fine_ultima(dati)
    if not fine:
        return None
    flussi = {"ricavi": "TotalRevenue", "operativo": "OperatingCashFlow", "investimenti": "CapitalExpenditure", "sbc": "StockBasedCompensation",
              "utile_operativo": "OperatingIncome", "utile_netto": "NetIncome"}
    r: dict = {"fine": fine.isoformat(), "valuta": dati.get("valuta") or "", "ammortamenti": None}
    for chiave, tipo in flussi.items():
        r[chiave] = _ttm(dati, tipo, fine)
    un_anno_prima = fine - timedelta(days=365)
    r["tipo"] = "annuale" if _vicino(_serie(dati, "annual", "TotalRevenue"), fine) else "ttm"
    # La base del confronto: 12 mesi contro 12 mesi di un anno prima, se i ricavi dell'anno prima si ricostruiscono.
    ricavi_prima = _ttm(dati, "TotalRevenue", un_anno_prima)
    confronto, anni = {}, _anni_fiscali(dati, "TotalRevenue")
    base = "ttm" if ricavi_prima is not None else "anno_fiscale"
    r["base"], r["fine_anno_fiscale"] = base, anni[0]["fine"] if anni else None
    for chiave, tipo in (("ricavi", "TotalRevenue"), ("utile_operativo", "OperatingIncome"), ("utile_netto", "NetIncome"), ("eps", "DilutedEPS")):
        if base == "ttm":
            confronto[chiave] = (_ttm(dati, tipo, fine), _ttm(dati, tipo, un_anno_prima))
        else:
            fiscali = _anni_fiscali(dati, tipo)
            confronto[chiave] = (fiscali[0]["valore"], fiscali[1]["valore"]) if fiscali and anni and fiscali[0]["fine"] == anni[0]["fine"] else (None, None)
    r["confronto"] = confronto
    # Le voci «un anno prima» che la scheda mostra a fianco: solo sulla base a 12 mesi, altrimenti vuote (non si mescolano le basi).
    r["ricavi_prima"], r["utile_operativo_prima"], r["utile_netto_prima"] = (
        (confronto[k][1] if base == "ttm" else None) for k in ("ricavi", "utile_operativo", "utile_netto"))
    r["debito"], r["cassa"] = _saldo(dati, "TotalDebt", fine), _saldo(dati, "CashAndCashEquivalents", fine)
    # Azioni diluite: ultimo periodo contro lo stesso periodo un anno prima (trimestre o anno), come per la SEC.
    ora, prima = _saldo(dati, "DilutedAverageShares", fine), _saldo(dati, "DilutedAverageShares", un_anno_prima)
    r["azioni_diluite"], r["azioni_diluite_prima"] = ora, prima if ora is not None else None
    azioni = _serie(dati, "quarterly", "OrdinarySharesNumber") + _serie(dati, "annual", "OrdinarySharesNumber")
    ultimo = max(azioni, key=lambda p: p["fine"]) if azioni else None
    r["azioni"], r["classi_azioni"], r["fine_azioni"] = (ultimo["valore"], 1, ultimo["fine"]) if ultimo else (None, 0, None)
    return r


def utile_per_azione(dati: dict, t: dict) -> dict | None:
    """Utile per azione diluito degli ultimi 12 mesi (somma dei trimestri, una stima) e la sua crescita sulla stessa base delle
    altre crescite. None se non c'è. Chiavi come `bilanci_sec.utile_per_azione`: `eps`, `eps_prima`, `crescita_pct`."""
    eps = _ttm(dati, "DilutedEPS", _d(t["fine"]))
    if eps is None:
        return None
    ora, prima = t["confronto"].get("eps", (None, None))
    crescita = None if ora is None or prima is None or prima <= 0 or ora < 0 else (ora / prima - 1) * 100
    return {"eps": eps, "eps_prima": prima, "crescita_pct": crescita}


def ricavi_trimestre(dati: dict, t: dict) -> dict | None:
    """Ricavi dell'ultimo trimestre contro lo stesso trimestre dell'anno prima (nelle chiavi di `bilanci_sec.utili_trimestrali`)."""
    trimestri = _serie(dati, "quarterly", "TotalRevenue")
    if not trimestri:
        return None
    ultimo = trimestri[-1]
    prima = _vicino(trimestri, _d(ultimo["fine"]) - timedelta(days=365), 15)
    if _d(ultimo["fine"]) < _d(t["fine"]) - timedelta(days=TOLLERANZA):
        return None
    return {"fine": ultimo["fine"], "utile": ultimo["valore"], "utile_anno_prima": prima["valore"] if prima else None}
