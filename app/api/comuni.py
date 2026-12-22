"""Funzioni usate da più parti dell'API."""
from __future__ import annotations

from fastapi import Request

from app.contabilita import categorie
from app.portafoglio import calcoli
from ..db import tutte, una
from app.aggiornamenti.mercato import Mercato
from app.sicurezza.protezione import dal_computer
from ..util import adesso, ErroreDati, iso


def mercato(request: Request) -> Mercato:
    return request.app.state.mercato


async def fatto(request: Request, **altro) -> dict:
    """Dopo una modifica: avvisa tutti i browser collegati (PC e telefono)."""
    m = mercato(request)
    m.revisione += 1
    m.salva_storico()
    await m.pubblica()
    return {"ok": True, **altro}


def testo(dati: dict, campo: str, etichetta: str, *, obbligatorio: bool = False, massimo: int = 200) -> str:
    valore = str(dati.get(campo) or "").strip()
    if obbligatorio and not valore:
        raise ErroreDati(f"{etichetta}: valore mancante")
    return valore[:massimo]


def scelta(dati: dict, campo: str, etichetta: str, ammessi) -> str:
    valore = str(dati.get(campo) or "").strip()
    if valore not in ammessi:
        raise ErroreDati(f"{etichetta}: valore non valido")
    return valore


def trova(con, tabella: str, ident: int, cosa: str) -> dict:
    riga = una(con, f"SELECT * FROM {tabella} WHERE id = ?", ident)
    if not riga:
        raise ErroreDati(f"{cosa} non esiste più (forse è stato eliminato)", "non_trovato")
    return riga


def tocca_conto(con, conto_id: int) -> None:
    con.execute("UPDATE conti SET saldo_aggiornato_il = ? WHERE id = ?", (iso(adesso()), conto_id))


def inserisci_movimento(con, conto_id: int, giorno: str, importo_cent: int, tipo: str,
                         descrizione: str = "", categoria: str = "") -> None:
    categoria = categorie.per_nuovo(con, tipo, descrizione, categoria)
    con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (conto_id, giorno, importo_cent, tipo, descrizione, categoria, iso(adesso())))


def verifica_coerenza(con, strumento: dict) -> None:
    """Solleva ErroreDati (annullando la modifica) se una vendita supera la quantità posseduta."""
    calcoli.carico(strumento, tutte(con, "SELECT * FROM operazioni WHERE strumento_id = ?", strumento["id"]))
    # Anche comparto per comparto: non si vende in un comparto più di quanto vi si possiede.
    from app.contabilita.motore import Archivio
    from app.util import data_it, testo_dec
    archivio = Archivio(con)
    archivio.libro()
    for anomalia in archivio.anomalie:
        if anomalia["strumento_id"] == strumento["id"]:
            nome = archivio.comparti.get(anomalia["comparto_id"], {}).get("nome", "")
            raise ErroreDati(f"Uscita del {data_it(anomalia['data'])} dal comparto «{nome}»: "
                             f"{testo_dec(anomalia['quantita']).replace('.', ',')} unità, ma in quel comparto ne possedevi "
                             f"{testo_dec(anomalia['posseduta']).replace('.', ',')}")


def solo_dal_computer(request: Request) -> None:
    if not dal_computer(request.scope):
        raise ErroreDati("Questa operazione si fa solo dal computer su cui gira l'app", "solo_computer")
