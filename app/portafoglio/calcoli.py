"""Calcoli: carico delle posizioni, valori in euro, variazione di oggi, totale."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

from app.db import tutte
from app.util import (D, ROMA, UNO, ZERO, ErroreDati, arrotonda, borsa_aperta, da_cent, da_iso, data_it,
                   iso, testo_dec, ultima_chiusura_borsa, virgola)

CLASSI = {"azione": "Azioni", "etf": "ETF", "cripto": "Cripto", "obbligazione": "Obbligazioni"}
TIPI_CONTO = {
    "conto_corrente": "Conto corrente",
    "contanti": "Contanti",
    "conto_deposito": "Conto deposito",
    "prepagata": "Carta prepagata",
}
FONTI = ("finnhub", "yahoo", "kraken", "coingecko", "manuale")
VALUTE = ("EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD", "SEK", "NOK", "DKK", "PLN")
PERCENTO = Decimal("0.01")

# Dopo quanti secondi un prezzo è considerato "in ritardo".
SOGLIA_RITARDO = 300
SOGLIA_COINGECKO = 660
SOGLIA_YAHOO = 660              # Yahoo viene interrogato ogni 5 minuti


@dataclass
class Contesto:
    """Tutto ciò che serve per giudicare se un dato è attuale."""
    ora: datetime
    oggi: date
    aperto: bool                          # mercato USA aperto adesso
    ultima_chiusura: datetime             # ultima chiusura USA già avvenuta
    soglia_azioni: int = SOGLIA_RITARDO
    cambi_aperti: bool = True
    ultima_chiusura_cambi: datetime | None = None
    soglia_cambi: int = 660
    cambi_live: bool = False              # è configurata una fonte di cambi durante la giornata


@dataclass
class Carico:
    quantita: Decimal = ZERO
    costo_val: Decimal = ZERO             # costo residuo nella valuta dello strumento
    costo_eur: Decimal = ZERO             # costo residuo in euro, al cambio di ogni acquisto
    realizzato_eur: Decimal = ZERO        # guadagno o perdita delle vendite, in euro
    acquisti_oggi_eur: Decimal = ZERO
    vendite_oggi_eur: Decimal = ZERO
    quantita_ieri: Decimal = ZERO
    operazioni: int = field(default=0)


def fattore(strumento: dict) -> Decimal:
    """Valore di un'unità per ogni punto di prezzo: il moltiplicatore dello strumento se indicato (versione 27),
    altrimenti 0,01 per chi è quotato in percentuale del valore nominale (obbligazioni) e 1 per gli altri."""
    m = (strumento.get("moltiplicatore") or "").strip()
    if m:
        return D(m)
    return PERCENTO if strumento["quotazione"] == "percentuale" else UNO


def ordina(operazioni: list[dict]) -> list[dict]:
    # Nello stesso giorno gli acquisti vengono prima delle vendite.
    return sorted(operazioni, key=lambda o: (o["data"], 0 if o["tipo"] == "acquisto" else 1, o["id"]))


def carico(strumento: dict, operazioni: list[dict], *, fino_a: str | None = None,
           giorno: str | None = None) -> Carico:
    """Quantità e costo di carico col metodo del costo medio ponderato.

    `fino_a` limita alle operazioni fino a quella data (compresa).
    `giorno` è la data di oggi: serve a separare acquisti e vendite del giorno.
    Solleva ErroreDati se una vendita supera la quantità posseduta.
    """
    c = Carico()
    f = fattore(strumento)
    for o in ordina(operazioni):
        if fino_a and o["data"] > fino_a:
            break
        if o["tipo"] == "trasferimento":           # passa da un comparto all'altro: per il totale non cambia nulla
            continue
        q, prezzo = D(o["quantita"]), D(o["prezzo"])
        commissioni, cambio = D(o["commissioni"] or "0"), D(o["cambio"] or "1")
        commissioni += D(o.get("imposte") or "0")          # le imposte pesano sul carico come le commissioni
        stessa_valuta = o["valuta"] == strumento["valuta"]
        lordo = q * prezzo * f
        lordo_eur = lordo / cambio if stessa_valuta else lordo
        del_giorno = giorno is not None and o["data"] == giorno
        if o["tipo"] == "acquisto":
            totale = lordo + commissioni
            c.costo_val += totale if stessa_valuta else totale * cambio
            c.costo_eur += totale / cambio if stessa_valuta else totale
            c.quantita += q
            if del_giorno:
                c.acquisti_oggi_eur += lordo_eur
        else:
            if q > c.quantita:
                raise ErroreDati(
                    f"Vendita del {data_it(o['data'])}: {testo_dec(q).replace('.', ',')} unità, "
                    f"ma a quella data ne possedevi {testo_dec(c.quantita).replace('.', ',')}"
                )
            netto = lordo - commissioni
            ricavo_eur = netto / cambio if stessa_valuta else netto
            quota = q / c.quantita
            c.realizzato_eur += ricavo_eur - c.costo_eur * quota
            c.costo_val -= c.costo_val * quota
            c.costo_eur -= c.costo_eur * quota
            c.quantita -= q
            if c.quantita == 0:
                c.costo_val = c.costo_eur = ZERO
            if del_giorno:
                c.vendite_oggi_eur += lordo_eur
        if not del_giorno:
            c.quantita_ieri = c.quantita
        c.operazioni += 1
    return c


def operazioni_per_strumento(con: sqlite3.Connection) -> dict[int, list[dict]]:
    gruppi: dict[int, list[dict]] = {}
    for o in tutte(con, "SELECT * FROM operazioni WHERE tipo <> 'trasferimento'"):
        gruppi.setdefault(o["strumento_id"], []).append(o)
    return gruppi


def totale_operazione_eur(strumento: dict, o: dict) -> Decimal:
    """Quanto vale in euro un acquisto (costo, commissioni comprese) o una vendita (incasso, al netto delle commissioni)."""
    lordo = D(o["quantita"]) * D(o["prezzo"]) * fattore(strumento) + D(o.get("rateo") or "0")
    commissioni = D(o["commissioni"] or "0") + D(o.get("imposte") or "0")
    # Acquisto: controvalore + rateo + commissioni + imposte. Vendita: controvalore + rateo − commissioni − imposte.
    totale = lordo + commissioni if o["tipo"] == "acquisto" else lordo - commissioni
    return totale / D(o["cambio"]) if o["valuta"] == strumento["valuta"] else totale


def strumenti_aperti(con: sqlite3.Connection) -> list[dict]:
    """Gli strumenti di cui si possiede ancora una quantità."""
    operazioni = operazioni_per_strumento(con)
    aperti = []
    for s in tutte(con, "SELECT * FROM strumenti ORDER BY id"):
        try:
            if carico(s, operazioni.get(s["id"], [])).quantita > 0:
                aperti.append(s)
        except ErroreDati:
            continue
    return aperti


# ------------------------------------------------------------------- cambi

def cambio_corrente(con: sqlite3.Connection, valuta: str, ctx: Contesto) -> dict | None:
    """Cambio da usare adesso: {tasso, prec, stato, fonte, ora, data}.

    stato: "ok" (aggiornato), "bce" (cambio giornaliero BCE), "ritardo" (dato vecchio).
    `prec` è la chiusura precedente se la quotazione è di oggi, altrimenti uguale a `tasso`.
    """
    if valuta == "EUR":
        return {"tasso": UNO, "prec": UNO, "stato": "ok", "fonte": None, "ora": None, "data": None}
    oggi_iso = ctx.oggi.isoformat()
    bce = tutte(con, "SELECT data, tasso FROM cambi WHERE valuta = ? ORDER BY data DESC LIMIT 2", valuta)
    r = con.execute("SELECT * FROM cambi_attuali WHERE valuta = ?", (valuta,)).fetchone()
    if r:
        scaricato = da_iso(r["ora_scaricamento"])
        if ctx.cambi_aperti:
            attuale = (ctx.ora - scaricato).total_seconds() <= ctx.soglia_cambi
        else:
            attuale = ctx.ultima_chiusura_cambi is None or scaricato >= ctx.ultima_chiusura_cambi
        tasso = D(r["tasso"])
        di_oggi = (r["data_quotazione"] or "") >= oggi_iso
        prec = D(r["chiusura_prec"]) if r["chiusura_prec"] and di_oggi else tasso
        dato = {"tasso": tasso, "prec": prec, "fonte": "twelvedata",
                "ora": r["ora_quotazione"] or r["ora_scaricamento"], "data": None}
        if attuale:
            return {**dato, "stato": "ok"}
        # Dato vecchio: lo si usa solo se la BCE non ne ha uno più recente.
        if not bce or bce[0]["data"] <= scaricato.astimezone(ROMA).date().isoformat():
            return {**dato, "stato": "ritardo"}
    if bce:
        tasso = D(bce[0]["tasso"])
        prec = D(bce[1]["tasso"]) if len(bce) > 1 and bce[0]["data"] == oggi_iso else tasso
        vecchio = (ctx.oggi - date.fromisoformat(bce[0]["data"])).days > 4
        atteso_live = ctx.cambi_live and ctx.cambi_aperti
        return {"tasso": tasso, "prec": prec, "fonte": "bce", "ora": None, "data": bce[0]["data"],
                "stato": "ritardo" if vecchio or atteso_live else "bce"}
    return None


# ------------------------------------------------------------------ prezzi

def prezzo_corrente(s: dict, attuale: dict | None, manuale: dict | None, ctx: Contesto) -> dict:
    """Prezzo e sua affidabilità.

    stato: "ok", "chiuso" (ultima chiusura), "ritardo", "manuale", "non_disponibile".
    """
    r = {"stato": "non_disponibile", "prezzo": None, "prec": None, "ora_quotazione": None,
         "ora_scaricamento": None, "seduta_oggi": False, "data_manuale": None, "motivo": None}
    if s["fonte"] == "manuale":
        if manuale:
            r.update(stato="manuale", prezzo=D(manuale["prezzo"]), data_manuale=manuale["data"])
        else:
            r["motivo"] = "Nessun prezzo inserito"
        return r
    if not attuale or not attuale.get("prezzo"):
        r["motivo"] = (attuale or {}).get("errore") or "Prezzo non ancora scaricato"
        return r
    scaricato = da_iso(attuale["ora_scaricamento"])
    quotato = da_iso(attuale["ora_quotazione"]) or scaricato
    eta = (ctx.ora - scaricato).total_seconds()
    r.update(
        prezzo=D(attuale["prezzo"]),
        prec=D(attuale["chiusura_prec"]) if attuale.get("chiusura_prec") else None,
        ora_quotazione=iso(quotato), ora_scaricamento=iso(scaricato), motivo=attuale.get("errore"),
    )
    if s["fonte"] == "finnhub":
        if ctx.aperto:
            r["stato"] = "ok" if eta <= ctx.soglia_azioni else "ritardo"
        else:
            # "Mercato chiuso" vale solo se il prezzo è stato scaricato dopo l'ultima chiusura.
            r["stato"] = "chiuso" if scaricato >= ctx.ultima_chiusura else "ritardo"
        r["seduta_oggi"] = quotato.astimezone(ROMA).date() == ctx.oggi
    elif s["fonte"] == "yahoo":
        # Borse europee: orario della borsa del simbolo, non quello di New York.
        if borsa_aperta(s["simbolo"], ctx.ora):
            r["stato"] = "ok" if eta <= SOGLIA_YAHOO else "ritardo"
        else:
            r["stato"] = "chiuso" if scaricato >= ultima_chiusura_borsa(s["simbolo"], ctx.ora) else "ritardo"
        r["seduta_oggi"] = quotato.astimezone(ROMA).date() == ctx.oggi
    else:
        soglia = SOGLIA_RITARDO if s["fonte"] == "kraken" else SOGLIA_COINGECKO
        r["stato"] = "ok" if eta <= soglia else "ritardo"
        r["seduta_oggi"] = True
    return r


def con_quotazione_europea(s: dict, info: dict, europeo: dict | None, cambio: dict | None, ctx: Contesto) -> dict | None:
    """Titolo USA con mercato USA chiuso: se una borsa europea ha scambiato dopo l'ultima quotazione USA,
    restituisce `info` col prezzo europeo (in euro, riportato nella valuta dello strumento). La chiusura
    USA diventa il prezzo di riferimento per la variazione. Altrimenti None."""
    if (s["fonte"] != "finnhub" or not s.get("simbolo_eu") or ctx.aperto or not europeo
            or not europeo.get("prezzo") or not info["prezzo"] or not cambio or s["valuta"] == "EUR"):
        return None
    scaricato = da_iso(europeo["ora_scaricamento"])
    quotato = da_iso(europeo["ora_quotazione"]) or scaricato
    if quotato <= da_iso(info["ora_quotazione"]):
        return None                       # la quotazione USA è più recente: resta quella
    eta = (ctx.ora - scaricato).total_seconds()
    if borsa_aperta(s["simbolo_eu"], ctx.ora):
        stato = "ok" if eta <= SOGLIA_YAHOO else "ritardo"
    else:
        stato = "chiuso" if scaricato >= ultima_chiusura_borsa(s["simbolo_eu"], ctx.ora) else "ritardo"
    return {**info, "prezzo": D(europeo["prezzo"]) * cambio["tasso"], "prec": info["prezzo"], "stato": stato,
            "ora_quotazione": iso(quotato), "ora_scaricamento": iso(scaricato), "seduta_oggi": True,
            "europeo": {"simbolo": s["simbolo_eu"], "ora": iso(quotato), "prezzo_eur": D(europeo["prezzo"])}}


# -------------------------------------------------------------- panoramica

def saldi_conti(con: sqlite3.Connection) -> list[dict]:
    return tutte(con, """
        SELECT c.id, c.nome, c.tipo, c.saldo_aggiornato_il, c.tasso, c.tasso_nuovo, c.tasso_dal, c.soglia_bollo_cent,
               c.tasso_fino_al, c.interessi_giorno, c.interessi_netti,
               COALESCE(SUM(m.importo_cent), 0) AS saldo_cent, COUNT(m.id) AS movimenti
        FROM conti c LEFT JOIN movimenti m ON m.conto_id = c.id
        GROUP BY c.id ORDER BY c.nome COLLATE NOCASE""")


def tasso_in_vigore(conto: dict, giorno: date) -> Decimal | None:
    """Tasso annuo (%) valido nel giorno indicato, tenendo conto di un cambio di tasso programmato."""
    if conto.get("tasso_nuovo") and conto.get("tasso_dal") and giorno.isoformat() >= conto["tasso_dal"]:
        return D(conto["tasso_nuovo"])
    return D(conto["tasso"]) if conto.get("tasso") else None


def giacenza_media(con: sqlite3.Connection, conto_id: int, anno: int, fino_a: date) -> dict | None:
    """Saldo medio giornaliero dell'anno, dal 1° gennaio (o dal primo movimento) fino a `fino_a`."""
    primo = con.execute("SELECT MIN(data) FROM movimenti WHERE conto_id = ?", (conto_id,)).fetchone()[0]
    if not primo:
        return None
    inizio = max(date(anno, 1, 1), date.fromisoformat(primo))
    if inizio > fino_a:
        return None
    saldo = con.execute("SELECT COALESCE(SUM(importo_cent), 0) FROM movimenti WHERE conto_id = ? AND data < ?",
                        (conto_id, inizio.isoformat())).fetchone()[0]
    per_giorno = dict(con.execute("""SELECT data, SUM(importo_cent) FROM movimenti
                                     WHERE conto_id = ? AND data >= ? AND data <= ? GROUP BY data""",
                                  (conto_id, inizio.isoformat(), fino_a.isoformat())).fetchall())
    somma, giorni = 0, 0
    for giorno in giorni_tra(inizio, fino_a):
        saldo += per_giorno.get(giorno.isoformat(), 0)
        somma += saldo
        giorni += 1
    return {"valore": da_cent(somma) / giorni, "dal": inizio.isoformat(), "giorni": giorni}


def panoramica(con: sqlite3.Connection, ctx: Contesto) -> dict:
    """Fotografia completa del patrimonio in questo momento."""
    conti = []
    liquidita = ZERO
    for c in saldi_conti(con):
        saldo = da_cent(c["saldo_cent"])
        liquidita += saldo
        tasso = tasso_in_vigore(c, ctx.oggi)
        giacenza = giacenza_media(con, c["id"], ctx.oggi.year, ctx.oggi)
        soglia = da_cent(c["soglia_bollo_cent"]) if c["soglia_bollo_cent"] is not None else None
        conti.append({"id": c["id"], "nome": c["nome"], "tipo": c["tipo"],
                      "tipo_nome": TIPI_CONTO.get(c["tipo"], c["tipo"]), "saldo": float(saldo),
                      "aggiornato_il": c["saldo_aggiornato_il"], "movimenti": c["movimenti"],
                      "tasso": c["tasso"], "tasso_nuovo": c["tasso_nuovo"], "tasso_dal": c["tasso_dal"],
                      "tasso_fino_al": c["tasso_fino_al"], "interessi_giorno": c["interessi_giorno"],
                      "interessi_netti": bool(c["interessi_netti"]),
                      "tasso_attuale": virgola(tasso, 4),
                      "interesse_annuo": virgola(saldo * tasso / 100) if tasso is not None and saldo > 0 else None,
                      "soglia_bollo": float(soglia) if soglia is not None else None,
                      "giacenza_media": virgola(giacenza["valore"]) if giacenza else None,
                      "giacenza_dal": giacenza["dal"] if giacenza else None,
                      "bollo_stato": None if soglia is None or not giacenza else
                                     "superato" if giacenza["valore"] > soglia else
                                     "vicino" if giacenza["valore"] >= soglia * Decimal("0.9") else "ok"})

    operazioni = operazioni_per_strumento(con)
    attuali = {r["strumento_id"]: r for r in tutte(con, "SELECT * FROM prezzi_attuali")}
    manuali = {r["strumento_id"]: r for r in tutte(con, """
        SELECT p.* FROM prezzi_manuali p
        WHERE p.data = (SELECT MAX(data) FROM prezzi_manuali WHERE strumento_id = p.strumento_id)""")}
    europei = {r["strumento_id"]: r for r in tutte(con, "SELECT * FROM prezzi_europei")}
    cambi: dict[str, dict | None] = {}
    oggi_iso = ctx.oggi.isoformat()

    posizioni = []
    per_classe = {classe: ZERO for classe in CLASSI}
    costo_investimenti = ZERO           # solo delle posizioni con un prezzo, come `investimenti`
    realizzato = ZERO
    variazione_oggi = ZERO
    senza_prezzo: list[str] = []
    in_ritardo: list[str] = []

    for s in tutte(con, "SELECT * FROM strumenti ORDER BY nome COLLATE NOCASE"):
        ops = operazioni.get(s["id"], [])
        p = {
            "id": s["id"], "classe": s["classe"], "nome": s["nome"], "sigla": s["sigla"],
            "isin": s["isin"], "simbolo": s["simbolo"], "fonte": s["fonte"], "borsa": s["borsa"],
            "valuta": s["valuta"], "quotazione": s["quotazione"], "ruolo": s["ruolo"], "operazioni": len(ops),
            "ultimo_acquisto": max((o["data"] for o in ops if o["tipo"] == "acquisto"), default=None),
            "soglia_sotto": s["soglia_sotto"], "soglia_sopra": s["soglia_sopra"], "nota_soglia": s["nota_soglia"],
            "soglia_vista": s["soglia_vista"], "trailing_pct": s["trailing_pct"], "ter": s["ter"], "simbolo_eu": s["simbolo_eu"], "prezzo_europeo": None,
            "quantita": 0.0, "chiusa": True, "prezzo_medio": None, "costo_eur": 0.0,
            "prezzo": None, "stato": "non_disponibile", "motivo": None, "ora_quotazione": None,
            "ora_scaricamento": None, "data_manuale": None, "cambio": None, "cambio_stato": None,
            "cambio_fonte": None, "cambio_data": None, "valore_eur": None, "guadagno_eur": None,
            "guadagno_pct": None, "var_giorno_eur": None, "var_giorno_pct": None,
            "seduta_oggi": False, "realizzato_eur": 0.0,
        }
        if s["candidato"] and not ops:
            continue                    # vecchio titolo «da seguire» (funzione tolta): non è una posizione, resta solo nel database

        try:
            c = carico(s, ops, giorno=oggi_iso)
        except ErroreDati as e:
            p.update(chiusa=False, motivo=f"Operazioni incoerenti: {e}")
            senza_prezzo.append(s["nome"])
            posizioni.append(p)
            continue

        f = fattore(s)
        p["realizzato_eur"] = virgola(c.realizzato_eur)
        realizzato += c.realizzato_eur
        p["quantita"] = float(c.quantita)
        p["chiusa"] = c.quantita == 0
        if p["chiusa"]:
            posizioni.append(p)
            continue

        costo_eur = arrotonda(c.costo_eur)
        p["costo_eur"] = float(costo_eur)
        p["prezzo_medio"] = virgola(c.costo_val / (c.quantita * f), 6)

        info = prezzo_corrente(s, attuali.get(s["id"]), manuali.get(s["id"]), ctx)
        if s["valuta"] not in cambi:
            cambi[s["valuta"]] = cambio_corrente(con, s["valuta"], ctx)
        cambio = cambi[s["valuta"]]
        europeo = con_quotazione_europea(s, info, europei.get(s["id"]), cambio, ctx)
        if europeo:
            info = europeo
            p["prezzo_europeo"] = {"simbolo": europeo["europeo"]["simbolo"], "ora": europeo["europeo"]["ora"],
                                   "prezzo_eur": virgola(europeo["europeo"]["prezzo_eur"], 6)}
        p.update(stato=info["stato"], motivo=info["motivo"], ora_quotazione=info["ora_quotazione"],
                 ora_scaricamento=info["ora_scaricamento"], data_manuale=info["data_manuale"],
                 seduta_oggi=info["seduta_oggi"])
        if cambio:
            p.update(cambio=virgola(cambio["tasso"], 6), cambio_stato=cambio["stato"],
                     cambio_fonte=cambio["fonte"], cambio_data=cambio["data"])

        prezzo = info["prezzo"]
        if prezzo is None or cambio is None:
            if prezzo is not None:
                p.update(prezzo=virgola(prezzo, 8), stato="non_disponibile",
                         motivo=f"Cambio EUR/{s['valuta']} non disponibile")
            senza_prezzo.append(s["nome"])
            posizioni.append(p)
            continue

        tasso = cambio["tasso"]
        valore_eur = arrotonda(c.quantita * prezzo * f / tasso)
        guadagno = valore_eur - costo_eur
        p.update(prezzo=virgola(prezzo, 8), valore_eur=float(valore_eur), guadagno_eur=float(guadagno),
                 guadagno_pct=virgola(guadagno / costo_eur * 100) if costo_eur > 0 else None)

        # Variazione di oggi: solo mercato e cambio. Acquisti e vendite del giorno sono esclusi.
        prec = info["prec"]
        prezzo_ieri = prec if (info["seduta_oggi"] and prec) else prezzo
        valore_ieri = c.quantita_ieri * prezzo_ieri * f / cambio["prec"]
        var_oggi = arrotonda(c.quantita * prezzo * f / tasso - valore_ieri
                             - c.acquisti_oggi_eur + c.vendite_oggi_eur)
        variazione_oggi += var_oggi
        if prec and not info["seduta_oggi"]:
            # Il mercato oggi non ha ancora scambiato: si mostra la variazione dell'ultima
            # seduta (solo prezzo) e l'interfaccia ne indica la data.
            p["var_giorno_pct"] = virgola((prezzo - prec) / prec * 100)
            p["var_giorno_eur"] = virgola(c.quantita * (prezzo - prec) * f / tasso)
        elif info["seduta_oggi"] or var_oggi != 0:
            # Variazione di oggi in euro (prezzo e cambio), rispetto alla chiusura precedente
            # per ciò che si possedeva già e al prezzo d'acquisto per ciò che è stato comprato oggi.
            base_posizione = valore_eur - var_oggi
            p["var_giorno_eur"] = float(var_oggi)
            p["var_giorno_pct"] = virgola(var_oggi / base_posizione * 100) if base_posizione > 0 else None

        per_classe[s["classe"]] = per_classe.get(s["classe"], ZERO) + valore_eur
        costo_investimenti += costo_eur
        if info["stato"] == "ritardo" or cambio["stato"] == "ritardo":
            in_ritardo.append(s["nome"])
        posizioni.append(p)

    investimenti = sum(per_classe.values(), ZERO)
    guadagno_investimenti = investimenti - costo_investimenti
    totale = liquidita + investimenti
    base = totale - variazione_oggi
    ripartizione = [{"classe": "liquidita", "nome": "Liquidità", "valore": float(liquidita)}]
    ripartizione += [{"classe": k, "nome": v, "valore": float(per_classe.get(k, ZERO))}
                     for k, v in CLASSI.items()]
    positivo = sum((Decimal(str(r["valore"])) for r in ripartizione if r["valore"] > 0), ZERO)
    for r in ripartizione:
        r["quota"] = virgola(Decimal(str(r["valore"])) / positivo * 100, 1) if positivo > 0 and r["valore"] > 0 else 0.0

    return {
        "ora": iso(ctx.ora),
        "oggi": oggi_iso,
        "totale": float(totale),
        "liquidita": float(liquidita),
        "investimenti": float(investimenti),
        "costo_investimenti": float(costo_investimenti),
        "guadagno_investimenti": float(guadagno_investimenti),
        "guadagno_investimenti_pct": virgola(guadagno_investimenti / costo_investimenti * 100)
                                     if costo_investimenti > 0 else None,
        "realizzato_investimenti": virgola(realizzato),
        "variazione_oggi": float(variazione_oggi),
        "variazione_oggi_pct": virgola(variazione_oggi / base * 100) if base > 0 else None,
        "parziale": bool(senza_prezzo),
        "dati_vecchi": bool(in_ritardo),
        "senza_prezzo": senza_prezzo,
        "in_ritardo": in_ritardo,
        "ripartizione": ripartizione,
        "per_classe": {k: float(v) for k, v in per_classe.items()},
        "conti": conti,
        "posizioni": posizioni,
        "cambi": {
            valuta: {"tasso": virgola(c["tasso"], 6), "stato": c["stato"], "fonte": c["fonte"],
                     "ora": c["ora"], "data": c["data"]}
            for valuta, c in cambi.items() if c and valuta != "EUR"
        },
    }


def giorni_tra(inizio: date, fine: date):
    giorno = inizio
    while giorno <= fine:
        yield giorno
        giorno += timedelta(days=1)
