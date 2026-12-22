"""Chiusura del mese guidata: nel mese in corso, una lista di controllo per chiudere
il mese prima. Le voci si spuntano da sole quando l'app vede la cosa fatta; ognuna si può anche segnare a mano.

- Estratti: uno per conto, fatto se l'estratto di quel conto è stato importato da inizio mese (la data si annota in
  `impostazioni`, chiave `estratto_importato_<conto>`, a ogni importazione).
- Controllo col broker: fatto se l'ultimo controllo è di questo mese, dopo l'ultima importazione, e tutto tornava.
- Categorie (dal 2/12/2026): fatto se nessuna entrata o uscita libera del mese chiuso è senza categoria.
- Resoconto del mese chiuso: lo si segna aprendolo.
- Fasce: fatto se tutte le asset class di «Tutto il patrimonio» sono nella zona verde.
- TER: fatto se nessun fondo posseduto è senza TER.
- Copia esterna: fatto se è accesa, l'ultima copia ha al massimo 3 giorni ed è stata provata (aperta in sola lettura)
  questo mese con successo (dal 2/12/2026).
Le voci segnate a mano stanno in `impostazioni`, chiave `chiusura_<anno-mese>` (lista in JSON). Nessuna migrazione.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date

from app.db import una
from app.util import ErroreDati

from . import categorie, resoconto, struttura
from .interessi import MESI
from .motore import Archivio
from .proiezione import costi_correnti
from .quadratura import CHIAVE as CHIAVE_CONTROLLO

PREFISSO_ESTRATTO = "estratto_importato_"
GIORNI_COPIA = 3


def _leggi(con: sqlite3.Connection, chiave: str) -> str | None:
    r = una(con, "SELECT valore FROM impostazioni WHERE chiave = ?", chiave)
    return r["valore"] if r else None


def _scrivi(con: sqlite3.Connection, chiave: str, valore: str) -> None:
    con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, valore))


def annota_estratto(con: sqlite3.Connection, conto_id: int | None, oggi: date) -> None:
    """Chiamata dall'importazione di un estratto: ricorda il giorno in cui il conto è stato aggiornato dalla banca."""
    if conto_id:
        _scrivi(con, PREFISSO_ESTRATTO + str(conto_id), oggi.isoformat())


def _mese_chiuso(oggi: date) -> tuple[int, int]:
    return (oggi.year - 1, 12) if oggi.month == 1 else (oggi.year, oggi.month - 1)


def _segnate(con: sqlite3.Connection, mese: str) -> list[str]:
    try:
        valore = json.loads(_leggi(con, "chiusura_" + mese) or "[]")
    except ValueError:
        return []
    return [str(x) for x in valore] if isinstance(valore, list) else []


def _it(iso: str) -> str:
    a, m, g = iso[:10].split("-")
    return f"{g}/{m}/{a}"


def calcola(con: sqlite3.Connection, a: Archivio, stato_copia: dict) -> dict:
    oggi = a.oggi
    anno, mese = _mese_chiuso(oggi)
    chiave, nome = f"{anno:04d}-{mese:02d}", f"{MESI[mese - 1]} {anno}"
    primo = date(oggi.year, oggi.month, 1).isoformat()
    voci = []

    def voce(ident: str, titolo: str, auto: bool, testo: str, azione: str) -> None:
        voci.append({"id": ident, "titolo": titolo, "auto": auto, "testo": testo, "azione": azione})

    importazioni = []
    for c in sorted(a.conti.values(), key=lambda c: c["id"]):
        quando = _leggi(con, PREFISSO_ESTRATTO + str(c["id"]))
        fatto = bool(quando and quando >= primo)
        if fatto:
            importazioni.append(quando)
        voce(f"estratto:{c['id']}", f"Importa l'estratto di {c['nome']}", fatto,
             f"importato il {_it(quando)}" if fatto else f"con i movimenti fino a fine {MESI[mese - 1]}", "estratti")

    try:
        controllo = json.loads(_leggi(con, CHIAVE_CONTROLLO) or "null")
    except ValueError:
        controllo = None
    soglia = max([primo, *importazioni])
    if not controllo or controllo.get("giorno", "") < soglia:
        testo, fatto = ("dopo aver importato gli estratti" if importazioni or not controllo
                        else f"l'ultimo è del {_it(controllo['giorno'])}"), False
    elif controllo.get("differenze"):
        n = controllo["differenze"]
        testo, fatto = ("una differenza" if n == 1 else f"{n} differenze") + " nell'ultimo controllo", False
    else:
        testo, fatto = f"tutto tornava il {_it(controllo['giorno'])}", True
    voce("controllo", "Fai il controllo col broker", fatto, testo, "strumenti")

    fine_mese = resoconto._ultimo_giorno(anno, mese).isoformat()
    senza = len(categorie.senza_categoria(con, f"{chiave}-01", fine_mese))
    voce("categorie", "Dai una categoria ai movimenti", senza == 0,
         (("un movimento" if senza == 1 else f"{senza} movimenti") + f" di {MESI[mese - 1]} senza categoria") if senza
         else f"tutti i movimenti di {MESI[mese - 1]} hanno una categoria", "movimenti")

    voce("resoconto", f"Leggi il resoconto di {MESI[mese - 1]}", False, "si spunta aprendolo", "resoconto")

    p = struttura.perimetro(con, "tutto")
    serie = a.serie(p, dal=oggi)
    fasce = resoconto._fasce(con, a, p, serie[-1] if serie else None)
    fuori = [x["nome"] for x in (fasce or {}).get("classi", []) if x["zona"] and x["zona"] != "verde"]
    voce("fasce", "Controlla le asset class", not fuori,
         ("fuori dalla zona verde: " + ", ".join(fuori)) if fuori else "tutte nella zona verde", "ribilanciamento")

    mancanti = costi_correnti(a, p)["ter_mancanti"]
    voce("ter", "Scrivi il TER dei fondi", not mancanti,
         ("manca: " + ", ".join(mancanti)) if mancanti else "tutti i fondi hanno il TER", "strumenti")

    giorni = stato_copia.get("giorni")
    prova = stato_copia.get("prova") or {}
    azione = "dati"
    if not stato_copia.get("attiva"):
        testo, fatto = "la copia esterna è spenta", False
    elif stato_copia.get("errore") or giorni is None or giorni > GIORNI_COPIA:
        testo, fatto = "l'ultima copia esterna non è recente", False
    else:
        # dal 2/12/2026 la copia va anche provata (aperta in sola lettura) una volta al mese
        testo = "ultima copia esterna " + ("oggi" if giorni == 0 else f"{giorni} giorni fa" if giorni > 1 else "ieri")
        provata = prova.get("giorno", "") >= primo
        fatto = provata and bool(prova.get("riuscita"))
        if fatto:
            testo += f", provata il {_it(prova['giorno'])}"
        else:
            testo += ", l'ultima prova non è riuscita" if provata else ", da provare questo mese"
            azione = "prova"
    voce("copia", "Verifica la copia esterna", fatto, testo, azione)

    segnate = set(_segnate(con, chiave))
    for v in voci:
        v["a_mano"] = v["id"] in segnate and not v["auto"]
        v["fatto"] = v["auto"] or v["a_mano"]
    return {"mese": chiave, "nome": nome, "oggi": oggi.isoformat(), "voci": voci,
            "fatte": sum(1 for v in voci if v["fatto"]), "totale": len(voci)}


def segna(con: sqlite3.Connection, a: Archivio, ident: str, fatto: bool = True) -> None:
    """Segna (o toglie) a mano una voce della chiusura del mese chiuso."""
    ident = str(ident or "")
    validi = {"controllo", "categorie", "resoconto", "fasce", "ter", "copia"} | {f"estratto:{c}" for c in a.conti}
    if ident not in validi:
        raise ErroreDati("Voce della chiusura sconosciuta")
    anno, mese = _mese_chiuso(a.oggi)
    chiave = f"{anno:04d}-{mese:02d}"
    segnate = [x for x in _segnate(con, chiave) if x != ident] + ([ident] if fatto else [])
    _scrivi(con, "chiusura_" + chiave, json.dumps(segnate))
