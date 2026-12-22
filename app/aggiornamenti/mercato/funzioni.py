"""Funzioni semplici sui prezzi, senza rete: quali prezzi sono fermi, salvataggio di un prezzo o di un errore."""
from __future__ import annotations

from datetime import date, datetime

from app.fornitori import Quotazione
from app.util import adesso, da_iso, iso, ROMA, testo_dec
from .costanti import GIORNI_PREZZO_FERMO, GIORNI_PREZZO_MANUALE


def prezzi_fermi(posizioni: list[dict], ora: datetime) -> list[dict]:
    """Posizioni aperte il cui prezzo non si muove: dato automatico vecchio di più di 2 giorni (il fine
    settimana non conta: confronta con l'ultima chiusura, quindi basta lo stato «ritardo»), prezzo mancante,
    oppure prezzo manuale di oltre 30 giorni fa."""
    esito = []
    for p in posizioni:
        if p["chiusa"]:
            continue
        giorni = motivo = None
        if p["fonte"] == "manuale":
            if p["stato"] == "manuale" and p.get("data_manuale"):
                giorni = (ora.astimezone(ROMA).date() - date.fromisoformat(p["data_manuale"])).days
                if giorni > GIORNI_PREZZO_MANUALE:
                    motivo = "prezzo manuale da ricontrollare"
        elif p["stato"] == "non_disponibile":
            motivo = p.get("motivo") or "nessun prezzo disponibile"
        elif p["stato"] == "ritardo" and p.get("ora_scaricamento"):
            giorni = (ora - da_iso(p["ora_scaricamento"])).days
            if giorni > GIORNI_PREZZO_FERMO:
                motivo = "prezzo fermo"
        if motivo:
            esito.append({"id": p["id"], "nome": p["nome"], "fonte": p["fonte"], "giorni": giorni, "motivo": motivo})
    return esito


def salva_prezzo(con, strumento_id: int, q: Quotazione, mercato_aperto: bool) -> None:
    con.execute("""
        INSERT INTO prezzi_attuali (strumento_id, prezzo, chiusura_prec, ora_quotazione, ora_scaricamento, mercato_aperto, errore)
        VALUES (?, ?, ?, ?, ?, ?, NULL)
        ON CONFLICT(strumento_id) DO UPDATE SET prezzo = excluded.prezzo, chiusura_prec = excluded.chiusura_prec,
            ora_quotazione = excluded.ora_quotazione, ora_scaricamento = excluded.ora_scaricamento,
            mercato_aperto = excluded.mercato_aperto, errore = NULL""",
        (strumento_id, testo_dec(q.prezzo), testo_dec(q.chiusura_prec) if q.chiusura_prec else None,
         iso(q.ora), iso(adesso()), int(mercato_aperto)))


def salva_errore_prezzo(con, strumento_id: int, messaggio: str) -> None:
    """Annota il motivo senza toccare l'ultimo prezzo valido (che resta visibile col suo orario)."""
    con.execute("""
        INSERT INTO prezzi_attuali (strumento_id, errore) VALUES (?, ?)
        ON CONFLICT(strumento_id) DO UPDATE SET errore = excluded.errore""", (strumento_id, messaggio))
