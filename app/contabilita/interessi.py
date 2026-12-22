"""Interessi dei conti (dati versione 34): attesi mese per mese contro quelli incassati, maturati nel mese in corso,
interessi da registrare per la carta «Da fare» e avviso quando il tasso garantito sta per finire.

Il calcolo degli attesi è una stima (ipotesi di lavoro, non la formula della banca): per ogni giorno del mese saldo di
fine giornata × tasso annuo lordo in vigore quel giorno / 365; se il conto accredita al netto si toglie la ritenuta del
26%. Gli interessi del mese M si aspettano nel giorno `interessi_giorno` del mese dopo (fino al 15) o dello stesso mese
(dal 16 in poi, per le banche che pagano a fine mese).
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from app.db import tutte
from app.portafoglio.calcoli import tasso_in_vigore
from app.util import ZERO

RITENUTA = Decimal("0.26")
GIORNI_ANNO = Decimal(365)
GIORNI_DA_REGISTRARE = 15          # dopo l'accredito la riga resta in «Da fare» per questi giorni
FINESTRA_PRIMA, FINESTRA_DOPO = 7, 14   # un movimento di interessi in questa finestra attorno all'accredito conta per il mese
PREAVVISO_TASSO = 14               # giorni prima della fine del tasso garantito in cui compare l'avviso
MESI_MOSTRATI = 6
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre",
        "novembre", "dicembre"]


def _mese_dopo(anno: int, mese: int) -> tuple[int, int]:
    return (anno + 1, 1) if mese == 12 else (anno, mese + 1)


def _giorno_nel_mese(anno: int, mese: int, giorno: int) -> date:
    return date(anno, mese, min(giorno, calendar.monthrange(anno, mese)[1]))


def accredito(anno: int, mese: int, giorno: int) -> date:
    """Data in cui si aspettano gli interessi del mese (anno, mese)."""
    if giorno <= 15:
        return _giorno_nel_mese(*_mese_dopo(anno, mese), giorno)
    return _giorno_nel_mese(anno, mese, giorno)


def e_interesse(m: dict) -> bool:
    """Movimento di interessi: classificato così, oppure entrata non classificata con «interess» nella descrizione."""
    return m["natura"] == "interessi" or (not m["natura"] and m["importo_cent"] > 0 and "interess" in (m["descrizione"] or "").lower())


class _Saldi:
    """Saldo di fine giornata di un conto, dai suoi movimenti."""

    def __init__(self, movimenti: list[dict]) -> None:
        self.per_giorno: dict[str, int] = {}
        for m in movimenti:
            self.per_giorno[m["data"][:10]] = self.per_giorno.get(m["data"][:10], 0) + m["importo_cent"]
        self.date = sorted(self.per_giorno)

    def maturati(self, conto: dict, dal: date, al: date) -> Decimal:
        """Interessi lordi dal giorno `dal` al giorno `al` compresi."""
        saldo = sum(v for g, v in self.per_giorno.items() if g < dal.isoformat())
        totale = ZERO
        giorno = dal
        while giorno <= al:
            saldo += self.per_giorno.get(giorno.isoformat(), 0)
            tasso = tasso_in_vigore(conto, giorno)
            if tasso and saldo > 0:
                totale += Decimal(saldo) / 100 * tasso / 100 / GIORNI_ANNO
            giorno += timedelta(days=1)
        return totale


def _netto(conto: dict, lordo: Decimal) -> Decimal:
    return lordo * (1 - RITENUTA) if conto.get("interessi_netti", 1) else lordo


def _arrotonda(x: Decimal) -> float:
    return float(x.quantize(Decimal("0.01")))


def per_conto(conto: dict, movimenti: list[dict], oggi: date) -> dict:
    """Interessi di un conto con un tasso: maturati nel mese in corso e, per gli ultimi mesi chiusi, attesi e incassati."""
    saldi = _Saldi(movimenti)
    giorno_acc = conto.get("interessi_giorno")
    inizio_mese = oggi.replace(day=1)
    maturati = _netto(conto, saldi.maturati(conto, inizio_mese, oggi)) if saldi.date else ZERO
    mesi = []
    if saldi.date:
        primo = date.fromisoformat(saldi.date[0])
        anno, mese = oggi.year, oggi.month
        for _ in range(MESI_MOSTRATI):
            anno, mese = (anno - 1, 12) if mese == 1 else (anno, mese - 1)
            dal = date(anno, mese, 1)
            al = _giorno_nel_mese(anno, mese, 31)
            if al < primo:
                break
            attesi = _netto(conto, saldi.maturati(conto, max(dal, primo), al))
            riga = {"anno": anno, "mese": mese, "nome": f"{MESI[mese - 1]} {anno}", "attesi": _arrotonda(attesi),
                    "accredito": None, "incassati": None, "differenza": None,
                    # i movimenti del conto partono a metà mese: gli attesi contano solo da lì
                    "dati_dal": primo.isoformat() if primo > dal else None}
            if giorno_acc:
                quando = accredito(anno, mese, giorno_acc)
                da, a = quando - timedelta(days=FINESTRA_PRIMA), quando + timedelta(days=FINESTRA_DOPO)
                incassati = sum((Decimal(m["importo_cent"]) / 100 for m in movimenti
                                 if e_interesse(m) and da.isoformat() <= m["data"][:10] <= a.isoformat()), ZERO)
                riga["accredito"] = quando.isoformat()
                if quando <= oggi:
                    riga["incassati"] = float(incassati)
                    riga["differenza"] = _arrotonda(incassati - attesi) if incassati else None
            mesi.append(riga)
    tasso = tasso_in_vigore(conto, oggi)
    return {"conto_id": conto["id"], "nome": conto["nome"], "tasso": float(tasso) if tasso is not None else None,
            "tasso_fino_al": conto.get("tasso_fino_al") or "", "interessi_giorno": giorno_acc,
            "interessi_netti": bool(conto.get("interessi_netti", 1)),
            "maturati_mese": _arrotonda(maturati), "mesi": mesi}


def da_registrare(dati: dict, oggi: date) -> dict | None:
    """L'ultimo mese il cui accredito è arrivato (da non più di GIORNI_DA_REGISTRARE giorni) senza interessi registrati."""
    for r in dati["mesi"]:
        if not r["accredito"]:
            return None
        quando = date.fromisoformat(r["accredito"])
        if quando > oggi:
            continue
        if (oggi - quando).days > GIORNI_DA_REGISTRARE or r["incassati"] or r["attesi"] < 0.01:
            return None
        return {"conto_id": dati["conto_id"], "conto": dati["nome"], "anno": r["anno"], "mese": r["mese"],
                "periodo": r["nome"], "accredito": r["accredito"], "stimati": r["attesi"]}
    return None


def avviso_tasso(conto: dict, oggi: date) -> dict | None:
    """Il tasso garantito finisce entro PREAVVISO_TASSO giorni (o è già finito) e non c'è un nuovo tasso dopo quella data."""
    fino = conto.get("tasso_fino_al") or ""
    if not fino or not conto.get("tasso"):
        return None
    fine = date.fromisoformat(fino)
    if oggi < fine - timedelta(days=PREAVVISO_TASSO):
        return None
    if conto.get("tasso_nuovo") and (conto.get("tasso_dal") or "") > fino:
        return None                           # il nuovo tasso è già scritto
    return {"conto_id": conto["id"], "conto": conto["nome"], "fino_al": fino, "scaduto": oggi > fine,
            "tasso": float(tasso_in_vigore(conto, oggi) or 0)}


def riepilogo(con: sqlite3.Connection, oggi: date) -> dict:
    """Tutti i conti con un tasso: interessi, righe per «Da fare» e avvisi sul tasso."""
    conti = tutte(con, "SELECT * FROM conti WHERE tasso <> '' OR tasso_nuovo <> '' ORDER BY nome COLLATE NOCASE")
    elenco, registrare, avvisi = [], [], []
    for c in conti:
        movimenti = tutte(con, "SELECT data, importo_cent, natura, descrizione FROM movimenti WHERE conto_id = ? ORDER BY data, id",
                          c["id"])
        dati = per_conto(c, movimenti, oggi)
        elenco.append(dati)
        if (r := da_registrare(dati, oggi)):
            registrare.append(r)
        if (a := avviso_tasso(c, oggi)):
            avvisi.append(a)
    return {"oggi": oggi.isoformat(), "ritenuta_pct": float(RITENUTA * 100), "conti": elenco,
            "da_registrare": registrare, "avvisi_tasso": avvisi}
