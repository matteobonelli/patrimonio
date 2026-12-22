"""«Registra il PAC» (2/12/2026): gli acquisti del PAC del mese in un colpo solo, dalla carta del PAC o da «Da fare».

- GET  /api/v2/pac/proposta: cosa serve alla finestra oltre agli importi (che l'interfaccia ricava dalla simulazione
  del PAC, la stessa della carta): PAC del mese con quanto è già registrato, comparti del perimetro con quello proposto,
  ultimo prezzo, cambio e fattore degli strumenti con un obiettivo.
- POST /api/v2/pac/registra: tutti gli acquisti insieme, regolati sulla cassa del comparto. O entrano tutti o nessuno.

Nessun dato nuovo: sono acquisti normali, come quelli della finestra «Operazione».
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Request

from app.contabilita import motore, ribilancia, struttura
from app.db import apri
from app.portafoglio.calcoli import fattore, totale_operazione_eur
from app.util import ErroreDati, oggi
from app.api.comuni import fatto, mercato, trova, verifica_coerenza
from app.api.promemoria import pac_del_mese
from app.api.portafoglio.posizioni import _aggiorna_addebito, _inserisci_operazione, _leggi_operazione

router = APIRouter()
MASSIMO_ACQUISTI = 20


def _comparto_proposto(a: motore.Archivio, p: struttura.Perimetro, strumenti: set[int]) -> int | None:
    """Il comparto dell'ultimo acquisto di uno strumento del PAC nel perimetro; in mancanza il primo con una cassa."""
    for o in reversed(a.operazioni):
        if o["tipo"] == "acquisto" and o["strumento_id"] in strumenti and o["comparto_id"] in p.comparti:
            return o["comparto_id"]
    con_cassa = sorted(cid for cid in p.comparti if a.comparti.get(cid, {}).get("cassa_id"))
    return (con_cassa or sorted(p.comparti) or [None])[0]


@router.get("/api/v2/pac/proposta")
async def proposta(perimetro: str = "tutto"):
    oggi_ = oggi()
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        a = motore.Archivio(con, oggi_)
        obiettivi = {sid for sid, pct in ribilancia.leggi_obiettivi(con, p.aggregazione_id).items()
                     if pct > 0 and sid in a.strumenti}
        prezzi = []
        for sid in sorted(obiettivi):
            s = a.strumenti[sid]
            prezzo, stato, provenienza = a.prezzo(sid, oggi_)
            cambio, _ = a.cambio(s["valuta"], oggi_)
            prezzi.append({"strumento_id": sid, "nome": s["nome"], "valuta": s["valuta"],
                           "prezzo": float(prezzo) if prezzo is not None else None, "stato": stato,
                           "provenienza": provenienza, "cambio": float(cambio) if cambio else None,
                           "fattore": float(fattore(s))})
        comparti = [{"id": cid, "nome": a.comparti[cid]["nome"], "cassa_id": a.comparti[cid].get("cassa_id")}
                    for cid in sorted(p.comparti) if cid in a.comparti]
        return {"oggi": oggi_.isoformat(), "perimetro": p.nome, "pac": pac_del_mese(con, p, oggi_),
                "comparti": comparti, "comparto_id": _comparto_proposto(a, p, obiettivi), "strumenti": prezzi}


@router.post("/api/v2/pac/registra")
async def registra(request: Request, dati: dict = Body(...)):
    acquisti = dati.get("acquisti")
    if not isinstance(acquisti, list) or not acquisti:
        raise ErroreDati("Nessun acquisto da registrare")
    if len(acquisti) > MASSIMO_ACQUISTI:
        raise ErroreDati(f"Al massimo {MASSIMO_ACQUISTI} acquisti alla volta")
    ids = [int((x or {}).get("strumento_id") or 0) for x in acquisti]
    if len(set(ids)) != len(ids):
        raise ErroreDati("Lo stesso strumento compare due volte: unisci le righe")
    with apri() as con:
        strumenti = [trova(con, "strumenti", sid, "Lo strumento") for sid in ids]
        comparto = trova(con, "comparti", int(dati.get("comparto_id") or 0), "Il comparto")
    # prima si leggono e controllano tutte le righe (il cambio può chiedere la rete), poi si scrive tutto insieme
    lette = []
    for s, x in zip(strumenti, acquisti):
        try:
            o = await _leggi_operazione(mercato(request), s, {
                "tipo": "acquisto", "data": dati.get("data"), "quantita": x.get("quantita"),
                "prezzo": x.get("prezzo"), "commissioni": x.get("commissioni")})
        except ErroreDati as e:
            raise ErroreDati(f"{s['nome']}: {e}") from None
        o["comparto_id"], o["comparto_dest_id"] = comparto["id"], None
        lette.append((s, o))
    totale = 0
    with apri() as con:                       # un errore qui annulla tutti gli acquisti
        cassa = struttura.cassa_del_comparto(con, comparto["id"])
        for s, o in lette:
            operazione_id = _inserisci_operazione(con, s["id"], o)
            _aggiorna_addebito(con, s, operazione_id, o, cassa)
            verifica_coerenza(con, s)
            totale += totale_operazione_eur(s, o)
    return await fatto(request, registrati=len(lette), totale=float(round(totale, 2)))
