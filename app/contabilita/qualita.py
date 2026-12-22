"""Qualità dei dati: rileva i problemi e ne conserva lo stato scelto dall'utente.

Ogni problema ha una chiave stabile (tipo + oggetto): l'utente può segnarlo come verificato, archiviarlo o
riaprirlo; lo stato resta finché il problema esiste. Un problema che scompare da solo esce dall'elenco.
"""
from __future__ import annotations

import sqlite3
from datetime import date, timedelta

from app.db import tutte
from app.util import ZERO, ErroreDati, adesso, data_it, iso

from . import obbligazioni
from .motore import Archivio

STATI = ("aperta", "verificata", "archiviata")
GRAVITA = {"alta": 0, "media": 1, "bassa": 2}


def _ultime_sedute(oggi: date, quante: int = 5) -> list[date]:
    giorni, g = [], oggi - timedelta(days=1)
    while len(giorni) < quante:
        if g.weekday() < 5:
            giorni.append(g)
        g -= timedelta(days=1)
    return giorni


def rileva(archivio: Archivio, stato_mercato: dict | None = None) -> list[dict]:
    """Elenco dei problemi trovati adesso, dal più grave."""
    problemi: list[dict] = []
    oggi = archivio.oggi
    libro = archivio.libro()
    anomalie = list(archivio.anomalie)

    def aggiungi(chiave, gravita, area, titolo, testo, **altro):
        problemi.append({"chiave": chiave, "gravita": gravita, "area": area, "titolo": titolo, "testo": testo, **altro})

    detenuti: dict[int, list[int]] = {}
    for (sid, cid), pos in libro.items():
        if pos.quantita > 0:
            detenuti.setdefault(sid, []).append(cid)

    sedute = _ultime_sedute(oggi)
    for sid in detenuti:
        s = archivio.strumenti[sid]
        nome = s["nome"]
        prezzo, stato, fonte = archivio.prezzo(sid, oggi)
        if prezzo is None:
            aggiungi(f"prezzo_mancante:{sid}", "alta", "Quotazioni", f"{nome}: nessuna quotazione",
                     "Lo strumento non ha né prezzi né chiusure: non è contato nel valore del portafoglio. "
                     "Inserisci un prezzo manuale.", strumento_id=sid)
        elif stato == "stimato":
            aggiungi(f"prezzo_vecchio:{sid}", "media", "Quotazioni", f"{nome}: quotazione obsoleta",
                     f"Il valore usa {fonte}, troppo vecchio per essere considerato aggiornato.", strumento_id=sid)
        if s["fonte"] != "manuale":
            serie = archivio.chiusure.get(sid)
            mancanti = [g for g in sedute if not (serie and g.isoformat() in serie.date)]
            if s["classe"] != "cripto" and len(mancanti) >= 3:
                aggiungi(f"lacune_recenti:{sid}", "bassa", "Storico", f"{nome}: chiusure recenti mancanti",
                         f"Mancano {len(mancanti)} delle ultime 5 sedute nello storico (dal {data_it(mancanti[-1])}). "
                         "Lo storico si recupera da solo all'avvio; se resta così controlla la fonte.", strumento_id=sid)
        # copertura storica nei periodi di detenzione
        primo = min(libro[(sid, c)].primo_acquisto or oggi.isoformat() for c in detenuti[sid])
        serie = archivio.chiusure.get(sid)
        if s["fonte"] != "manuale" and (not serie or not serie.date or serie.date[0] > primo):
            dal = serie.date[0] if serie and serie.date else None
            aggiungi(f"copertura:{sid}", "bassa", "Storico", f"{nome}: storico incompleto",
                     f"Posseduto dal {data_it(primo)}, chiusure in archivio " + (f"solo dal {data_it(dal)}" if dal else "assenti")
                     + ": nei giorni scoperti il valore è stimato.", strumento_id=sid)
        if obbligazioni.e_obbligazione(s) or (s["classe"] == "obbligazione" and s["quotazione"] == "percentuale"):
            motivo = obbligazioni.motivo_non_determinabile(s)
            if motivo:
                aggiungi(f"rateo:{sid}", "media", "Obbligazioni", f"{nome}: rateo non determinabile",
                         f"Il rateo non si può calcolare: {motivo}. Completa i dati in Strumenti, oppure scrivi il "
                         "rateo a mano in ogni operazione.", strumento_id=sid)

    for a in anomalie:
        nome = archivio.strumenti[a["strumento_id"]]["nome"]
        comparto = archivio.comparti.get(a["comparto_id"], {}).get("nome", "")
        aggiungi(f"vendita_eccessiva:{a['operazione_id']}", "alta", "Contabilità", f"{nome}: vendita superiore al posseduto",
                 f"Il {data_it(a['data'])} nel comparto «{comparto}» si vendono più quote di quelle possedute.",
                 operazione_id=a["operazione_id"])

    # saldi negativi delle casse
    saldi: dict[int, object] = {}
    negativi: dict[int, tuple[str, object]] = {}
    movimenti = archivio.movimenti
    for i, m in enumerate(movimenti):
        saldi[m["conto_id"]] = saldi.get(m["conto_id"], 0) + m["importo_cent"]
        fine_giorno = i + 1 == len(movimenti) or movimenti[i + 1]["data"] != m["data"]
        if fine_giorno:                     # conta il saldo di fine giornata, non l'ordine dei movimenti nel giorno
            for k, cent in saldi.items():
                if cent < -1 and k not in negativi:
                    negativi[k] = (m["data"], cent)
    for k, (giorno, cent) in negativi.items():
        nome = archivio.conti[k]["nome"]
        attuale = saldi[k] < 0
        aggiungi(f"saldo_negativo:{k}", "alta" if attuale else "media", "Casse", f"{nome}: saldo negativo",
                 (f"Il saldo è negativo oggi ({cent / 100:.2f} € dal {data_it(giorno)})." if attuale else
                  f"Il saldo è andato sotto zero il {data_it(giorno)}: manca probabilmente un versamento o una data è sbagliata."),
                 conto_id=k)

    # operazioni senza comparto o con comparti spariti
    for o in archivio.operazioni:
        if o["comparto_id"] not in archivio.comparti:
            aggiungi(f"comparto:{o['id']}", "media", "Contabilità", "Operazione senza comparto",
                     f"L'operazione del {data_it(o['data'])} su {archivio.strumenti[o['strumento_id']]['nome']} non ha un comparto valido.",
                     operazione_id=o["id"])

    # cambi
    valute = {archivio.strumenti[sid]["valuta"] for sid in detenuti} - {"EUR"}
    for v in sorted(valute):
        cambio, stato = archivio.cambio(v, oggi)
        if cambio is None:
            aggiungi(f"cambio:{v}", "alta", "Quotazioni", f"Cambio {v}/EUR mancante", "Senza cambio gli strumenti in "
                     f"{v} non si possono valorizzare.")
        elif stato == "stimato":
            aggiungi(f"cambio_vecchio:{v}", "bassa", "Quotazioni", f"Cambio {v}/EUR non aggiornato",
                     "Si usa l'ultimo cambio BCE disponibile.")

    if not archivio.operazioni and not archivio.movimenti:
        aggiungi("dati_insufficienti", "bassa", "Contabilità", "Dati insufficienti",
                 "Non ci sono ancora movimenti né operazioni: gli indicatori non sono disponibili.")

    if stato_mercato:
        for a in stato_mercato.get("avvisi", []):
            aggiungi(f"fonte:{a.get('fonte')}", "media", "Sincronizzazione", a.get("fonte", "Fonte"), a.get("testo", ""))

    problemi.sort(key=lambda p: (GRAVITA[p["gravita"]], p["area"], p["titolo"]))
    return problemi


def elenco(con: sqlite3.Connection, archivio: Archivio, stato_mercato: dict | None = None) -> dict:
    stati = {r["chiave"]: r for r in tutte(con, "SELECT * FROM segnalazioni")}
    problemi = rileva(archivio, stato_mercato)
    for p in problemi:
        s = stati.get(p["chiave"])
        p["stato"] = s["stato"] if s else "aperta"
        p["nota"] = s["nota"] if s else ""
    conteggi = {stato: sum(1 for p in problemi if p["stato"] == stato) for stato in STATI}
    return {"problemi": problemi, "conteggi": conteggi,
            "aperti_gravi": sum(1 for p in problemi if p["stato"] == "aperta" and p["gravita"] == "alta")}


def imposta_stato(con: sqlite3.Connection, chiave: str, stato: str, nota: str = "") -> None:
    if stato not in STATI:
        raise ErroreDati("Stato della segnalazione non valido")
    if stato == "aperta" and not nota:
        con.execute("DELETE FROM segnalazioni WHERE chiave = ?", (chiave,))
        return
    con.execute("""INSERT INTO segnalazioni (chiave, stato, nota, aggiornata_il) VALUES (?, ?, ?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET stato = excluded.stato, nota = excluded.nota,
                   aggiornata_il = excluded.aggiornata_il""", (chiave, stato, nota[:500], iso(adesso())))
