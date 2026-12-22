"""Spese previste (dati versione 35): elenco con quanto è già da parte e quanto mettere da parte al mese, aggiunta,
modifica, eliminazione e «Fatta» (una volta: si chiude; ogni anno: passa all'anno dopo). I calcoli sono in
`app/contabilita/spese.py`."""
from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Body, Request

from app.api.comuni import fatto, testo, trova
from app.api.promemoria import piu_mesi
from app.contabilita import spese
from app.db import apri, tutte
from app.util import ErroreDati, adesso, data_da, dec, iso, oggi, testo_dec

router = APIRouter()
RIPETI = ("", "annuale")


def _campi(con, dati: dict, dal: str) -> dict:
    importo = dec(dati.get("importo"), "Importo", positivo=True)
    gia = dec(dati.get("gia_da_parte"), "Già da parte", obbligatorio=False, non_negativo=True)
    if gia is not None and gia > importo:
        raise ErroreDati("Già da parte non può superare l'importo")
    giorno = data_da(dati.get("data"), "Data della spesa", futuro=True)
    if giorno.isoformat() <= dal:
        raise ErroreDati("La data della spesa deve venire dopo oggi")
    ripeti = str(dati.get("ripeti") or "").strip()
    if ripeti not in RIPETI:
        raise ErroreDati("Ripetizione non valida")
    conto = trova(con, "conti", int(dati.get("conto_id") or 0), "Il conto")
    return {"nome": testo(dati, "nome", "Nome", obbligatorio=True, massimo=80), "importo": testo_dec(importo),
            "data": giorno.isoformat(), "gia_da_parte": testo_dec(gia) if gia is not None else "0",
            "conto_id": conto["id"], "ripeti": ripeti}


@router.get("/api/v2/spese-previste")
async def leggi_spese():
    with apri() as con:
        return spese.riepilogo(con, oggi())


@router.post("/api/v2/spese-previste")
async def aggiungi_spesa(request: Request, dati: dict = Body(...)):
    """L'accantonamento parte da oggi (con quanto è già da parte)."""
    dal = oggi().isoformat()
    with apri() as con:
        c = _campi(con, dati, dal)
        ident = con.execute("""INSERT INTO spese_previste (nome, importo, data, dal, gia_da_parte, conto_id, ripeti, creato_il)
                               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                            (c["nome"], c["importo"], c["data"], dal, c["gia_da_parte"], c["conto_id"], c["ripeti"],
                             iso(adesso()))).lastrowid
    return await fatto(request, id=ident)


@router.put("/api/v2/spese-previste/{spesa_id}")
async def modifica_spesa(spesa_id: int, request: Request, dati: dict = Body(...)):
    """L'accantonamento riparte da oggi da «già da parte» (l'interfaccia lo propone uguale a quanto è da parte oggi;
    vuoto = quanto è da parte oggi): se cambia solo il nome o il conto, la quota di ogni giorno resta la stessa."""
    oggi_ = oggi()
    with apri() as con:
        s = trova(con, "spese_previste", spesa_id, "La spesa prevista")
        if s["chiusa_il"]:
            raise ErroreDati("La spesa è già fatta")
        c = _campi(con, dati, oggi_.isoformat())
        if dati.get("gia_da_parte") in (None, ""):
            c["gia_da_parte"] = testo_dec(min(dec(c["importo"]), dec(str(round(spese.da_parte(s, oggi_), 2)))))
        con.execute("""UPDATE spese_previste SET nome = ?, importo = ?, data = ?, dal = ?, gia_da_parte = ?, conto_id = ?,
                       ripeti = ? WHERE id = ?""",
                    (c["nome"], c["importo"], c["data"], oggi_.isoformat(), c["gia_da_parte"], c["conto_id"], c["ripeti"],
                     spesa_id))
    return await fatto(request)


@router.delete("/api/v2/spese-previste/{spesa_id}")
async def elimina_spesa(spesa_id: int, request: Request):
    """Toglie la spesa prevista: i movimenti dei conti non cambiano."""
    with apri() as con:
        trova(con, "spese_previste", spesa_id, "La spesa prevista")
        con.execute("DELETE FROM spese_previste WHERE id = ?", (spesa_id,))
    return await fatto(request)


@router.post("/api/v2/spese-previste/{spesa_id}/fatta")
async def segna_fatta(spesa_id: int, request: Request):
    """La spesa è stata pagata (il movimento arriva dall'estratto o si scrive in Movimenti): una volta sola si chiude;
    ogni anno passa alla stessa data dell'anno dopo, con l'accantonamento che riparte da zero."""
    oggi_ = oggi()
    with apri() as con:
        s = trova(con, "spese_previste", spesa_id, "La spesa prevista")
        if s["chiusa_il"]:
            raise ErroreDati("La spesa è già fatta")
        if s["ripeti"] == "annuale":
            vecchia = date.fromisoformat(s["data"][:10])
            nuova = piu_mesi(vecchia, 12)
            while nuova <= oggi_:
                nuova = piu_mesi(nuova, 12)
            con.execute("UPDATE spese_previste SET data = ?, dal = ?, gia_da_parte = '0' WHERE id = ?",
                        (nuova.isoformat(), max(vecchia, oggi_).isoformat(), spesa_id))
            prossima = nuova.isoformat()
        else:
            con.execute("UPDATE spese_previste SET chiusa_il = ? WHERE id = ?", (oggi_.isoformat(), spesa_id))
            prossima = None
    return await fatto(request, prossima=prossima)


@router.get("/api/v2/spese-previste/fatte")
async def spese_fatte():
    """Spese senza ripetizione già fatte, dalla più recente."""
    with apri() as con:
        return {"spese": [spese.pubblica(s, oggi()) for s in tutte(con, """
            SELECT s.*, c.nome AS conto FROM spese_previste s JOIN conti c ON c.id = s.conto_id
            WHERE s.chiusa_il IS NOT NULL ORDER BY s.chiusa_il DESC, s.id DESC""")]}
