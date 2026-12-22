"""Resoconto mensile (proposta 6 del 2/12/2026): com'è andato un mese, con i numeri che l'app calcola già.

Non salva nulla: ogni volta si ricalcola dai dati. Contiene la variazione del patrimonio scomposta (soldi versati o
tolti, mercato, redditi, imposte), il rendimento del mese (TWRR) e il confronto con il portafoglio di riferimento,
acquisti e vendite, entrate e uscite dei conti, interessi attesi e incassati, migliori e peggiori strumenti, peso delle
asset class a fine mese rispetto alle fasce, spese previste e «Da fare» in arrivo (solo per i mesi recenti) e
quanti giorni hanno prezzi stimati o mancanti, e i mesi di autonomia della liquidità (con l'obiettivo del fondo di
emergenza, se scritto). Accanto, le cifre principali del mese prima (variazione, rendimento,
acquisti, entrate e uscite) per il confronto.
"""
from __future__ import annotations

import calendar
import sqlite3
from datetime import date, timedelta
from decimal import Decimal

from app.db import tutte, una
from app.util import D, ZERO, ErroreDati, dec, testo_dec

from . import categorie, indicatori, interessi, rischio, ribilancia, spese
from .classi import ASSET_CLASS
from .motore import Archivio, Posizione
from .struttura import Perimetro

MESI = interessi.MESI
QUANTI_STRUMENTI = 3            # migliori e peggiori mostrati
CENTO = Decimal(100)
MESI_AUTONOMIA = 3              # mesi chiusi su cui si fa la media delle spese
NON_SPESE = (categorie.NOMI_REDDITI_COSTI["imposta"], categorie.NOMI_REDDITI_COSTI["commissione"])
CHIAVE_OBIETTIVO = "autonomia_obiettivo_mesi"   # in `impostazioni`: quanti mesi di spese tenere da parte
OBIETTIVO_MASSIMO = Decimal(60)


def _num(x) -> float | None:
    return None if x is None else float(round(Decimal(x), 2))


def _pct(x) -> float | None:
    return None if x is None else round(float(x) * 100, 2)


def _ultimo_giorno(anno: int, mese: int) -> date:
    return date(anno, mese, calendar.monthrange(anno, mese)[1])


def _mese_prima(anno: int, mese: int) -> tuple[int, int]:
    return (anno - 1, 12) if mese == 1 else (anno, mese - 1)


def _mese_dopo(anno: int, mese: int) -> tuple[int, int]:
    return (anno + 1, 1) if mese == 12 else (anno, mese + 1)


def _chiave(anno: int, mese: int) -> str:
    return f"{anno:04d}-{mese:02d}"


def _nome(anno: int, mese: int) -> str:
    return f"{MESI[mese - 1]} {anno}"


def leggi_mese(testo: str | None, oggi: date) -> tuple[int, int]:
    """«2026-11» → (2026, 11); vuoto = l'ultimo mese chiuso."""
    if not testo:
        return _mese_prima(oggi.year, oggi.month)
    try:
        anno, mese = (int(x) for x in testo.split("-")[:2])
        date(anno, mese, 1)
    except (TypeError, ValueError):
        raise ErroreDati("Il mese va scritto come anno-mese, per esempio 2026-11")
    return anno, mese


def mesi_disponibili(primo: date | None, oggi: date) -> list[dict]:
    """Dal mese del primo movimento a quello in corso, il più recente per primo."""
    if primo is None:
        return []
    elenco, anno, mese = [], oggi.year, oggi.month
    while (anno, mese) >= (primo.year, primo.month):
        elenco.append({"mese": _chiave(anno, mese), "nome": _nome(anno, mese)})
        anno, mese = _mese_prima(anno, mese)
    return elenco


# ------------------------------------------------------------------ parti del resoconto

def _operazioni(a: Archivio, p: Perimetro, dal: date, al: date) -> list[dict]:
    righe = []
    for o in a.operazioni:
        if o["tipo"] not in ("acquisto", "vendita") or o["comparto_id"] not in p.comparti:
            continue
        if not dal.isoformat() <= o["data"][:10] <= al.isoformat():
            continue
        s = a.strumenti[o["strumento_id"]]
        righe.append({"data": o["data"][:10], "tipo": o["tipo"], "strumento_id": s["id"], "nome": s["nome"],
                      "comparto": a.comparti.get(o["comparto_id"], {}).get("nome", ""),
                      "quantita": float(D(o["quantita"])), "importo": _num(a.totale_eur(o))})
    return righe


def _pac(con: sqlite3.Connection, p: Perimetro, acquisti: float) -> dict | None:
    """PAC salvato oggi per il perimetro contro gli acquisti del mese (il PAC di allora non è memorizzato)."""
    r = una(con, "SELECT importo FROM pac_mensili WHERE aggregazione_id = ?", p.aggregazione_id)
    pac = D(r["importo"]) if r else ZERO
    if pac <= 0:
        return None
    mancante = max(pac - D(str(acquisti)), ZERO)
    return {"importo": float(pac), "acquistato": acquisti, "mancante": _num(mancante), "fatto": mancante == 0}


def _conti(a: Archivio, p: Perimetro, dal: date, al: date) -> dict:
    """Entrate e uscite delle casse del perimetro, senza i regolamenti di acquisti e vendite e i giri interni."""
    righe, totali = [], {}
    for m in a.movimenti:
        if m["conto_id"] not in p.casse or not dal.isoformat() <= m["giorno"][:10] <= al.isoformat():
            continue
        natura = a.natura(m)
        if natura in ("regolamento", "saldo_iniziale"):
            continue
        if natura == "trasferimento" and a.flusso_movimento(m, p) == 0:
            continue                                   # giroconto tra due casse del perimetro
        importo = Decimal(m["importo_cent"]) / 100
        totali[natura] = totali.get(natura, ZERO) + importo
        righe.append({"data": m["data"][:10], "conto": a.conti.get(m["conto_id"], {}).get("nome", ""),
                      "descrizione": m.get("descrizione") or "", "natura": natura, "importo": _num(importo),
                      "categoria": m.get("categoria") or ""})
    # le rettifiche (allineamenti al saldo della banca) a parte: non sono né entrate né uscite vere
    vere = [Decimal(str(x["importo"])) for x in righe if x["natura"] != "rettifica"]
    return {"entrate": _num(sum((v for v in vere if v > 0), ZERO)), "uscite": _num(sum((v for v in vere if v < 0), ZERO)),
            "rettifiche": _num(totali.get("rettifica", ZERO)),
            "per_natura": [{"natura": k, "importo": _num(v)} for k, v in sorted(totali.items(), key=lambda x: x[1])],
            "movimenti": righe, "categorie": categorie.riepilogo(righe)}


def _autonomia(a: Archivio, p: Perimetro, anno: int, mese: int, in_corso: bool, primo: date | None,
               liquidita: Decimal | None) -> dict | None:
    """Mesi di autonomia: per quanti mesi la liquidità delle casse del perimetro (a fine mese, o a oggi) coprirebbe
    la spesa media, senza vendere titoli. La spesa media è quella degli ultimi MESI_AUTONOMIA mesi chiusi (fino a
    questo, o fino al precedente se è in corso) che l'app ha per intero: un mese parziale abbasserebbe la media.
    Si contano le spese del riepilogo per categoria (comprese quelle senza categoria), senza imposte e commissioni,
    che riguardano gli investimenti. None se non c'è nessun mese intero."""
    if liquidita is None or primo is None:
        return None
    a_, m_ = _mese_prima(anno, mese) if in_corso else (anno, mese)
    mesi = []
    for _ in range(MESI_AUTONOMIA):
        inizio = date(a_, m_, 1)
        if inizio < primo:
            break
        r = _conti(a, p, inizio, _ultimo_giorno(a_, m_))["categorie"]
        vere = [x for x in r["per_spesa"] if x["categoria"] not in NON_SPESE]
        mesi.append({"nome": _nome(a_, m_), "spese": -sum(x["importo"] for x in vere),
                     "senza": -sum(x["importo"] for x in vere if x["categoria"] == categorie.SENZA)})
        a_, m_ = _mese_prima(a_, m_)
    if not mesi:
        return None
    media = sum(x["spese"] for x in mesi) / len(mesi)
    senza = sum(x["senza"] for x in mesi) / len(mesi)
    return {"liquidita": _num(liquidita), "spesa_media": round(media, 2),
            "mesi": round(float(liquidita) / media, 1) if media > 0 else None,
            "senza_categoria": round(senza, 2), "mesi_usati": [x["nome"] for x in reversed(mesi)],
            "quanti": MESI_AUTONOMIA}


def leggi_obiettivo(con: sqlite3.Connection) -> Decimal | None:
    """L'obiettivo del fondo di emergenza in mesi di spese, o None se non è scritto."""
    r = una(con, "SELECT valore FROM impostazioni WHERE chiave = ?", CHIAVE_OBIETTIVO)
    try:
        valore = Decimal(r["valore"]) if r and r["valore"] else None
    except ArithmeticError:
        return None
    return valore if valore and valore > 0 else None


def salva_obiettivo(con: sqlite3.Connection, valore) -> Decimal | None:
    """Salva l'obiettivo (mesi, anche con un decimale); vuoto o 0 lo toglie."""
    if valore is None or str(valore).strip() in ("", "0"):
        con.execute("DELETE FROM impostazioni WHERE chiave = ?", (CHIAVE_OBIETTIVO,))
        return None
    mesi = dec(valore, "Obiettivo in mesi")
    if not 0 < mesi <= OBIETTIVO_MASSIMO:
        raise ErroreDati(f"L'obiettivo va da 0 (nessuno) a {OBIETTIVO_MASSIMO} mesi")
    mesi = round(mesi, 1)
    con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (CHIAVE_OBIETTIVO, testo_dec(mesi)))
    return mesi


def _obiettivo(obiettivo: Decimal | None, autonomia: dict) -> dict | None:
    """Confronto della liquidità con l'obiettivo: quanto serve (mesi × spesa media) e quanto manca o avanza."""
    if obiettivo is None:
        return None
    media = autonomia["spesa_media"]
    if not media or media <= 0:
        return {"mesi": float(obiettivo), "importo": None, "differenza": None, "pct": None, "raggiunto": None}
    importo = Decimal(str(media)) * obiettivo
    liquidita = Decimal(str(autonomia["liquidita"]))
    return {"mesi": float(obiettivo), "importo": _num(importo), "differenza": _num(liquidita - importo),
            "pct": round(float(liquidita / importo * CENTO), 1), "raggiunto": liquidita >= importo}


def _interessi(con: sqlite3.Connection, p: Perimetro, oggi: date, anno: int, mese: int) -> list[dict]:
    """Interessi attesi e incassati del mese, per i conti del perimetro che hanno un tasso."""
    righe = []
    for c in interessi.riepilogo(con, oggi)["conti"]:
        if c["conto_id"] not in p.casse:
            continue
        riga = next((r for r in c["mesi"] if r["anno"] == anno and r["mese"] == mese), None)
        righe.append({"conto": c["nome"], "attesi": riga["attesi"] if riga else None,
                      "incassati": riga["incassati"] if riga else None, "accredito": riga["accredito"] if riga else None,
                      "differenza": riga["differenza"] if riga else None,
                      "maturati": c["maturati_mese"] if (anno, mese) == (oggi.year, oggi.month) else None})
    return righe


def _strumenti(a: Archivio, p: Perimetro, dal: date, al: date) -> list[dict]:
    """Guadagno o perdita in euro di ogni strumento nel mese: valore finale − valore iniziale − acquisti + vendite
    (con i dividendi incassati); la percentuale è il movimento del prezzo in euro nel mese."""
    prima = dal - timedelta(days=1)
    iniziale, finale = a.libro(prima), a.libro(al)
    valori: dict[int, dict] = {}

    def somma(libro, giorno, chiave):
        for (sid, cid), pos in libro.items():
            if cid in p.comparti and pos.quantita > 0:
                v = a.valore_posizione(pos, giorno, telquel=True)["valore"]
                r = valori.setdefault(sid, {"iniziale": ZERO, "finale": ZERO, "flussi": ZERO, "redditi": ZERO, "manca": False})
                if v is None:
                    r["manca"] = True
                else:
                    r[chiave] += v

    somma(iniziale, prima, "iniziale")
    somma(finale, al, "finale")
    for o in _operazioni(a, p, dal, al):
        r = valori.setdefault(o["strumento_id"], {"iniziale": ZERO, "finale": ZERO, "flussi": ZERO, "redditi": ZERO, "manca": False})
        r["flussi"] += D(str(o["importo"])) * (1 if o["tipo"] == "acquisto" else -1)
    for d in a.dividendi:
        if d["comparto_id"] in p.comparti and dal.isoformat() <= d["data"][:10] <= al.isoformat() and d["strumento_id"] in valori:
            valori[d["strumento_id"]]["redditi"] += Decimal(d["importo_cent"]) / 100
    righe = []
    for sid, r in valori.items():
        if r["manca"]:
            continue
        euro = r["finale"] - r["iniziale"] - r["flussi"] + r["redditi"]
        unita = Posizione(sid, 0, Decimal(1))
        p0 = a.valore_posizione(unita, prima, telquel=False)["valore"]
        p1 = a.valore_posizione(unita, al, telquel=False)["valore"]
        pct = _pct(p1 / p0 - 1) if p0 and p1 and r["iniziale"] > 0 else None
        righe.append({"strumento_id": sid, "nome": a.strumenti[sid]["nome"], "euro": _num(euro), "pct": pct,
                      "venduto": r["finale"] == 0})
    righe.sort(key=lambda x: -x["euro"])
    return righe


def _fasce(con: sqlite3.Connection, a: Archivio, p: Perimetro, ultimo) -> dict | None:
    """Peso delle asset class della parte investita a fine mese, con obiettivi e fasce del perimetro (o di «Tutto»)."""
    if ultimo is None:
        return None
    obiettivi = ribilancia.leggi_obiettivi(con, p.aggregazione_id)
    fasce = ribilancia.leggi_fasce(con, p.aggregazione_id)
    di_tutto = False
    if not obiettivi and not fasce:
        obiettivi, fasce, di_tutto = ribilancia.leggi_obiettivi(con, 0), ribilancia.leggi_fasce(con, 0), p.aggregazione_id != 0
    valori = dict(ultimo.per_classe)
    valori["liquidita"] = valori.get("liquidita", ZERO) - ultimo.liquidita     # la cassa non è parte investita
    investito = sum((v for v in valori.values() if v > 0), ZERO)
    if investito <= 0:
        return None
    totale_ob = sum((v for v in obiettivi.values() if v > 0), ZERO)
    classi_ob: dict[str, Decimal] = {}
    for sid, peso in obiettivi.items():
        if peso > 0 and sid in a.classi:
            for classe, quota in a.classi[sid].items():
                classi_ob[classe] = classi_ob.get(classe, ZERO) + peso * quota * CENTO / totale_ob
    righe = []
    for classe, nome in ASSET_CLASS.items():
        valore = max(valori.get(classe, ZERO), ZERO)
        if not valore and not classi_ob.get(classe):
            continue
        pct = valore / investito * CENTO
        z = ribilancia.zona(pct, fasce.get(classe), classi_ob.get(classe, ZERO), valore, investito)
        righe.append({"classe": classe, "nome": nome, "valore": _num(valore), "pct": _num(pct),
                      "obiettivo": _num(classi_ob[classe]) if classe in classi_ob else None,
                      "zona": z["zona"] if z else None, "lato": z["lato"] if z else None})
    return {"investito": _num(investito), "classi": righe, "di_tutto": di_tutto}


def _spese(con: sqlite3.Connection, p: Perimetro, al: date, fino: date) -> dict:
    """Spese previste aperte sulle casse del perimetro: quanto era da parte a fine mese e quelle che scadono entro `fino`."""
    aperte = [s for s in spese.aperte(con) if s["conto_id"] in p.casse]
    return {"da_parte": _num(Decimal(str(sum(spese.da_parte(s, al) for s in aperte)))),
            "in_arrivo": [{"nome": s["nome"], "data": s["data"][:10], "importo": float(D(s["importo"])), "conto": s["conto"]}
                          for s in aperte if s["data"][:10] <= fino.isoformat()]}


def _da_fare(con: sqlite3.Connection, fino: date) -> list[dict]:
    """Promemoria non fatti e movimenti che si ripetono, fino al giorno `fino` (compresi quelli già scaduti)."""
    voci = [{"data": r["data"][:10], "titolo": r["titolo"], "ricorrente": False} for r in
            tutte(con, "SELECT data, titolo FROM promemoria WHERE fatto_il IS NULL AND data <= ?", fino.isoformat() + "T99")]
    voci += [{"data": r["prossima"][:10], "titolo": r["descrizione"], "ricorrente": True} for r in
             tutte(con, "SELECT prossima, descrizione FROM ricorrenti WHERE prossima <= ?", fino.isoformat() + "T99")]
    return sorted(voci, key=lambda x: x["data"])


# ------------------------------------------------------------------ il resoconto

def _variazione(a: Archivio, p: Perimetro, dal: date, fine: date) -> tuple[dict, dict]:
    """Patrimonio a inizio e fine periodo e la differenza scomposta; anche gli indicatori, per il TWRR."""
    i = indicatori.calcola(a, p, "personalizzato", dal.isoformat(), fine.isoformat())["indicatori"]
    valore_iniziale, valore_finale = i["valore_iniziale"]["valore"], i["valore"]["valore"]
    redditi, imposte, flussi, profitto = (i[k]["valore"] for k in ("redditi", "imposte", "flussi_netti", "profitto"))
    variazione = {
        "iniziale": valore_iniziale, "finale": valore_finale,
        "differenza": _num(Decimal(str(valore_finale)) - Decimal(str(valore_iniziale))),
        "versati": flussi, "mercato": profitto, "redditi": redditi, "imposte": imposte,
        "prezzi": _num(Decimal(str(profitto)) - Decimal(str(redditi)) + Decimal(str(imposte))),
    }
    return variazione, i


def _acquisti_vendite(operazioni: list[dict]) -> tuple[float, float]:
    return (round(sum(o["importo"] for o in operazioni if o["tipo"] == "acquisto"), 2),
            round(sum(o["importo"] for o in operazioni if o["tipo"] == "vendita"), 2))


def _mese_prima_cifre(a: Archivio, p: Perimetro, anno: int, mese: int, primo: date | None) -> dict | None:
    """Le cifre principali del mese precedente, per il confronto (None se in quel mese l'app non ha dati).
    `parziale` se i dati partono a metà di quel mese."""
    pa, pm = _mese_prima(anno, mese)
    inizio, fine = date(pa, pm, 1), _ultimo_giorno(pa, pm)
    if primo is None or fine < primo:
        return None
    dal = max(inizio, primo)
    variazione, i = _variazione(a, p, dal, fine)
    acquisti, vendite = _acquisti_vendite(_operazioni(a, p, dal, fine))
    conti = _conti(a, p, dal, fine)
    return {"mese": _chiave(pa, pm), "nome": _nome(pa, pm), "parziale": dal > inizio,
            "variazione": variazione, "twrr": i["twrr"]["valore"], "acquisti": acquisti, "vendite": vendite,
            "entrate": conti["entrate"], "uscite": conti["uscite"]}


def calcola(con: sqlite3.Connection, a: Archivio, p: Perimetro, mese: str | None = None) -> dict:
    oggi = a.oggi
    anno, m = leggi_mese(mese, oggi)
    primo = a.primo_giorno()
    inizio, fine_mese = date(anno, m, 1), _ultimo_giorno(anno, m)
    in_corso = fine_mese >= oggi
    fine = min(fine_mese, oggi)
    base = {"mese": _chiave(anno, m), "nome": _nome(anno, m), "perimetro": p.nome, "oggi": oggi.isoformat(),
            "mesi": mesi_disponibili(primo, oggi), "in_corso": in_corso,
            "precedente": _chiave(*_mese_prima(anno, m)), "successivo": _chiave(*_mese_dopo(anno, m))}
    if inizio > oggi:
        raise ErroreDati("Questo mese non è ancora cominciato")
    if primo is None or fine < primo:
        return {**base, "senza_dati": True}
    dati_dal = primo.isoformat() if primo > inizio else None
    dal = max(inizio, primo)

    variazione, i = _variazione(a, p, dal, fine)

    obiettivi = ribilancia.leggi_obiettivi(con, p.aggregazione_id) or ribilancia.leggi_obiettivi(con, 0)
    r = rischio.calcola(a, p, obiettivi, "personalizzato", dal.isoformat(), fine.isoformat())
    confronto = None
    if r.get("confronto") and r["confronto"]["riferimento"] is not None:
        c = r["confronto"]
        confronto = {"valore": c["valore"], "riferimento": c["riferimento"], "differenza": c["differenza"],
                     "differenza_pct": c["differenza_pct"], "senza_prezzo": c["senza_prezzo"]}

    operazioni = _operazioni(a, p, dal, fine)
    acquisti, vendite = _acquisti_vendite(operazioni)
    conti = _conti(a, p, dal, fine)

    strumenti = _strumenti(a, p, dal, fine)
    positivi = [x for x in strumenti if x["euro"] > 0]
    negativi = [x for x in reversed(strumenti) if x["euro"] < 0]

    serie = a.serie(p, al=fine)
    ultimo = serie[-1] if serie else None
    punti = [x for x in serie if x.data >= dal]

    # spese previste e «Da fare»: solo per l'ultimo mese chiuso e per quello in corso, perché dicono cosa c'è da fare ora
    ultimo_chiuso = _mese_prima(oggi.year, oggi.month)
    recente = in_corso or (anno, m) == ultimo_chiuso
    fino = _ultimo_giorno(oggi.year, oggi.month)      # fino alla fine del mese in corso

    autonomia = _autonomia(a, p, anno, m, in_corso, primo, ultimo.liquidita if ultimo else None)
    if autonomia is not None:
        autonomia["obiettivo"] = _obiettivo(leggi_obiettivo(con), autonomia)

    return {
        **base, "senza_dati": False, "dal": dal.isoformat(), "al": fine.isoformat(), "dati_dal": dati_dal,
        "variazione": variazione,
        "rendimento": {"twrr": i["twrr"]["valore"], "stato": i["twrr"]["stato"], "confronto": confronto},
        "operazioni": {"elenco": operazioni, "acquisti": acquisti, "vendite": vendite,
                       "pac": _pac(con, p, acquisti)},
        "conti": conti,
        "autonomia": autonomia,
        "mese_prima": _mese_prima_cifre(a, p, anno, m, primo),
        "interessi": _interessi(con, p, oggi, anno, m),
        "strumenti": {"migliori": positivi[:QUANTI_STRUMENTI], "peggiori": negativi[:QUANTI_STRUMENTI],
                      "quanti": len(strumenti)},
        "fasce": _fasce(con, a, p, ultimo),
        "recente": recente,
        "spese": _spese(con, p, fine, fino) if recente else None,
        "da_fare": _da_fare(con, fino) if recente else None,
        "fino_al": fino.isoformat() if recente else None,
        "affidabilita": {"giorni": len(punti),
                         "stimati": sum(1 for x in punti if x.stato == "stimato"),
                         "mancanti": sum(1 for x in punti if x.stato == "mancante"),
                         "strumenti": sorted({a.strumenti[s]["nome"] for x in punti for s in (x.stimati + x.mancanti)})},
    }
