"""Andamento per strumento, su tutto il patrimonio (tutti i comparti sommati): quelli in portafoglio oggi, con
valore, carico, plus/minus latente e i prezzi degli ultimi 3 mesi per il minigrafico, e quelli venduti del tutto,
con il risultato realizzato. Gli stessi calcoli della tabella Posizioni della Dashboard (perimetro «tutto»)."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

from app.util import ZERO

from .indicatori import _num, _num4, _pct, data_del_prezzo
from .motore import Archivio

GIORNI_MINIGRAFICO = 92


def _prezzi_recenti(a: Archivio, sid: int, dal: date) -> list[tuple[str, float]]:
    """Prezzi (nella valuta dello strumento) dal giorno `dal` a oggi: chiusure, o in mancanza prezzi manuali,
    più l'ultimo prezzo di oggi. Vuoto se ne restano meno di due."""
    g = dal.isoformat()
    punti: list[tuple[str, Decimal]] = []
    for serie in (a.chiusure.get(sid), a.manuali.get(sid)):
        if serie:
            punti = [(d, v) for d, v in zip(serie.date, serie.valori) if g <= d <= a.oggi.isoformat()]
            if len(punti) >= 2:
                break
    if sid in a.attuali:
        oggi = a.oggi.isoformat()
        prezzo = Decimal(str(a.attuali[sid]["prezzo"]))
        punti = [p for p in punti if p[0] < oggi] + [(oggi, prezzo)]
    return [(d, float(v)) for d, v in punti] if len(punti) >= 2 else []


def per_strumento(a: Archivio, *, telquel: bool = True) -> dict:
    libro = a.libro()
    nomi_comparti = {cid: c.get("nome", "") for cid, c in a.comparti.items()}
    gruppi: dict[int, list] = {}
    for (sid, cid), pos in libro.items():
        gruppi.setdefault(sid, []).append(pos)

    # date e importi delle operazioni (i trasferimenti tra comparti non sono né acquisti né vendite)
    ops: dict[int, dict] = {}
    for o in a.operazioni:
        if o["tipo"] not in ("acquisto", "vendita"):
            continue
        x = ops.setdefault(o["strumento_id"], {"primo": o["data"], "ultima_vendita": None, "investito": ZERO, "incassato": ZERO})
        if o["tipo"] == "acquisto":
            x["investito"] += a.totale_eur(o)
        else:
            x["incassato"] += a.totale_eur(o)
            x["ultima_vendita"] = o["data"]

    inizio_grafico = a.oggi - timedelta(days=GIORNI_MINIGRAFICO)
    attuali, storico = [], []
    for sid, posizioni in gruppi.items():
        s = a.strumenti[sid]
        quantita = sum((p.quantita for p in posizioni), ZERO)
        realizzato = sum((p.realizzato_eur + p.realizzato_rateo_eur for p in posizioni), ZERO)
        info = ops.get(sid, {})
        base = {"strumento_id": sid, "nome": s["nome"], "isin": s["isin"], "ticker": s["sigla"] or s["simbolo"],
                "classe": s["classe"], "valuta": s["valuta"], "realizzato": _num(realizzato), "primo_acquisto": info.get("primo")}
        if quantita > 0:
            aperte = [p for p in posizioni if p.quantita > 0]
            carico, valore, mancante, stati = ZERO, ZERO, False, set()
            v = {}
            for p in aperte:
                v = a.valore_posizione(p, a.oggi, telquel=telquel)
                carico += p.costo_eur + (p.costo_rateo_eur if telquel else ZERO)
                stati.add(v["stato"])
                if v["valore"] is None:
                    mancante = True
                else:
                    valore += v["valore"]
            plus = None if mancante else valore - carico
            punti = _prezzi_recenti(a, sid, inizio_grafico)
            attuali.append({
                **base, "quantita": float(quantita), "prezzo": _num4(v.get("prezzo")),
                "data_prezzo": data_del_prezzo(a, sid, v.get("fonte", ""), a.oggi), "fonte_prezzo": v.get("fonte", ""),
                "stato": "mancante" if "mancante" in stati else "stimato" if "stimato" in stati else "disponibile",
                "carico": _num(carico), "valore": None if mancante else _num(valore), "plus": _num(plus),
                "plus_pct": _pct(float(plus / carico)) if plus is not None and carico > 0 else None,
                "comparti": sorted(nomi_comparti.get(p.comparto_id, "") for p in aperte),
                "minigrafico": {"date": [d for d, _ in punti], "prezzi": [x for _, x in punti]},
                "variazione_3m_pct": _pct(punti[-1][1] / punti[0][1] - 1) if punti and punti[0][1] else None,
            })
        elif sid in ops:
            investito = info["investito"]
            storico.append({
                **base, "ultima_vendita": info["ultima_vendita"], "investito": _num(investito), "incassato": _num(info["incassato"]),
                "realizzato_pct": _pct(float(realizzato / investito)) if investito > 0 else None,
                "comparti": sorted({nomi_comparti.get(p.comparto_id, "") for p in posizioni}),
            })
    attuali.sort(key=lambda x: -(x["valore"] or 0))
    storico.sort(key=lambda x: x["ultima_vendita"] or "", reverse=True)
    return {"telquel": telquel, "attuali": attuali, "storico": storico}
