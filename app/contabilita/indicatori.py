"""Indicatori finanziari di un perimetro in un intervallo di tempo.

- Profitto/perdita = valore finale − valore iniziale − flussi netti del periodo.
- TWRR: valorizzazione giornaliera e concatenazione geometrica dei fattori di rendimento; il fattore del giorno
  usa il metodo Dietz modificato (flusso pesato per mezza giornata).
- MWRR: tasso interno (XIRR) di valore iniziale, flussi e valore finale, con verifica che la soluzione sia unica.
- Annualizzazione con capitalizzazione composta su base 365 giorni.
"""
from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal

from app.util import ZERO, ErroreDati

from .classi import ASSET_CLASS
from .motore import Archivio, Giorno
from .struttura import Perimetro

PERIODI = {"inizio": "Dall'inizio", "1m": "1 mese", "3m": "3 mesi", "6m": "6 mesi", "ytd": "Da inizio anno",
           "1a": "1 anno", "3a": "3 anni", "5a": "5 anni", "personalizzato": "Personalizzato"}
GIORNI_ANNO = 365


def _mesi_prima(giorno: date, mesi: int) -> date:
    totale = giorno.year * 12 + giorno.month - 1 - mesi
    anno, mese = divmod(totale, 12)
    import calendar
    return date(anno, mese + 1, min(giorno.day, calendar.monthrange(anno, mese + 1)[1]))


def intervallo(periodo: str, oggi: date, primo: date | None, dal: str | None = None, al: str | None = None) -> tuple[date, date]:
    """(primo giorno, ultimo giorno) del periodo. Il valore iniziale è quello di fine del giorno precedente."""
    fine = oggi
    if periodo == "personalizzato":
        if not dal:
            raise ErroreDati("Per un periodo personalizzato servono le date")
        inizio = date.fromisoformat(dal)
        fine = min(date.fromisoformat(al), oggi) if al else oggi
    elif periodo == "inizio" or periodo not in PERIODI:
        inizio = primo or oggi
    elif periodo == "ytd":
        inizio = date(oggi.year, 1, 1)
    else:
        mesi = {"1m": 1, "3m": 3, "6m": 6, "1a": 12, "3a": 36, "5a": 60}[periodo]
        inizio = _mesi_prima(oggi, mesi) + timedelta(days=1)
    if primo and inizio < primo:
        inizio = primo
    if fine < inizio:
        raise ErroreDati("La data finale viene prima di quella iniziale")
    return inizio, fine


def annualizza(cumulato: float | None, giorni: int) -> float | None:
    if cumulato is None or giorni <= 0 or cumulato <= -1:
        return None
    return (1 + cumulato) ** (GIORNI_ANNO / giorni) - 1


def twrr(punti: list[Giorno], valore_iniziale: Decimal) -> list[float | None]:
    """Rendimento cumulato giorno per giorno (None finché non c'è nulla da far rendere).

    Fattore del giorno con il metodo Dietz modificato: (valore − valore del giorno prima − flusso) diviso
    (valore del giorno prima + metà del flusso). Il flusso conta per mezza giornata: così un grande versamento
    su una base piccola non amplifica le differenze di prezzo del giorno. I fattori si concatenano."""
    cumulato, risultato, precedente, iniziato = 1.0, [], float(valore_iniziale), False
    for p in punti:
        flusso = float(p.flusso)
        base = precedente + flusso / 2
        if base > 0.005 and (precedente > 0.005 or flusso > 0):
            cumulato *= 1 + (float(p.valore) - precedente - flusso) / base
            iniziato = True
        precedente = float(p.valore)
        risultato.append(cumulato - 1 if iniziato else None)
    return risultato


def _npv(flussi: list[tuple[float, float]], tasso: float) -> float:
    return sum(v / (1 + tasso) ** t for t, v in flussi)


def xirr(flussi_datati: list[tuple[date, float]]) -> dict:
    """Tasso annuo che azzera il valore attuale (dal punto di vista dell'investitore: versamenti negativi).

    Restituisce {"tasso", "univoco", "motivo"}. L'unicità si verifica cercando cambi di segno del valore attuale
    su una griglia di tassi da −99% a +10.000%: con più di uno la soluzione non è univoca."""
    flussi_datati = [(d, v) for d, v in flussi_datati if abs(v) > 1e-9]
    if not any(v < 0 for _, v in flussi_datati) or not any(v > 0 for _, v in flussi_datati):
        return {"tasso": None, "univoco": False, "motivo": "servono flussi di segno opposto"}
    inizio = min(d for d, _ in flussi_datati)
    flussi = [((d - inizio).days / GIORNI_ANNO, v) for d, v in flussi_datati]
    if max(t for t, _ in flussi) == 0:
        return {"tasso": None, "univoco": False, "motivo": "periodo troppo breve"}
    griglia = [-0.99 + i * 0.01 for i in range(0, 199)] + [1 + i * 0.25 for i in range(0, 397)]
    valori = []
    for r in griglia:
        try:
            valori.append(_npv(flussi, r))
        except (OverflowError, ZeroDivisionError):
            valori.append(math.nan)
    radici = []
    for (r0, v0), (r1, v1) in zip(zip(griglia, valori), zip(griglia[1:], valori[1:])):
        if math.isnan(v0) or math.isnan(v1):
            continue
        if v0 == 0:
            radici.append((r0, r0))
        elif v0 * v1 < 0:
            radici.append((r0, r1))
    if not radici:
        return {"tasso": None, "univoco": False, "motivo": "nessuna soluzione tra −99% e +10.000% annuo"}
    basso, alto = radici[0]
    if basso != alto:
        f_basso = _npv(flussi, basso)
        for _ in range(200):
            medio = (basso + alto) / 2
            f_medio = _npv(flussi, medio)
            if f_basso * f_medio <= 0:
                alto = medio
            else:
                basso, f_basso = medio, f_medio
    tasso = (basso + alto) / 2
    univoco = len(radici) == 1
    return {"tasso": tasso, "univoco": univoco, "motivo": "" if univoco else f"{len(radici)} soluzioni possibili"}


def mwrr(punti: list[Giorno], inizio: date, valore_iniziale: Decimal) -> dict:
    """MWRR del periodo: annuo (XIRR) e cumulato sul numero di giorni."""
    if not punti:
        return {"annuo": None, "cumulato": None, "univoco": False, "motivo": "nessun dato"}
    flussi: list[tuple[date, float]] = []
    if valore_iniziale > 0:
        flussi.append((inizio - timedelta(days=1), -float(valore_iniziale)))
    for p in punti:
        if p.flusso:
            flussi.append((p.data, -float(p.flusso)))
    fine = punti[-1].data
    flussi.append((fine, float(punti[-1].valore)))
    r = xirr(flussi)
    if r["tasso"] is None:
        return {"annuo": None, "cumulato": None, "univoco": False, "motivo": r["motivo"]}
    primo = min(d for d, _ in flussi)
    giorni = (fine - primo).days
    return {"annuo": r["tasso"], "cumulato": (1 + r["tasso"]) ** (giorni / GIORNI_ANNO) - 1,
            "univoco": r["univoco"], "motivo": r["motivo"]}


def _num(x) -> float | None:
    return None if x is None else round(float(x), 2)


def _pct(x) -> float | None:
    return None if x is None else round(x * 100, 4)


def data_del_prezzo(archivio: Archivio, sid: int, fonte: str, fine: date) -> str | None:
    """Il giorno a cui si riferisce il prezzo usato per valorizzare lo strumento (secondo la sua provenienza)."""
    if fonte == "chiusura" and archivio.chiusure.get(sid):
        t = archivio.chiusure[sid].fino_a(fine.isoformat())
        return t[0] if t else None
    if fonte == "prezzo manuale" and archivio.manuali.get(sid):
        t = archivio.manuali[sid].fino_a(fine.isoformat())
        return t[0] if t else None
    if fonte == "ultimo prezzo":
        return (archivio.attuali[sid].get("ora_quotazione") or fine.isoformat())[:10]
    return None


def calcola(archivio: Archivio, p: Perimetro, periodo: str = "inizio", dal: str | None = None, al: str | None = None,
            *, telquel: bool = True) -> dict:
    """Tutti gli indicatori del perimetro nel periodo, con lo stato di ognuno (disponibile, stimato, non disponibile)."""
    primo = archivio.primo_giorno()
    if primo is None:
        return {"vuoto": True, "periodo": periodo, "perimetro": p.nome}
    inizio, fine = intervallo(periodo, archivio.oggi, primo, dal, al)
    tutti = archivio.serie(p, al=fine, telquel=telquel)
    prima = [x for x in tutti if x.data < inizio]
    punti = [x for x in tutti if x.data >= inizio]
    valore_iniziale = prima[-1].valore if prima else ZERO
    ultimo = punti[-1] if punti else None
    flussi = sum((x.flusso for x in punti), ZERO)
    capitale_netto = sum((x.flusso for x in tutti), ZERO)
    stati = {x.stato for x in punti}
    stato_serie = "mancante" if "mancante" in stati else "stimato" if "stimato" in stati else "disponibile"
    giorni = (fine - inizio).days + 1

    tw = twrr(punti, valore_iniziale)
    tw_cum = next((v for v in reversed(tw) if v is not None), None)
    mw = mwrr(punti, inizio, valore_iniziale)

    # Posizioni alla fine del periodo (ultime quotazioni disponibili).
    libro = archivio.libro(fine)
    posizioni, carico, valore_titoli, ratei_residui = [], ZERO, ZERO, ZERO
    realizzato = sum((pos.realizzato_eur + pos.realizzato_rateo_eur for (sid, cid), pos in libro.items() if cid in p.comparti), ZERO)
    for (sid, cid), pos in libro.items():
        if cid not in p.comparti or pos.quantita <= 0:
            continue
        s = archivio.strumenti[sid]
        v = archivio.valore_posizione(pos, fine, telquel=telquel)
        costo = pos.costo_eur + (pos.costo_rateo_eur if telquel else ZERO)
        plus = None if v["valore"] is None else v["valore"] - costo
        carico += costo
        if v["valore"] is not None:
            valore_titoli += v["valore"]
        ratei_residui += pos.costo_rateo_eur
        data_prezzo = data_del_prezzo(archivio, sid, v["fonte"], fine)
        posizioni.append({
            "strumento_id": sid, "comparto_id": cid, "comparto": archivio.comparti.get(cid, {}).get("nome", ""),
            "nome": s["nome"], "isin": s["isin"], "ticker": s["sigla"] or s["simbolo"], "classe": s["classe"],
            "valuta": s["valuta"], "quantita": float(pos.quantita), "prezzo": _num4(v["prezzo"]), "data_prezzo": data_prezzo,
            "fonte_prezzo": v["fonte"], "stato": v["stato"], "carico": _num(costo),
            "valore": _num(v["valore"]), "plus": _num(plus),
            "plus_pct": _pct(float(plus / costo)) if plus is not None and costo > 0 else None,
            "rateo": _num(v["rateo"]) if v["rateo_stato"] == "calcolato" else None, "rateo_stato": v["rateo_stato"],
            "classi": {k: float(q * 100) for k, q in archivio.classi[sid].items()},
            "lotto": s.get("lotto") or "",
        })
    posizioni.sort(key=lambda x: -(x["valore"] or 0))
    plus_totale = valore_titoli - carico
    redditi = sum((x.redditi for x in punti), ZERO)
    imposte = sum((x.imposte for x in punti), ZERO)
    totale_classi: dict[str, Decimal] = {}
    if ultimo:
        totale_classi = dict(ultimo.per_classe)
    somma = sum(totale_classi.values(), ZERO)
    allocazione = [{"classe": k, "nome": ASSET_CLASS.get(k, k), "valore": _num(totale_classi.get(k, ZERO)),
                    "pct": _pct(float(totale_classi.get(k, ZERO) / somma)) if somma else None}
                   for k in ASSET_CLASS if totale_classi.get(k)]
    valore_finale = ultimo.valore if ultimo else ZERO
    pl = valore_finale - valore_iniziale - flussi
    breve = giorni < GIORNI_ANNO

    def stato(valore, base=stato_serie):
        return "non_disponibile" if valore is None else ("stimato" if base != "disponibile" else "disponibile")

    return {
        "perimetro": p.nome, "chiave": p.chiave, "periodo": periodo, "nome_periodo": PERIODI.get(periodo, periodo),
        "dal": inizio.isoformat(), "al": fine.isoformat(), "giorni": giorni, "telquel": telquel,
        "stato": stato_serie,
        "giorni_stimati": sum(1 for x in punti if x.stato == "stimato"),
        "giorni_mancanti": sum(1 for x in punti if x.stato == "mancante"),
        "indicatori": {
            "valore": {"valore": _num(valore_finale), "stato": stato(valore_finale)},
            "valore_iniziale": {"valore": _num(valore_iniziale), "stato": stato(valore_iniziale)},
            "capitale_netto": {"valore": _num(capitale_netto), "stato": stato(capitale_netto)},
            "flussi_netti": {"valore": _num(flussi), "stato": stato(flussi)},
            "profitto": {"valore": _num(pl), "stato": stato(pl)},
            "liquidita": {"valore": _num(ultimo.liquidita if ultimo else ZERO), "stato": "disponibile"},
            "twrr": {"valore": _pct(tw_cum), "stato": stato(tw_cum)},
            "twrr_annuo": {"valore": _pct(annualizza(tw_cum, giorni)), "stato": stato(annualizza(tw_cum, giorni)), "breve": breve},
            "mwrr": {"valore": _pct(mw["cumulato"]), "stato": stato(mw["cumulato"]) if mw["univoco"] or mw["cumulato"] is None else "stimato",
                     "motivo": mw["motivo"]},
            "mwrr_annuo": {"valore": _pct(mw["annuo"]), "stato": stato(mw["annuo"]) if mw["univoco"] or mw["annuo"] is None else "stimato",
                           "breve": breve, "motivo": mw["motivo"]},
            "imposte": {"valore": _num(imposte), "stato": "disponibile"},
            "redditi": {"valore": _num(redditi), "stato": "disponibile"},
            "carico": {"valore": _num(carico), "stato": "disponibile"},
            "plusvalenze": {"valore": _num(plus_totale), "stato": stato(plus_totale),
                            "pct": _pct(float(plus_totale / carico)) if carico > 0 else None},
            "realizzato": {"valore": _num(realizzato), "stato": "disponibile"},
            "ratei": {"valore": _num(ultimo.ratei if ultimo else ZERO), "stato": "disponibile"},
        },
        "posizioni": posizioni,
        "allocazione": allocazione,
        "anomalie": len(archivio.anomalie),
    }


def _num4(x) -> float | None:
    return None if x is None else float(round(x, 6))


def serie_grafici(archivio: Archivio, p: Perimetro, periodo: str = "inizio", dal: str | None = None, al: str | None = None,
                  *, telquel: bool = True, max_punti: int = 400) -> dict:
    """Serie per i grafici: patrimonio, capitale netto apportato, TWRR e MWRR cumulati, allocazione storica."""
    primo = archivio.primo_giorno()
    if primo is None:
        return {"punti": []}
    inizio, fine = intervallo(periodo, archivio.oggi, primo, dal, al)
    tutti = archivio.serie(p, al=fine, telquel=telquel)
    prima = [x for x in tutti if x.data < inizio]
    punti = [x for x in tutti if x.data >= inizio]
    valore_iniziale = prima[-1].valore if prima else ZERO
    capitale = sum((x.flusso for x in prima), ZERO)
    tw = twrr(punti, valore_iniziale)
    passo = max(1, math.ceil(len(punti) / max_punti))
    risultato = []
    for i, x in enumerate(punti):
        capitale += x.flusso
        if i % passo and i != len(punti) - 1:
            continue
        mw = mwrr(punti[: i + 1], inizio, valore_iniziale) if i % max(passo, 7) == 0 or i == len(punti) - 1 else None
        risultato.append({
            "data": x.data.isoformat(), "valore": _num(x.valore), "capitale": _num(capitale), "stato": x.stato,
            "twrr": _pct(tw[i]), "mwrr": _pct(mw["cumulato"]) if mw else None,
            "classi": {k: _num(v) for k, v in x.per_classe.items()},
        })
    return {"dal": inizio.isoformat(), "al": fine.isoformat(), "punti": risultato,
            "classi": [{"classe": k, "nome": n} for k, n in ASSET_CLASS.items()]}
