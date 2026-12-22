"""Obbligazioni: date delle cedole, convenzioni dei giorni e rateo.

Il calcolo automatico vale per obbligazioni in euro a tasso fisso con periodi cedolari regolari: le date delle
cedole si ricavano dalla scadenza andando indietro di 12/frequenza mesi. Per gli altri casi il rateo si scrive
a mano nell'operazione e la valorizzazione giornaliera lo segnala come non determinabile.
"""
from __future__ import annotations

import calendar
from datetime import date
from decimal import Decimal

from app.util import D, ZERO

CONVENZIONI = ("ACT/ACT", "ACT/360", "ACT/365", "30E/360")
FREQUENZE = (1, 2, 4, 12)
CENTO = Decimal(100)


def _sposta_mesi(giorno: date, mesi: int, giorno_rif: int) -> date:
    """Stessa data `mesi` mesi prima o dopo; se il mese è più corto si usa l'ultimo giorno."""
    totale = giorno.year * 12 + giorno.month - 1 + mesi
    anno, mese = divmod(totale, 12)
    ultimo = calendar.monthrange(anno, mese + 1)[1]
    return date(anno, mese + 1, min(giorno_rif, ultimo))


def periodo_cedolare(giorno: date, scadenza: date, frequenza: int) -> tuple[date, date] | None:
    """(cedola precedente, cedola successiva) che contengono `giorno`, con precedente <= giorno < successiva.
    None se `giorno` non è prima della scadenza o la frequenza non è valida."""
    if frequenza not in FREQUENZE or giorno >= scadenza:
        return None
    passo = 12 // frequenza
    successiva, k = scadenza, 0
    while True:
        k += 1
        precedente = _sposta_mesi(scadenza, -passo * k, scadenza.day)
        if precedente <= giorno:
            return precedente, successiva
        successiva = precedente


def giorni_30e360(da: date, a: date) -> int:
    return 360 * (a.year - da.year) + 30 * (a.month - da.month) + (min(a.day, 30) - min(da.day, 30))


def frazione(convenzione: str, da: date, a: date, fine_periodo: date, frequenza: int) -> Decimal:
    """Frazione d'anno maturata tra `da` e `a` (moltiplicata poi per la cedola annua)."""
    if convenzione == "ACT/ACT":         # ICMA: giorni effettivi sui giorni effettivi del periodo, diviso la frequenza
        return Decimal((a - da).days) / Decimal((fine_periodo - da).days) / Decimal(frequenza)
    if convenzione == "ACT/360":
        return Decimal((a - da).days) / Decimal(360)
    if convenzione == "ACT/365":
        return Decimal((a - da).days) / Decimal(365)
    if convenzione == "30E/360":
        return Decimal(giorni_30e360(da, a)) / Decimal(360)
    raise ValueError(f"Convenzione dei giorni sconosciuta: {convenzione}")


def motivo_non_determinabile(strumento: dict) -> str | None:
    """Perché il rateo di questo strumento non si può calcolare da soli; None se si può."""
    if strumento.get("valuta") != "EUR":
        return "il calcolo automatico vale solo per obbligazioni in euro"
    if not (strumento.get("cedola_pct") or "").strip():
        return "manca la cedola annua"
    if not (strumento.get("scadenza") or "").strip():
        return "manca la scadenza"
    if int(strumento.get("frequenza") or 0) not in FREQUENZE:
        return "manca la frequenza delle cedole"
    if strumento.get("convenzione") not in CONVENZIONI:
        return "manca la convenzione dei giorni"
    return None


def e_obbligazione(strumento: dict) -> bool:
    return strumento.get("classe") == "obbligazione" and bool((strumento.get("cedola_pct") or "").strip())


def rateo_per_cento(strumento: dict, giorno: date) -> Decimal | None:
    """Rateo maturato al `giorno` per 100 di valore nominale. None se non determinabile; 0 dopo la scadenza."""
    if motivo_non_determinabile(strumento):
        return None
    scadenza = date.fromisoformat(strumento["scadenza"])
    if giorno >= scadenza:
        return ZERO
    frequenza = int(strumento["frequenza"])
    periodo = periodo_cedolare(giorno, scadenza, frequenza)
    if periodo is None:
        return None
    precedente, successiva = periodo
    return D(strumento["cedola_pct"]) * frazione(strumento["convenzione"], precedente, giorno, successiva, frequenza)


def rateo(strumento: dict, quantita: Decimal, giorno: date, fattore: Decimal) -> Decimal | None:
    """Rateo in valuta per `quantita` (valore nominale se lo strumento è quotato in percentuale)."""
    per_cento = rateo_per_cento(strumento, giorno)
    if per_cento is None:
        return None
    return quantita * fattore * per_cento


def cedole_tra(strumento: dict, dal: date, al: date) -> list[date]:
    """Date di stacco delle cedole comprese tra `dal` (escluso) e `al` (incluso)."""
    if motivo_non_determinabile(strumento):
        return []
    scadenza = date.fromisoformat(strumento["scadenza"])
    passo = 12 // int(strumento["frequenza"])
    date_cedole, k = [], 0
    while True:
        g = _sposta_mesi(scadenza, -passo * k, scadenza.day)
        if g <= dal:
            break
        if g <= al:
            date_cedole.append(g)
        k += 1
    return sorted(date_cedole)
