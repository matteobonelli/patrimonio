"""Ribilanciamento sugli obiettivi per strumento, memorizzati per aggregazione.

Due modalità:
- «nuovi_fondi» (nuovi fondi o PAC): si compra soltanto, partendo dagli strumenti sottopesati e privilegiando
  il riequilibrio delle asset class (gli obiettivi per classe si ricavano da quelli per strumento, contando gli
  strumenti misti per le loro percentuali);
- «completo» (vendite e acquisti): si vende ciò che è sopra obiettivo e si ricompra ciò che è sotto.

La liquidità usabile è quella delle casse del perimetro oltre la riserva: la riserva è una percentuale
(predefinita 1%) del patrimonio investito associato a ogni cassa, contando tutti i comparti che la usano; dal totale
si toglie poi la riserva fissa in euro del perimetro (per i conti di sola liquidità, come il fondo d'emergenza) e quanto
dovrebbe essere già da parte per le spese previste sulle sue casse (dati v35, `spese.py`).
Si rispettano le quantità negoziabili (lotto). Simulazione sulle ultime chiusure, obbligazioni tel quel,
senza commissioni, imposte, spread o slippage. Nessun ordine viene eseguito.
"""
from __future__ import annotations

import sqlite3
from decimal import ROUND_DOWN, Decimal

from app.db import tutte
from app.portafoglio.calcoli import fattore
from app.util import D, UNO, ZERO, ErroreDati

from . import obbligazioni
from .classi import ASSET_CLASS
from .motore import Archivio
from .struttura import Perimetro

CENTO = Decimal(100)
MODALITA = ("nuovi_fondi", "completo")

# Stima delle tasse sulle vendite (Italia, 2026; fonti: stampa fiscale, da riverificare): cripto 33% dal 1/1/2026
# (legge 199/2025), titoli di Stato 12,5% (qui: classe «obbligazione»), il resto 26%. Le minusvalenze non danno
# credito: le plusvalenze degli ETF sono redditi di capitale e non si compensano con le perdite (redditi diversi).
ALIQUOTA_CRIPTO, ALIQUOTA_STATO, ALIQUOTA_ORDINARIA = Decimal("33"), Decimal("12.5"), Decimal("26")


def aliquota_plusvalenze(strumento: dict) -> Decimal:
    """Aliquota stimata sulle plusvalenze secondo la classe dello strumento."""
    if (strumento.get("classe") or "") == "cripto" or (strumento.get("ruolo") or "") == "cripto":
        return ALIQUOTA_CRIPTO
    if (strumento.get("classe") or "") == "obbligazione":
        return ALIQUOTA_STATO
    return ALIQUOTA_ORDINARIA
MAX_PASSI = 20000


def leggi_obiettivi(con: sqlite3.Connection, aggregazione_id: int) -> dict[int, Decimal]:
    return {r["strumento_id"]: D(r["pct"]) for r in tutte(
        con, "SELECT strumento_id, pct FROM obiettivi_strumenti WHERE aggregazione_id = ?", aggregazione_id)}


def salva_obiettivi(con: sqlite3.Connection, aggregazione_id: int, obiettivi: dict[int, Decimal]) -> None:
    totale = sum(obiettivi.values(), ZERO)
    if any(v < 0 for v in obiettivi.values()):
        raise ErroreDati("Gli obiettivi non possono essere negativi")
    if obiettivi and abs(totale - CENTO) > Decimal("0.01"):
        raise ErroreDati(f"Gli obiettivi devono sommare 100% (ora {str(totale).replace('.', ',')}%)")
    con.execute("DELETE FROM obiettivi_strumenti WHERE aggregazione_id = ?", (aggregazione_id,))
    for sid, pct in obiettivi.items():
        if pct > 0:
            con.execute("INSERT INTO obiettivi_strumenti (aggregazione_id, strumento_id, pct) VALUES (?, ?, ?)",
                        (aggregazione_id, sid, str(pct)))


LIMITI_FASCIA = ("rossa_min", "verde_min", "verde_max", "rossa_max")   # in ordine crescente


def leggi_fasce(con: sqlite3.Connection, aggregazione_id: int) -> dict[str, dict[str, Decimal | None]]:
    """Fasce per asset class: {classe: {rossa_min, verde_min, verde_max, rossa_max}}, None = limite non indicato."""
    return {r["classe"]: {k: (D(r[k]) if r[k] else None) for k in LIMITI_FASCIA} for r in tutte(
        con, "SELECT * FROM fasce_classi WHERE aggregazione_id = ?", aggregazione_id)}


def controlla_fasce(fasce: dict[str, dict[str, Decimal | None]]) -> None:
    """Classi note, limiti tra 0 e 100 e in ordine: rossa sotto ≤ verde da ≤ verde a ≤ rossa sopra."""
    for classe, limiti in fasce.items():
        nome = ASSET_CLASS.get(classe)
        if nome is None:
            raise ErroreDati(f"Asset class sconosciuta: {classe}")
        presenti = [(k, limiti.get(k)) for k in LIMITI_FASCIA if limiti.get(k) is not None]
        for _, v in presenti:
            if v < 0 or v > CENTO:
                raise ErroreDati(f"Fasce di {nome}: i limiti devono stare tra 0 e 100%")
        for (_, a), (_, b) in zip(presenti, presenti[1:]):
            if a > b:
                raise ErroreDati(f"Fasce di {nome}: i limiti devono crescere (rossa sotto ≤ verde da ≤ verde a ≤ rossa sopra)")


def salva_fasce(con: sqlite3.Connection, aggregazione_id: int, fasce: dict[str, dict[str, Decimal | None]]) -> None:
    """Sostituisce le fasce dell'aggregazione; una classe senza nessun limite non si memorizza."""
    controlla_fasce(fasce)
    con.execute("DELETE FROM fasce_classi WHERE aggregazione_id = ?", (aggregazione_id,))
    for classe, limiti in fasce.items():
        valori = [limiti.get(k) for k in LIMITI_FASCIA]
        if all(v is None for v in valori):
            continue
        con.execute("""INSERT INTO fasce_classi (aggregazione_id, classe, rossa_min, verde_min, verde_max, rossa_max)
                       VALUES (?, ?, ?, ?, ?, ?)""",
                    (aggregazione_id, classe, *("" if v is None else str(v) for v in valori)))


def zona(pct: Decimal, limiti: dict[str, Decimal | None] | None, obiettivo: Decimal, valore: Decimal,
         investito: Decimal) -> dict | None:
    """Zona di un'asset class rispetto alle sue fasce e cosa fare secondo la regola:
    verde → PAC normale; gialla → PAC indirizzato (sotto) o acquisti sospesi (sopra);
    rossa sotto → PIC fino all'obiettivo; rossa sopra → vendita fino all'obiettivo (con il versamento che servirebbe
    in alternativa, per vedere quando un PIC non basta). Senza fasce: None."""
    if not limiti or all(limiti.get(k) is None for k in LIMITI_FASCIA):
        return None
    rossa_min, verde_min = limiti.get("rossa_min"), limiti.get("verde_min")
    verde_max, rossa_max = limiti.get("verde_max"), limiti.get("rossa_max")
    lato = None
    if (verde_min is not None and pct < verde_min) or (verde_min is None and rossa_min is not None and pct < rossa_min):
        lato = "sotto"
    elif (verde_max is not None and pct > verde_max) or (verde_max is None and rossa_max is not None and pct > rossa_max):
        lato = "sopra"
    if lato is None:
        return {"zona": "verde", "lato": None, "indicazione": "pac_normale"}
    rossa = (lato == "sotto" and rossa_min is not None and pct < rossa_min) or \
            (lato == "sopra" and rossa_max is not None and pct > rossa_max)
    t = obiettivo / CENTO
    if not rossa:
        return {"zona": "gialla", "lato": lato, "indicazione": "pac_indirizzato" if lato == "sotto" else "sospendi_acquisti"}
    if lato == "sotto":
        # versamento x sulla classe: (valore + x) / (investito + x) = t
        pic = (t * investito - valore) / (UNO - t) if ZERO < t < UNO else None
        return {"zona": "rossa", "lato": lato, "indicazione": "pic",
                "importo": float(round(pic, 2)) if pic is not None and pic > 0 else None}
    vendita = valore - t * investito                 # si vende e si reinveste nelle altre classi: il totale non cambia
    alternativa = valore / t - investito if t > 0 else None  # versamento sulle altre classi senza vendere
    return {"zona": "rossa", "lato": lato, "indicazione": "vendi",
            "importo": float(round(vendita, 2)) if vendita > 0 else None,
            "versamento_alternativo": float(round(alternativa, 2)) if alternativa is not None and alternativa > 0 else None}


def soglie(valore: Decimal, investito: Decimal, limiti: dict[str, Decimal | None] | None) -> dict | None:
    """Di quanto (in %) deve muoversi il prezzo di un'asset class, con le altre ferme, perché il suo peso arrivi
    a ogni limite delle fasce: V(1+x) / (V(1+x) + R) = p  →  x = p·R / ((1−p)·V) − 1, con R il resto investito.
    None per un limite assente o irraggiungibile (classe vuota, limite al 100%, resto nullo)."""
    if not limiti or all(limiti.get(k) is None for k in LIMITI_FASCIA):
        return None
    resto = investito - valore
    risultato: dict[str, float | None] = {}
    for k in LIMITI_FASCIA:
        p = limiti.get(k)
        if p is None or valore <= 0 or p >= CENTO or (resto <= 0 and p > 0):
            risultato[k] = None
            continue
        t = p / CENTO
        x = (t * resto / ((UNO - t) * valore) - UNO) * CENTO
        risultato[k] = float(round(x, 1))
    return risultato


def _lotto(s: dict) -> Decimal:
    testo = (s.get("lotto") or "").strip().replace(",", ".")
    try:
        valore = Decimal(testo) if testo else ZERO
    except Exception:
        valore = ZERO
    return valore if valore > 0 else ZERO


def _arrotonda_lotto(quantita: Decimal, lotto: Decimal) -> Decimal:
    if quantita <= 0:
        return ZERO
    if lotto > 0:
        return (quantita / lotto).to_integral_value(ROUND_DOWN) * lotto
    return quantita.quantize(Decimal("0.000001"), ROUND_DOWN)


def simula(archivio: Archivio, p: Perimetro, obiettivi: dict[int, Decimal], modalita: str = "nuovi_fondi",
           nuovi_fondi: Decimal = ZERO, riserva_pct: Decimal | None = None,
           fasce: dict[str, dict[str, Decimal | None]] | None = None, riserva_fissa: Decimal | None = None,
           movimento_azioni: Decimal = ZERO, aggiunte: dict[int, Decimal] | None = None,
           solo_nuovi_fondi: bool = False, minimi: dict[int, Decimal] | None = None) -> dict:
    """movimento_azioni: scenario «e se il mercato si muove?», in % sul prezzo della parte azionaria di ogni
    strumento (uno misto si muove per la sua quota di azioni); 0 = prezzi di oggi.
    aggiunte: quantità ipotetiche già comprate (i mesi prima, nel confronto «in N mesi»), sommate a quelle vere.
    solo_nuovi_fondi: si spendono solo i nuovi fondi, non la liquidità già nelle casse.
    minimi: euro da comprare per primi su uno strumento qualunque sia il suo peso (quota minima del PAC); il resto del
    budget si divide come al solito."""
    if modalita not in MODALITA:
        raise ErroreDati("Modalità di ribilanciamento non valida")
    if movimento_azioni <= -CENTO:
        raise ErroreDati("Il movimento dell'azionario deve essere sopra −100%")
    if not obiettivi:
        return {"stato": "nessun_obiettivo"}
    totale_obiettivi = sum(obiettivi.values(), ZERO)
    if abs(totale_obiettivi - CENTO) > Decimal("0.01"):
        return {"stato": "obiettivi_incompleti", "totale_obiettivi": float(totale_obiettivi)}
    riserva_pct = D(p.riserva_pct) if riserva_pct is None else riserva_pct
    riserva_fissa = D(p.riserva_fissa) if riserva_fissa is None else riserva_fissa
    oggi = archivio.oggi
    libro = archivio.libro()

    # --- valore di ogni strumento nel perimetro e prezzo unitario in euro (ultime chiusure, tel quel)
    quantita: dict[int, Decimal] = {}
    costo: dict[int, Decimal] = {}               # costo di carico (corso secco) delle quantità vere, per le tasse
    for (sid, cid), pos in libro.items():
        if cid in p.comparti and pos.quantita > 0:
            quantita[sid] = quantita.get(sid, ZERO) + pos.quantita
            costo[sid] = costo.get(sid, ZERO) + pos.costo_eur
    quantita_vera = dict(quantita)
    for sid, q in (aggiunte or {}).items():
        if q:
            quantita[sid] = quantita.get(sid, ZERO) + q
    minimi = {sid: v for sid, v in (minimi or {}).items() if v > 0}
    strumenti = sorted(set(quantita) | set(obiettivi) | set(minimi))
    unitario: dict[int, Decimal] = {}
    secco: dict[int, Decimal] = {}               # quota del prezzo senza rateo (per la plusvalenza)
    problemi: list[str] = []
    for sid in strumenti:
        s = archivio.strumenti.get(sid)
        if s is None:
            problemi.append(f"Lo strumento {sid} negli obiettivi non esiste più")
            continue
        prezzo, stato, _ = archivio.prezzo(sid, oggi, ultime_chiusure=True)
        cambio, _ = archivio.cambio(s["valuta"], oggi)
        if prezzo is None or cambio is None or prezzo <= 0:
            problemi.append(f"{s['nome']}: manca la quotazione, non posso simulare")
            continue
        f = fattore(s)
        valore = prezzo * f
        if obbligazioni.e_obbligazione(s):
            r = obbligazioni.rateo(s, UNO, oggi, f)
            valore += r or ZERO
        unitario[sid] = valore / cambio
        secco[sid] = prezzo * f / valore if valore > 0 else UNO
    if problemi:
        return {"stato": "dati_mancanti", "problemi": problemi}

    valori_oggi = {sid: quantita.get(sid, ZERO) * unitario[sid] for sid in strumenti}
    if movimento_azioni:
        for sid in strumenti:
            unitario[sid] *= UNO + movimento_azioni / CENTO * archivio.classi[sid].get("azioni", ZERO)
    valori = {sid: quantita.get(sid, ZERO) * unitario[sid] for sid in strumenti}
    investito = sum(valori.values(), ZERO)

    # --- casse, riserva e liquidità usabile
    saldi = archivio.saldi_al(oggi)
    casse = []
    disponibile = ZERO
    for k in sorted(p.casse):
        conto = archivio.conti.get(k)
        if not conto:
            continue
        comparti_cassa = {c["id"] for c in archivio.comparti.values() if c["cassa_id"] == k}
        comparti_cassa |= {cid for cid, conto_id in archivio.legami if conto_id == k}
        investito_cassa = ZERO
        for (sid, cid), pos in libro.items():
            if cid in comparti_cassa and pos.quantita > 0 and sid in archivio.strumenti:
                u = unitario.get(sid)
                if u is None:
                    prezzo, _, _ = archivio.prezzo(sid, oggi, ultime_chiusure=True)
                    cambio, _ = archivio.cambio(archivio.strumenti[sid]["valuta"], oggi)
                    u = (prezzo * fattore(archivio.strumenti[sid]) / cambio) if prezzo and cambio else ZERO
                investito_cassa += pos.quantita * u
        riserva = investito_cassa * riserva_pct / CENTO
        saldo = saldi.get(k, ZERO)
        usabile = max(ZERO, saldo - riserva)
        disponibile += usabile
        casse.append({"conto_id": k, "nome": conto["nome"], "saldo": float(round(saldo, 2)),
                      "investito_associato": float(round(investito_cassa, 2)), "riserva": float(round(riserva, 2)),
                      "usabile": float(round(usabile, 2)), "carenza": float(round(max(ZERO, riserva - saldo), 2)),
                      "condivisa": len(comparti_cassa) > 1})
    usabile_casse = disponibile
    riserva_spese = D(p.riserva_spese)            # spese previste: già da parte oggi sulle casse del perimetro
    disponibile = max(ZERO, usabile_casse - riserva_fissa - riserva_spese)
    carenza_fissa = max(ZERO, riserva_fissa + riserva_spese - usabile_casse)
    budget = (ZERO if solo_nuovi_fondi else disponibile) + max(ZERO, nuovi_fondi)
    base = investito + budget                     # patrimonio investibile su cui si calcolano gli obiettivi
    obiettivo_valore = {sid: obiettivi.get(sid, ZERO) * base / CENTO for sid in strumenti}

    # obiettivi per asset class ricavati da quelli per strumento
    classi_obiettivo: dict[str, Decimal] = {}
    for sid in strumenti:
        for classe, quota in archivio.classi[sid].items():
            classi_obiettivo[classe] = classi_obiettivo.get(classe, ZERO) + obiettivi.get(sid, ZERO) * quota

    def classi_valore(v: dict[int, Decimal]) -> dict[str, Decimal]:
        risultato: dict[str, Decimal] = {}
        for sid, valore in v.items():
            for classe, quota in archivio.classi[sid].items():
                risultato[classe] = risultato.get(classe, ZERO) + valore * quota
        return risultato

    operazioni = {sid: ZERO for sid in strumenti}       # quantità (+ acquisto, − vendita)
    nuovi = dict(valori)
    cassa = budget

    if modalita == "completo":
        for sid in strumenti:
            eccesso = nuovi[sid] - obiettivo_valore[sid]
            if eccesso <= 0:
                continue
            q = min(quantita.get(sid, ZERO), _arrotonda_lotto(eccesso / unitario[sid], _lotto(archivio.strumenti[sid])))
            if q <= 0:
                continue
            operazioni[sid] -= q
            nuovi[sid] -= q * unitario[sid]
            cassa += q * unitario[sid]

    # quota minima: prima di tutto, anche su uno strumento sopra peso (nei limiti dei soldi e dei lotti)
    for sid, importo in minimi.items():
        q = _arrotonda_lotto(min(importo, cassa) / unitario[sid], _lotto(archivio.strumenti[sid]))
        if q > 0:
            operazioni[sid] += q
            nuovi[sid] += q * unitario[sid]
            cassa -= q * unitario[sid]

    # acquisti: un passo alla volta sullo strumento la cui asset class è più sottopesata
    passo_minimo = max(Decimal("1"), cassa / 500)
    for _ in range(MAX_PASSI):
        attuali_classi = classi_valore(nuovi)
        migliore, punteggio_migliore = None, None
        for sid in strumenti:
            deficit = obiettivo_valore[sid] - nuovi[sid]
            if deficit <= Decimal("0.01"):
                continue
            lotto = _lotto(archivio.strumenti[sid])
            costo_minimo = lotto * unitario[sid] if lotto > 0 else min(deficit, passo_minimo)
            if costo_minimo > cassa or costo_minimo <= 0:
                continue
            if lotto > 0 and costo_minimo > deficit + unitario[sid] * lotto / 2:
                continue                          # un lotto intero sorpasserebbe troppo l'obiettivo
            classe_deficit = sum(((classi_obiettivo.get(c, ZERO) * base / CENTO - attuali_classi.get(c, ZERO)) * q
                                  for c, q in archivio.classi[sid].items()), ZERO)
            punteggio = (classe_deficit, deficit / base if base else ZERO)
            if punteggio_migliore is None or punteggio > punteggio_migliore:
                migliore, punteggio_migliore = sid, punteggio
        if migliore is None:
            break
        lotto = _lotto(archivio.strumenti[migliore])
        if lotto > 0:
            q = lotto
        else:
            importo = min(obiettivo_valore[migliore] - nuovi[migliore], passo_minimo, cassa)
            q = _arrotonda_lotto(importo / unitario[migliore], ZERO)
            if q <= 0:
                break
        operazioni[migliore] += q
        nuovi[migliore] += q * unitario[migliore]
        cassa -= q * unitario[migliore]

    investito_finale = sum(nuovi.values(), ZERO)
    righe = []
    tasse_totali = ZERO
    for sid in strumenti:
        s = archivio.strumenti[sid]
        q = operazioni[sid]
        fisco = {}
        if q < 0 and quantita_vera.get(sid, ZERO) > 0:
            # plusvalenza a costo medio ponderato, sul prezzo senza rateo (con lo scenario, se c'è)
            venduta = min(-q, quantita_vera[sid])
            plus = venduta * (unitario[sid] * secco[sid] - costo.get(sid, ZERO) / quantita_vera[sid])
            aliquota = aliquota_plusvalenze(s)
            tasse = max(ZERO, plus) * aliquota / CENTO
            tasse_totali += tasse
            fisco = {"plusvalenza": float(round(plus, 2)), "aliquota": float(aliquota), "tasse_stimate": float(round(tasse, 2))}
        righe.append({**fisco,
            "strumento_id": sid, "nome": s["nome"], "isin": s["isin"], "ticker": s["sigla"] or s["simbolo"],
            "prezzo_unitario_eur": float(round(unitario[sid], 6)), "lotto": float(_lotto(s)) or None,
            "quantita_attuale": float(quantita.get(sid, ZERO)), "valore_attuale": float(round(valori[sid], 2)),
            "pct_attuale": _pct(valori[sid], investito), "obiettivo_pct": float(obiettivi.get(sid, ZERO)),
            "azione": "acquista" if q > 0 else "vendi" if q < 0 else "",
            "quantita": float(abs(q)), "importo": float(round(abs(q) * unitario[sid], 2)),
            "valore_finale": float(round(nuovi[sid], 2)), "pct_finale": _pct(nuovi[sid], investito_finale),
            "scostamento_finale": round((_pct(nuovi[sid], investito_finale) or 0) - float(obiettivi.get(sid, ZERO)), 2),
        })
    righe.sort(key=lambda r: -r["obiettivo_pct"])
    c_att, c_fin, c_oggi = classi_valore(valori), classi_valore(nuovi), classi_valore(valori_oggi)
    investito_oggi = sum(valori_oggi.values(), ZERO)
    classi = [{"classe": c, "nome": ASSET_CLASS.get(c, c), "attuale": _pct(c_att.get(c, ZERO), investito),
               "obiettivo": float(round(classi_obiettivo.get(c, ZERO), 2)), "finale": _pct(c_fin.get(c, ZERO), investito_finale)}
              for c in ASSET_CLASS if classi_obiettivo.get(c) or c_att.get(c)]
    for c in classi:
        c["scostamento_finale"] = round((c["finale"] or 0) - c["obiettivo"], 2)
        limiti = (fasce or {}).get(c["classe"])
        c["fasce"] = {k: (None if v is None else float(v)) for k, v in limiti.items()} if limiti else None
        c["zona"] = zona(c_att.get(c["classe"], ZERO) / investito * CENTO if investito > 0 else ZERO, limiti,
                         classi_obiettivo.get(c["classe"], ZERO), c_att.get(c["classe"], ZERO), investito)
        c["oggi"] = _pct(c_oggi.get(c["classe"], ZERO), investito_oggi)       # peso ai prezzi di oggi, senza scenario
        c["soglie"] = soglie(c_oggi.get(c["classe"], ZERO), investito_oggi, limiti)   # sempre dai prezzi di oggi
    acquisti = sum((D(r["importo"]) for r in righe if r["azione"] == "acquista"), ZERO)
    vendite = sum((D(r["importo"]) for r in righe if r["azione"] == "vendi"), ZERO)
    return {
        "stato": "ok", "modalita": modalita, "perimetro": p.nome, "riserva_pct": float(riserva_pct),
        "movimento_azioni": float(movimento_azioni), "investito_oggi": float(round(investito_oggi, 2)),
        "riserva_fissa": float(round(riserva_fissa, 2)), "riserva_spese": float(round(riserva_spese, 2)),
        "liquidita_casse": float(round(usabile_casse, 2)),
        "nuovi_fondi": float(nuovi_fondi), "liquidita_usabile": float(round(disponibile, 2)),
        "budget": float(round(budget, 2)), "acquisti": float(round(acquisti, 2)), "vendite": float(round(vendite, 2)),
        "tasse_stimate": float(round(tasse_totali, 2)),
        "liquidita_residua": float(round(cassa, 2)), "investito_attuale": float(round(investito, 2)),
        "investito_finale": float(round(investito_finale, 2)),
        "carenza_riserva": float(round(sum((D(c["carenza"]) for c in casse), ZERO) + carenza_fissa, 2)),
        "righe": righe, "classi": classi, "casse": casse,
        "nota": ("Simulazione sulle ultime chiusure disponibili, obbligazioni tel quel, senza commissioni, imposte, "
                 "spread o slippage. Nessun ordine viene eseguito."),
    }


MESI_MIN, MESI_MAX = 2, 12


def _passo(sim: dict) -> dict:
    """Riassunto di un mese del confronto: ordini, pesi finali delle classi e scarto massimo dall'obiettivo."""
    classi = [{"classe": c["classe"], "nome": c["nome"], "obiettivo": c["obiettivo"], "finale": c["finale"]}
              for c in sim["classi"]]
    return {"ordini": [{"strumento_id": r["strumento_id"], "nome": r["nome"], "quantita": r["quantita"], "importo": r["importo"]}
                       for r in sim["righe"] if r["azione"] == "acquista"],
            "acquisti": sim["acquisti"], "residuo": sim["liquidita_residua"], "classi": classi,
            "scarto": max((abs(c["finale"] - c["obiettivo"]) for c in classi if c["finale"] is not None), default=0.0)}


def confronta_rate(archivio: Archivio, p: Perimetro, obiettivi: dict[int, Decimal], extra: Decimal, pac: Decimal,
                   mesi: int, fasce: dict[str, dict[str, Decimal | None]] | None = None,
                   movimento_azioni: Decimal = ZERO) -> dict:
    """Confronto «tutto subito» contro «in N mesi» per un importo extra (per esempio la tredicesima), con il PAC
    normale che continua. Ogni mese si compra come in «Nuovi fondi / PAC», partendo dagli acquisti dei mesi prima;
    si spendono solo i soldi nuovi (non la liquidità già in cassa) e quel che avanza per i lotti passa al mese dopo.
    Prezzi fermi a oggi (o allo scenario sull'azionario): mostra pesi e ordini, non dice cosa renderà di più."""
    if extra <= 0:
        raise ErroreDati("Scrivi l'importo extra da investire")
    if pac < 0:
        raise ErroreDati("Il PAC mensile non può essere negativo")
    if not MESI_MIN <= mesi <= MESI_MAX:
        raise ErroreDati(f"I mesi devono essere tra {MESI_MIN} e {MESI_MAX}")

    def un_mese(fondi: Decimal, aggiunte: dict[int, Decimal]) -> dict:
        return simula(archivio, p, obiettivi, "nuovi_fondi", fondi, fasce=fasce, movimento_azioni=movimento_azioni,
                      aggiunte=aggiunte, solo_nuovi_fondi=True)

    subito = un_mese(pac + extra, {})
    if subito.get("stato") != "ok":
        return subito
    rata = extra / mesi
    aggiunte: dict[int, Decimal] = {}
    avanzo = ZERO
    righe = []
    mese_pari = None
    s_subito = _passo(subito)
    for m in range(1, mesi + 1):
        sim = un_mese(pac + rata + avanzo, dict(aggiunte))
        if sim.get("stato") != "ok":
            return sim
        for r in sim["righe"]:
            if r["azione"] == "acquista":
                aggiunte[r["strumento_id"]] = aggiunte.get(r["strumento_id"], ZERO) + D(str(r["quantita"]))
        avanzo = D(str(sim["liquidita_residua"]))
        passo = _passo(sim)
        passo.update({"mese": m, "versato": float(round(pac + rata, 2)),
                      "extra_da_investire": float(round(extra - rata * m, 2))})
        if mese_pari is None and passo["scarto"] <= s_subito["scarto"] + 0.1:
            mese_pari = m
        righe.append(passo)
    return {"stato": "ok", "extra": float(extra), "pac": float(pac), "mesi": mesi, "rata": float(round(rata, 2)),
            "movimento_azioni": float(movimento_azioni), "subito": s_subito, "rate": righe, "mese_pari": mese_pari,
            "nota": ("Prezzi fermi a oggi" + (" con l'azionario mosso del " + str(movimento_azioni).replace(".", ",") + "%"
                                              if movimento_azioni else "") +
                     ": il confronto mostra pesi e ordini, non quale scelta renderà di più. Conta solo i soldi nuovi "
                     "(extra e PAC), non la liquidità già in cassa. Nessun ordine viene eseguito.")}


MESI_RIENTRO = 24


def fuori_verde(sim: dict) -> list[dict]:
    return [c for c in sim["classi"] if c.get("zona") and c["zona"]["zona"] != "verde"]


def mesi_rientro(archivio: Archivio, p: Perimetro, obiettivi: dict[int, Decimal], pac: Decimal,
                 fasce: dict[str, dict[str, Decimal | None]] | None = None, movimento_azioni: Decimal = ZERO,
                 minimi: dict[int, Decimal] | None = None) -> dict | None:
    """Quanti mesi di PAC indirizzato (solo i soldi del PAC, prezzi fermi a oggi o allo scenario) servono perché
    tutte le classi tornino in verde. Ogni mese si compra come in «Nuovi fondi / PAC», partendo dagli acquisti dei
    mesi prima; quel che avanza per i lotti passa al mese dopo. None se tutto è già in verde o non c'è PAC.
    Una classe in gialla sopra rientra perché il PAC non la compra e il suo peso si diluisce.
    minimi: quota minima del PAC (euro per strumento), comprata ogni mese come nel PAC del mese."""
    if pac <= 0:
        return None
    aggiunte: dict[int, Decimal] = {}
    avanzo = ZERO
    classi_mese: dict[str, int | None] = {}
    nomi: dict[str, str] = {}
    tutto_verde: int | None = None               # primo mese con tutte le classi in verde
    for m in range(MESI_RIENTRO + 1):            # m = mesi di PAC già fatti
        sim = simula(archivio, p, obiettivi, "nuovi_fondi", pac + avanzo, fasce=fasce, movimento_azioni=movimento_azioni,
                     aggiunte=dict(aggiunte), solo_nuovi_fondi=True, minimi=minimi)
        if sim.get("stato") != "ok":
            return None
        fuori = fuori_verde(sim)
        if m == 0:
            if not fuori:
                return None
            for c in fuori:
                classi_mese[c["classe"]], nomi[c["classe"]] = None, c["nome"]
            rossa = any(c["zona"]["zona"] == "rossa" for c in fuori)
        for k in classi_mese:
            if classi_mese[k] is None and all(c["classe"] != k for c in fuori):
                classi_mese[k] = m
        if not fuori:
            tutto_verde = m
            break
        for r in sim["righe"]:
            if r["azione"] == "acquista":
                aggiunte[r["strumento_id"]] = aggiunte.get(r["strumento_id"], ZERO) + D(str(r["quantita"]))
        avanzo = D(str(sim["liquidita_residua"]))
    return {"pac": float(pac), "limite": MESI_RIENTRO, "rossa": rossa,
            "mesi": tutto_verde,                  # None = non rientra entro il limite
            "classi": [{"classe": k, "nome": nomi[k], "mesi": v} for k, v in classi_mese.items()]}


def _pct(valore: Decimal, totale: Decimal) -> float | None:
    return float(round(valore / totale * CENTO, 2)) if totale > 0 else None

