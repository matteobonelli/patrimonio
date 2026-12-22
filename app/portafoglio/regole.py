"""Ruoli delle posizioni, impostazioni di calcolo (aliquote, commissione, spread, avviso di pareggio) e avviso di pareggio
delle azioni singole.

Allocazione per ruolo, importo fisso, promemoria, note e stop/target sono stati tolti il 29/11/2026 (le loro tabelle restano);
il 30/11/2026 le impostazioni di proiezione, prova di stress, liquidità ferma, bollo e costo massimo del ribilanciamento
vecchio (i valori già salvati restano nella tabella e si ignorano)."""
from __future__ import annotations

import sqlite3
from decimal import Decimal

from app.db import tutte
from app.util import D, ZERO, ErroreDati, adesso, dec, iso, testo_dec, virgola

RUOLI = {
    "nucleo": "Nucleo",
    "emergenza": "Emergenza",
    "lungo_termine": "Lungo termine",
    "satellite": "Satellite",
    "obbligazioni": "Obbligazioni",
    "cripto": "Cripto",
}

# chiave: (etichetta, valore predefinito, intero)
IMPOSTAZIONI = {
    # Aliquote per il «netto se vendessi oggi» (scheda della posizione): verificale, cambiano con le leggi.
    "aliquota_azioni_etf": ("Imposta sulle plusvalenze di azioni, ETF ed ETC (%)", "26", False),
    "aliquota_obbligazioni": ("Imposta sulle plusvalenze di obbligazioni e titoli di Stato (%)", "12.5", False),
    "aliquota_cripto": ("Imposta sulle plusvalenze di cripto (%)", "33", False),
    # Commissione per ordine: «netto se vendessi oggi» e avviso di pareggio.
    "ribilancia_commissione_eur": ("Ribilanciamento: commissione per ogni ordine (€)", "1", False),
    # Per il «netto se vendessi oggi»: lo spread si paga a ogni operazione.
    "spread_cripto_pct": ("Spread di un'operazione su cripto (% del valore)", "0.8", False),
    "spread_titoli_pct": ("Spread di un'operazione su azioni ed ETF (% del valore)", "0", False),
    # Avviso facoltativo, spento di base. 1 = acceso.
    "avviso_pareggio_azioni": ("Avviso quando un'azione singola torna in pari (1 = acceso, 0 = spento)", "0", True),
}



# ------------------------------------------------------------ impostazioni

def leggi_impostazioni(con: sqlite3.Connection) -> dict[str, Decimal]:
    salvate = {r["chiave"]: r["valore"] for r in tutte(con, "SELECT chiave, valore FROM impostazioni")}
    return {k: D(salvate.get(k, predefinito)) for k, (_, predefinito, _) in IMPOSTAZIONI.items()}


def salva_impostazioni(con: sqlite3.Connection, valori: dict) -> None:
    nuove = {}
    for chiave, valore in (valori or {}).items():
        if chiave not in IMPOSTAZIONI:
            continue
        etichetta, _, intero = IMPOSTAZIONI[chiave]
        numero = dec(valore, etichetta, non_negativo=True)
        if intero and numero != numero.to_integral_value():
            raise ErroreDati(f"{etichetta}: deve essere un numero intero")
        nuove[chiave] = numero
    attuali = {**leggi_impostazioni(con), **nuove}
    for chiave in ("aliquota_azioni_etf", "aliquota_obbligazioni", "aliquota_cripto", "spread_cripto_pct", "spread_titoli_pct"):
        if attuali[chiave] > 100:
            raise ErroreDati(f"{IMPOSTAZIONI[chiave][0]}: non può superare 100")
    if attuali["avviso_pareggio_azioni"] > 1:
        raise ErroreDati(f"{IMPOSTAZIONI['avviso_pareggio_azioni'][0]}: scrivi 1 oppure 0")
    for chiave, numero in nuove.items():
        con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                       ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, testo_dec(numero)))


# ---------------------------------------------------------- avviso di pareggio

def avvisi_pareggio(con: sqlite3.Connection, posizioni: list[dict], imp: dict[str, Decimal]) -> list[dict]:
    """Le azioni singole tornate in pari: guadagno in euro, tolta la commissione di vendita, almeno zero.
    Il conto è in euro, quindi tiene conto anche del cambio. L'avviso segnato come visto non riappare
    finché il titolo non torna sotto il pari (allora si riarma)."""
    if imp.get("avviso_pareggio_azioni", ZERO) != 1:
        return []
    commissione = imp.get("ribilancia_commissione_eur", ZERO)
    visti = {r["strumento_id"] for r in tutte(con, "SELECT strumento_id FROM allarmi WHERE tipo = 'pareggio' AND visto = 1")}
    attivi = []
    for p in posizioni:
        if p["classe"] != "azione" or p["chiusa"] or p.get("guadagno_eur") is None:
            continue
        netto = D(str(p["guadagno_eur"])) - commissione
        if netto < 0:
            if p["id"] in visti:
                con.execute("DELETE FROM allarmi WHERE strumento_id = ? AND tipo = 'pareggio'", (p["id"],))
            continue
        if p["id"] in visti:
            continue
        attivi.append({"id": p["id"], "nome": p["nome"], "lato": "pareggio", "valuta": p["valuta"],
                       "prezzo": p["prezzo"], "quotazione": p["quotazione"], "soglia": None, "tipo_stop": None,
                       "trailing_pct": None, "avviso_storico": "", "massimo": None,
                       "guadagno_netto_eur": virgola(netto), "commissione_eur": virgola(commissione),
                       "nota": "", "stato": p["stato"]})
    return attivi


def segna_pareggio_visto(con: sqlite3.Connection, strumento_id: int) -> None:
    con.execute("DELETE FROM allarmi WHERE strumento_id = ? AND tipo = 'pareggio'", (strumento_id,))
    con.execute("""INSERT INTO allarmi (strumento_id, tipo, valore, nota, visto, creato_il)
                   VALUES (?, 'pareggio', '', '', 1, ?)""", (strumento_id, iso(adesso())))
