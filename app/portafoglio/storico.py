"""Storico giornaliero del patrimonio: salvataggio di oggi e ricostruzione dei giorni mancanti."""
from __future__ import annotations

import logging
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from app.portafoglio import calcoli
from app.db import apri, tutte, una
from app.fornitori import ErroreFornitore
from app.fornitori.coingecko import GIORNI_STORICO
from app.util import D, ZERO, arrotonda, da_cent, in_cent, oggi, testo_dec, virgola

log = logging.getLogger("patrimonio")

COLONNE_CLASSE = {"azione": "azioni_cent", "etf": "etf_cent", "cripto": "cripto_cent",
                  "obbligazione": "obbligazioni_cent"}
TOLLERANZA_TITOLI = 7       # fine settimana e festività: vale l'ultima chiusura, entro 7 giorni
TOLLERANZA_CRIPTO = 2


def scrivi(con: sqlite3.Connection, giorno: str, liquidita_cent: int, per_classe_cent: dict[str, int],
           completo: bool, origine: str) -> None:
    valori = {colonna: per_classe_cent.get(classe, 0) for classe, colonna in COLONNE_CLASSE.items()}
    totale = liquidita_cent + sum(valori.values())
    con.execute("""
        INSERT OR REPLACE INTO storico
            (data, totale_cent, liquidita_cent, azioni_cent, etf_cent, cripto_cent, obbligazioni_cent, completo, origine)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (giorno, totale, liquidita_cent, valori["azioni_cent"], valori["etf_cent"],
         valori["cripto_cent"], valori["obbligazioni_cent"], int(completo), origine))


def salva_oggi(con: sqlite3.Connection, pan: dict) -> None:
    """Salva il valore di oggi. Un totale parziale non viene salvato; un dato in ritardo
    non sostituisce mai un dato completo già registrato."""
    if pan["parziale"]:
        return
    if not pan["conti"] and not pan["posizioni"]:
        return                      # niente da registrare finché l'app è vuota
    completo = not pan["dati_vecchi"]
    if not completo:
        esistente = con.execute("SELECT completo FROM storico WHERE data = ?", (pan["oggi"],)).fetchone()
        if esistente and esistente["completo"]:
            return
    scrivi(con, pan["oggi"], in_cent(D(pan["liquidita"])),
           {classe: in_cent(D(valore)) for classe, valore in pan["per_classe"].items()},
           completo, "live")


def leggi(con: sqlite3.Connection, dal: date | None) -> list[dict]:
    righe = tutte(con, "SELECT * FROM storico WHERE data >= ? ORDER BY data",
                  dal.isoformat() if dal else "0000-00-00")
    return [{"data": r["data"], "totale": r["totale_cent"] / 100, "completo": bool(r["completo"]),
             "origine": r["origine"],
             # Il totale diviso per classe (stessi nomi di «ripartizione»): serve al grafico «Per classe».
             "classi": {"liquidita": r["liquidita_cent"] / 100,
                        **{classe: r[colonna] / 100 for classe, colonna in COLONNE_CLASSE.items()}}}
            for r in righe]


def variazioni(con: sqlite3.Connection, totale: Decimal, giorno: date) -> list[dict]:
    """Variazione del patrimonio nel mese e nell'anno in corso, versamenti e prelievi compresi.

    Il confronto è con l'ultimo valore registrato prima dell'inizio del periodo; se lo storico
    comincia dopo, con il suo primo valore (`intero` è falso). Un periodo senza valori
    precedenti a oggi non compare.
    """
    esito = []
    for ident, inizio in (("mese", giorno.replace(day=1)), ("anno", giorno.replace(month=1, day=1))):
        riferimento = una(con, "SELECT data, totale_cent FROM storico WHERE data < ? ORDER BY data DESC LIMIT 1",
                          inizio.isoformat())
        intero = riferimento is not None
        if not intero:
            riferimento = una(con, "SELECT data, totale_cent FROM storico WHERE data < ? ORDER BY data LIMIT 1",
                              giorno.isoformat())
        if not riferimento:
            continue
        base = da_cent(riferimento["totale_cent"])
        differenza = totale - base
        esito.append({"id": ident, "dal": riferimento["data"], "intero": intero, "variazione": virgola(differenza),
                      "variazione_pct": virgola(differenza / base * 100) if base > 0 else None})
    return esito


def mesi(con: sqlite3.Connection) -> list[dict]:
    """Mese per mese: quanto è cambiato il patrimonio e quanto di questo è merito del mercato.

    Per ogni mese si confronta l'ultimo valore dello storico con quello di fine mese precedente
    (nel primo mese dello storico, con il suo primo valore: `intero` è falso). L'effetto mercato
    è la variazione degli investimenti meno gli acquisti netti (acquisti − vendite) registrati
    nel periodo; i versamenti netti sono il resto della variazione: stipendio, spese, rettifiche
    e acquisti pagati con soldi non registrati. Il rendimento approssimato divide l'effetto mercato
    per gli investimenti iniziali più metà degli acquisti netti.
    """
    righe = tutte(con, """SELECT data, totale_cent,
                          azioni_cent + etf_cent + cripto_cent + obbligazioni_cent AS inv_cent
                          FROM storico ORDER BY data""")
    if len(righe) < 2:
        return []
    strumenti = {s["id"]: s for s in tutte(con, "SELECT * FROM strumenti")}
    acquisti = sorted((o["data"], (1 if o["tipo"] == "acquisto" else -1) * calcoli.totale_operazione_eur(
        strumenti[o["strumento_id"]], o)) for o in tutte(con, "SELECT * FROM operazioni WHERE tipo <> 'trasferimento'")
        if o["strumento_id"] in strumenti)
    primo = date.fromisoformat(righe[0]["data"])
    ultimo = date.fromisoformat(righe[-1]["data"])
    esito = []
    anno, mese = primo.year, primo.month
    while (anno, mese) <= (ultimo.year, ultimo.month):
        inizio = date(anno, mese, 1)
        fine_mese = (date(anno + (mese == 12), mese % 12 + 1, 1)) - timedelta(days=1)
        prima = [r for r in righe if r["data"] < inizio.isoformat()]
        nel_mese = [r for r in righe if inizio.isoformat() <= r["data"] <= fine_mese.isoformat()]
        if nel_mese:
            partenza = prima[-1] if prima else nel_mese[0]
            arrivo = nel_mese[-1]
            if arrivo["data"] > partenza["data"]:
                netti = sum((v for d, v in acquisti if partenza["data"] < d <= arrivo["data"]), ZERO)
                variazione = da_cent(arrivo["totale_cent"] - partenza["totale_cent"])
                mercato = da_cent(arrivo["inv_cent"] - partenza["inv_cent"]) - netti
                base = da_cent(partenza["inv_cent"]) + netti / 2
                esito.append({
                    "mese": f"{anno:04d}-{mese:02d}", "dal": partenza["data"], "al": arrivo["data"],
                    "intero": bool(prima), "totale": virgola(da_cent(arrivo["totale_cent"])),
                    "variazione": virgola(variazione), "mercato": virgola(mercato),
                    "versamenti": virgola(variazione - mercato), "acquisti_netti": virgola(netti),
                    "rendimento_pct": virgola(mercato / base * 100) if base > 0 else None})
        anno, mese = (anno + (mese == 12), mese % 12 + 1)
    return esito[::-1]


def _ultimo(valori: dict[str, object], giorno: date, tolleranza: int):
    """Il valore del giorno o, se manca, l'ultimo precedente entro `tolleranza` giorni."""
    for indietro in range(tolleranza + 1):
        v = valori.get((giorno - timedelta(days=indietro)).isoformat())
        if v is not None:
            return v
    return None


async def ricostruisci(m) -> None:
    """Riempie i giorni in cui l'app era spenta, dal primo giorno registrato fino a ieri.

    Usa le chiusure storiche, i cambi BCE e i saldi dei conti a quella data. I giorni per
    cui manca anche un solo prezzo restano vuoti: nessun valore viene inventato.
    """
    try:
        await _ricostruisci(m)
    except Exception:
        log.exception("Ricostruzione dello storico non riuscita")
        m.ricostruzione = {"stato": "errore"}
    await m.pubblica()


async def _ricostruisci(m) -> None:
    ieri = oggi() - timedelta(days=1)
    with apri() as con:
        righe = tutte(con, "SELECT data, completo, origine FROM storico")
        strumenti = tutte(con, "SELECT * FROM strumenti")
        operazioni = calcoli.operazioni_per_strumento(con)
        primo_movimento = con.execute("SELECT MIN(data) FROM movimenti").fetchone()[0]
    # Si parte dal primo movimento di un conto, anche se l'app ha cominciato a salvare i valori dopo.
    inizi = [r["data"] for r in righe] + ([primo_movimento] if primo_movimento else [])
    if not inizi:
        m.ricostruzione = {"stato": "completata", "ricostruiti": 0, "vuoti": 0, "motivi": []}
        return
    primo = date.fromisoformat(min(inizi))
    buoni = {r["data"] for r in righe if r["completo"]}
    mancanti = [g for g in calcoli.giorni_tra(primo, ieri) if g.isoformat() not in buoni]
    if not mancanti:
        m.ricostruzione = {"stato": "completata", "ricostruiti": 0, "vuoti": 0, "motivi": []}
        return
    m.ricostruzione = {"stato": "in_corso", "giorni": len(mancanti)}
    await m.pubblica()

    # Quantità possedute in ciascun giorno mancante.
    posseduti: dict[int, dict[str, object]] = {}
    for s in strumenti:
        ops = operazioni.get(s["id"], [])
        if not ops:
            continue
        for g in mancanti:
            try:
                q = calcoli.carico(s, ops, fino_a=g.isoformat()).quantita
            except Exception:
                q = ZERO
            if q > 0:
                posseduti.setdefault(s["id"], {})[g.isoformat()] = q
    per_id = {s["id"]: s for s in strumenti}
    motivi: list[str] = []

    # Chiusure storiche: si scarica solo ciò che non è già in archivio.
    for sid, giorni in posseduti.items():
        s = per_id[sid]
        if s["fonte"] == "manuale":
            continue
        tolleranza = TOLLERANZA_CRIPTO if s["classe"] == "cripto" else TOLLERANZA_TITOLI
        primo_g, ultimo_g = date.fromisoformat(min(giorni)), date.fromisoformat(max(giorni))
        with apri() as con:
            note = {r["data"]: r["prezzo"] for r in tutte(
                con, "SELECT data, prezzo FROM chiusure WHERE strumento_id = ?", sid)}
        if all(_ultimo(note, date.fromisoformat(g), tolleranza) is not None for g in giorni):
            continue
        dal = primo_g - timedelta(days=10)
        try:
            if s["fonte"] == "finnhub":
                if not m.twelvedata.attivo:
                    motivi.append(f"{s['nome']}: serve la chiave Twelve Data per i prezzi storici")
                    continue
                nuove = await m.twelvedata.chiusure(s["simbolo"], dal, ultimo_g)
            elif s["fonte"] == "yahoo":
                if not m.yahoo.attivo:
                    motivi.append(f"{s['nome']}: Yahoo Finance è disattivato nel file .env")
                    continue
                nuove = await m.yahoo.chiusure(s["simbolo"], dal, ultimo_g)
            elif s["fonte"] == "kraken":
                nuove = await m.kraken.chiusure(s["simbolo"], dal)
            else:
                giorni_indietro = (oggi() - dal).days + 1
                if (oggi() - primo_g).days > GIORNI_STORICO:
                    motivi.append(f"{s['nome']}: CoinGecko fornisce solo gli ultimi {GIORNI_STORICO} giorni")
                nuove = await m.coingecko.chiusure(s["simbolo"], giorni_indietro)
        except ErroreFornitore as e:
            motivi.append(f"{s['nome']}: prezzi storici non scaricati ({e})")
            continue
        with apri() as con:
            for giorno, prezzo in nuove.items():
                con.execute("INSERT OR REPLACE INTO chiusure (strumento_id, data, prezzo) VALUES (?, ?, ?)",
                            (sid, giorno, testo_dec(prezzo)))

    # Cambi BCE per le valute estere possedute in quei giorni.
    valute = sorted({per_id[sid]["valuta"] for sid in posseduti if per_id[sid]["valuta"] != "EUR"})
    if valute:
        try:
            await m.scarica_cambi_bce(mancanti[0] - timedelta(days=10), mancanti[-1], valute)
        except ErroreFornitore as e:
            motivi.append(f"Cambi storici non scaricati ({e})")

    ricostruiti = 0
    with apri() as con:
        chiusure: dict[int, dict[str, str]] = {}
        for r in tutte(con, "SELECT strumento_id, data, prezzo FROM chiusure"):
            chiusure.setdefault(r["strumento_id"], {})[r["data"]] = r["prezzo"]
        cambi: dict[str, dict[str, str]] = {}
        for r in tutte(con, "SELECT valuta, data, tasso FROM cambi"):
            cambi.setdefault(r["valuta"], {})[r["data"]] = r["tasso"]
        for g in mancanti:
            giorno = g.isoformat()
            per_classe: dict[str, int] = {}
            completo = True
            for sid, giorni in posseduti.items():
                q = giorni.get(giorno)
                if q is None:
                    continue
                s = per_id[sid]
                if s["fonte"] == "manuale":
                    r = con.execute(
                        "SELECT prezzo FROM prezzi_manuali WHERE strumento_id = ? AND data <= ? ORDER BY data DESC LIMIT 1",
                        (sid, giorno)).fetchone()
                    prezzo = r["prezzo"] if r else None
                else:
                    tolleranza = TOLLERANZA_CRIPTO if s["classe"] == "cripto" else TOLLERANZA_TITOLI
                    prezzo = _ultimo(chiusure.get(sid, {}), g, tolleranza)
                tasso = "1" if s["valuta"] == "EUR" else _ultimo(cambi.get(s["valuta"], {}), g, TOLLERANZA_TITOLI)
                if prezzo is None or tasso is None:
                    completo = False
                    break
                valore = arrotonda(q * D(prezzo) * calcoli.fattore(s) / D(tasso))
                per_classe[s["classe"]] = per_classe.get(s["classe"], 0) + in_cent(valore)
            if not completo:
                continue
            liquidita = con.execute("SELECT COALESCE(SUM(importo_cent), 0) FROM movimenti WHERE data <= ?",
                                    (giorno,)).fetchone()[0]
            scrivi(con, giorno, liquidita, per_classe, True, "ricostruito")
            ricostruiti += 1

    m.ricostruzione = {"stato": "completata", "ricostruiti": ricostruiti,
                       "vuoti": len(mancanti) - ricostruiti, "motivi": motivi[:10]}
    if ricostruiti or motivi:
        log.warning("Storico: %d giorni ricostruiti, %d rimasti vuoti", ricostruiti, len(mancanti) - ricostruiti)
