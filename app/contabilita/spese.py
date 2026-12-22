"""Spese previste (dati versione 35).

Accantonamento «virtuale»: i soldi restano sul conto della spesa; l'app calcola quanto dovrebbe essere già da parte
oggi, in modo lineare da `gia_da_parte` (il giorno `dal`) all'importo intero (il giorno `data`), e lo toglie dalla
liquidità usabile del perimetro che contiene quel conto (PAC del mese, ribilanciamento). Non sposta né vende nulla:
se sul conto c'è meno di quanto dovrebbe essere da parte, lo segnala.
"""
from __future__ import annotations

import sqlite3
from datetime import date

from app.db import tutte
from app.portafoglio.calcoli import saldi_conti
from app.util import D, ZERO

GIORNI_MESE = 365.25 / 12
PREAVVISO_GIORNI = 30            # «Da fare» mostra la spesa da questo numero di giorni prima


def da_parte(s: dict, oggi_: date) -> float:
    """Euro che dovrebbero essere già da parte oggi per la spesa `s`."""
    importo, gia = float(D(s["importo"])), float(D(s["gia_da_parte"] or "0"))
    dal, fine = date.fromisoformat(s["dal"][:10]), date.fromisoformat(s["data"][:10])
    if oggi_ >= fine or fine <= dal:
        return importo
    if oggi_ <= dal:
        return min(gia, importo)
    return min(importo, gia + (importo - gia) * (oggi_ - dal).days / (fine - dal).days)


def al_mese(s: dict, oggi_: date) -> float:
    """Quanto mettere da parte ogni mese da oggi alla data della spesa (0 se è già tutto da parte o la data è passata)."""
    fine = date.fromisoformat(s["data"][:10])
    mancano = float(D(s["importo"])) - da_parte(s, oggi_)
    if oggi_ >= fine or mancano <= 0:
        return 0.0
    return mancano / max(1.0, (fine - oggi_).days / GIORNI_MESE)


def aperte(con: sqlite3.Connection) -> list[dict]:
    return tutte(con, """SELECT s.*, c.nome AS conto FROM spese_previste s JOIN conti c ON c.id = s.conto_id
                         WHERE s.chiusa_il IS NULL ORDER BY s.data, s.id""")


def da_parte_per_conto(con: sqlite3.Connection, oggi_: date) -> dict[int, float]:
    """Totale da tenere da parte oggi, conto per conto (solo spese aperte)."""
    totali: dict[int, float] = {}
    for s in aperte(con):
        totali[s["conto_id"]] = totali.get(s["conto_id"], 0.0) + da_parte(s, oggi_)
    return totali


def per_casse(con: sqlite3.Connection, casse: set[int], oggi_: date) -> float:
    """Da tenere da parte oggi sulle casse indicate (quelle di un perimetro)."""
    return sum(v for k, v in da_parte_per_conto(con, oggi_).items() if k in casse)


def stato(s: dict, oggi_: date) -> str:
    fine = date.fromisoformat(s["data"][:10])
    if fine <= oggi_:
        return "scaduta"
    return "vicina" if (fine - oggi_).days <= PREAVVISO_GIORNI else "futura"


def pubblica(s: dict, oggi_: date) -> dict:
    return {"id": s["id"], "nome": s["nome"], "importo": float(D(s["importo"])), "data": s["data"][:10],
            "dal": s["dal"][:10], "gia_da_parte": float(D(s["gia_da_parte"] or "0")), "conto_id": s["conto_id"],
            "conto": s.get("conto", ""), "ripeti": s["ripeti"], "chiusa_il": s.get("chiusa_il"),
            "da_parte": round(da_parte(s, oggi_), 2), "al_mese": round(al_mese(s, oggi_), 2), "stato": stato(s, oggi_)}


def riepilogo(con: sqlite3.Connection, oggi_: date) -> dict:
    """Spese aperte, totali e conti su cui il saldo non basta per quanto dovrebbe essere da parte."""
    elenco = [pubblica(s, oggi_) for s in aperte(con)]
    conti = saldi_conti(con)                       # saldo come nelle altre schermate (anche movimenti con data futura)
    saldi = {c["id"]: c["saldo_cent"] / 100 for c in conti}
    nomi = {c["id"]: c["nome"] for c in conti}
    scoperti = []
    for conto_id, totale in sorted(da_parte_per_conto(con, oggi_).items()):
        saldo = saldi.get(conto_id, 0.0)
        if saldo + 0.005 < totale:
            scoperti.append({"conto_id": conto_id, "conto": nomi.get(conto_id, ""), "saldo": round(saldo, 2),
                             "da_parte": round(totale, 2), "mancano": round(totale - saldo, 2)})
    return {"oggi": oggi_.isoformat(), "preavviso_giorni": PREAVVISO_GIORNI, "spese": elenco,
            "totale_da_parte": round(sum(s["da_parte"] for s in elenco), 2),
            "totale_al_mese": round(sum(s["al_mese"] for s in elenco), 2), "scoperti": scoperti}


def vicine(con: sqlite3.Connection, oggi_: date) -> list[dict]:
    """Per «Da fare»: spese aperte scadute o entro PREAVVISO_GIORNI."""
    return [pubblica(s, oggi_) for s in aperte(con) if stato(s, oggi_) != "futura"]
