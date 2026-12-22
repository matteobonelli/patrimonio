"""API della contabilità per comparti e casse (versione 27): struttura, indicatori, movimenti, quotazioni,
qualità dei dati e ribilanciamento. Le rotte stanno sotto /api/v2/ così l'interfaccia nuova capisce se il
server è già aggiornato (GET /api/v2/versione)."""
from __future__ import annotations

import sqlite3
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Body, Request

from app.contabilita import andamento, categorie, chiusura, dichiarazione, fisco, indicatori, motore, obbligazioni, proiezione, quadratura, qualita, resoconto, resoconto_anno, ribilancia, rischio, struttura
from app.contabilita.classi import ASSET_CLASS, predefinita
from app.db import apri, tutte, una
from app.db.migrazioni import MIGRAZIONI
from app.portafoglio.calcoli import fattore
from app.sicurezza import copie
from app.util import D, ZERO, ErroreDati, adesso, data_da, dec, iso, oggi, testo_dec
from app.api.comuni import fatto, testo, trova

router = APIRouter()
NATURE = ("", "versamento", "prelievo", "dividendo", "cedola", "interessi", "commissione", "imposta", "rimborso")


def _vero(valore) -> bool:
    return str(valore).lower() not in ("0", "false", "no", "secco", "")


@router.get("/api/v2/versione")
async def versione():
    return {"versione_dati": len(MIGRAZIONI), "api": 2}


# ------------------------------------------------------------------ struttura

def _strumento_pubblico(s: dict, classi: dict[int, dict[str, float]]) -> dict:
    return {
        "id": s["id"], "nome": s["nome"], "isin": s["isin"], "ticker": s["sigla"], "simbolo": s["simbolo"],
        "classe": s["classe"], "valuta": s["valuta"], "borsa": s["borsa"], "fonte": s["fonte"],
        "quotazione": s["quotazione"], "moltiplicatore": s.get("moltiplicatore") or "", "fattore": float(fattore(s)),
        "lotto": s.get("lotto") or "", "cedola_pct": s.get("cedola_pct") or "", "scadenza": s.get("scadenza") or "",
        "frequenza": s.get("frequenza") or 0, "convenzione": s.get("convenzione") or "", "ruolo": s["ruolo"],
        "candidato": bool(s.get("candidato")),
        "classi": classi.get(s["id"]) or {predefinita(s): 100.0},
        "rateo_motivo": obbligazioni.motivo_non_determinabile(s) if s["classe"] == "obbligazione" else None,
    }


@router.get("/api/v2/struttura")
async def leggi_struttura():
    with apri() as con:
        archivio = motore.Archivio(con)
        saldi = archivio.saldi_al(archivio.oggi)
        tipi = struttura.tipo_cassa(con)
        classi: dict[int, dict[str, float]] = {}
        for r in tutte(con, "SELECT * FROM strumenti_classi"):
            classi.setdefault(r["strumento_id"], {})[r["classe"]] = float(D(r["pct"]))
        comparti = struttura.comparti(con)
        libro = archivio.libro()
        for c in comparti:
            c["posizioni"] = sum(1 for (sid, cid), pos in libro.items() if cid == c["id"] and pos.quantita > 0)
            c["operazioni"] = sum(1 for o in archivio.operazioni if o["comparto_id"] == c["id"])
        conti = [{"id": k["id"], "nome": k["nome"], "tipo": k["tipo"], "saldo": float(round(saldi.get(k["id"], ZERO), 2)),
                  "uso": tipi.get(k["id"], {}).get("tipo", "indipendente"), "comparti": tipi.get(k["id"], {}).get("comparti", [])}
                 for k in tutte(con, "SELECT * FROM conti ORDER BY nome")]
        return {
            "comparti": comparti, "casse": conti, "aggregazioni": struttura.aggregazioni(con),
            "perimetri": struttura.elenco_perimetri(con),
            "asset_class": [{"id": k, "nome": v} for k, v in ASSET_CLASS.items()],
            "strumenti": [_strumento_pubblico(s, classi) for s in tutte(con, "SELECT * FROM strumenti ORDER BY nome")],
            "convenzioni": list(obbligazioni.CONVENZIONI), "frequenze": list(obbligazioni.FREQUENZE),
            "periodi": [{"id": k, "nome": v} for k, v in indicatori.PERIODI.items()],
            "nature": [n for n in NATURE if n],
        }


def _casse_valide(con, ids) -> list[int]:
    risultato = []
    for k in ids or []:
        risultato.append(trova(con, "conti", int(k), "La cassa")["id"])
    return sorted(set(risultato))


def _salva_comparto(con, dati: dict, ident: int | None) -> int:
    nome = testo(dati, "nome", "Nome", obbligatorio=True, massimo=80)
    descrizione = testo(dati, "descrizione", "Descrizione", massimo=300)
    cassa = int(dati["cassa_id"]) if dati.get("cassa_id") not in (None, "") else None
    casse = _casse_valide(con, list(dati.get("casse") or []) + ([cassa] if cassa else []))
    if cassa:
        trova(con, "conti", cassa, "La cassa")
    doppio = una(con, "SELECT id FROM comparti WHERE nome = ? COLLATE NOCASE AND id <> ?", nome, ident or 0)
    if doppio:
        raise ErroreDati("Esiste già un comparto con questo nome")
    if ident:
        con.execute("UPDATE comparti SET nome = ?, descrizione = ?, cassa_id = ? WHERE id = ?", (nome, descrizione, cassa, ident))
    else:
        ident = con.execute("INSERT INTO comparti (nome, descrizione, cassa_id, creato_il) VALUES (?, ?, ?, ?)",
                            (nome, descrizione, cassa, iso(adesso()))).lastrowid
    con.execute("DELETE FROM comparti_casse WHERE comparto_id = ?", (ident,))
    for k in casse:
        con.execute("INSERT INTO comparti_casse (comparto_id, conto_id) VALUES (?, ?)", (ident, k))
    return ident


@router.post("/api/v2/comparti")
async def crea_comparto(request: Request, dati: dict = Body(...)):
    with apri() as con:
        ident = _salva_comparto(con, dati, None)
    return await fatto(request, id=ident)


@router.put("/api/v2/comparti/{comparto_id}")
async def modifica_comparto(comparto_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        trova(con, "comparti", comparto_id, "Il comparto")
        _salva_comparto(con, dati, comparto_id)
    return await fatto(request)


@router.delete("/api/v2/comparti/{comparto_id}")
async def elimina_comparto(comparto_id: int, request: Request):
    with apri() as con:
        trova(con, "comparti", comparto_id, "Il comparto")
        n = con.execute("SELECT COUNT(*) FROM operazioni WHERE comparto_id = ? OR comparto_dest_id = ?",
                        (comparto_id, comparto_id)).fetchone()[0]
        if n:
            raise ErroreDati(f"Il comparto ha {n} operazion{'e' if n == 1 else 'i'}: spostale in un altro comparto prima di eliminarlo")
        con.execute("DELETE FROM perdite_di_partenza WHERE comparto_id = ?", (comparto_id,))
        con.execute("DELETE FROM comparti WHERE id = ?", (comparto_id,))
    return await fatto(request)


def _salva_aggregazione(con, dati: dict, ident: int | None) -> int:
    nome = testo(dati, "nome", "Nome", obbligatorio=True, massimo=80)
    riserva = dec(dati.get("riserva_pct"), "Riserva di liquidità", obbligatorio=False, non_negativo=True)
    riserva = Decimal(1) if riserva is None else riserva
    if riserva > 100:
        raise ErroreDati("Riserva di liquidità: non può superare il 100%")
    comparti = sorted({trova(con, "comparti", int(c), "Il comparto")["id"] for c in dati.get("comparti") or []})
    casse = _casse_valide(con, dati.get("casse"))
    if not comparti and not casse:
        raise ErroreDati("Scegli almeno un comparto o una cassa")
    if una(con, "SELECT id FROM aggregazioni WHERE nome = ? COLLATE NOCASE AND id <> ?", nome, ident or 0):
        raise ErroreDati("Esiste già un'aggregazione con questo nome")
    if ident:
        con.execute("UPDATE aggregazioni SET nome = ?, riserva_pct = ? WHERE id = ?", (nome, testo_dec(riserva), ident))
    else:
        ident = con.execute("INSERT INTO aggregazioni (nome, riserva_pct, creato_il) VALUES (?, ?, ?)",
                            (nome, testo_dec(riserva), iso(adesso()))).lastrowid
    con.execute("DELETE FROM aggregazioni_membri WHERE aggregazione_id = ?", (ident,))
    for c in comparti:
        con.execute("INSERT INTO aggregazioni_membri (aggregazione_id, comparto_id) VALUES (?, ?)", (ident, c))
    for k in casse:
        con.execute("INSERT INTO aggregazioni_membri (aggregazione_id, conto_id) VALUES (?, ?)", (ident, k))
    return ident


@router.post("/api/v2/aggregazioni")
async def crea_aggregazione(request: Request, dati: dict = Body(...)):
    with apri() as con:
        ident = _salva_aggregazione(con, dati, None)
    return await fatto(request, id=ident)


@router.put("/api/v2/aggregazioni/{aggregazione_id}")
async def modifica_aggregazione(aggregazione_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        trova(con, "aggregazioni", aggregazione_id, "L'aggregazione")
        _salva_aggregazione(con, dati, aggregazione_id)
    return await fatto(request)


@router.delete("/api/v2/aggregazioni/{aggregazione_id}")
async def elimina_aggregazione(aggregazione_id: int, request: Request):
    with apri() as con:
        trova(con, "aggregazioni", aggregazione_id, "L'aggregazione")
        con.execute("DELETE FROM aggregazioni WHERE id = ?", (aggregazione_id,))
        con.execute("DELETE FROM obiettivi_strumenti WHERE aggregazione_id = ?", (aggregazione_id,))
        con.execute("DELETE FROM fasce_classi WHERE aggregazione_id = ?", (aggregazione_id,))
        con.execute("DELETE FROM riserve_fisse WHERE aggregazione_id = ?", (aggregazione_id,))
        con.execute("DELETE FROM pac_mensili WHERE aggregazione_id = ?", (aggregazione_id,))
    return await fatto(request)


@router.put("/api/v2/strumenti/{strumento_id}")
async def modifica_anagrafica(strumento_id: int, request: Request, dati: dict = Body(...)):
    """Parametri nuovi di uno strumento: composizione per asset class, moltiplicatore, lotto, dati obbligazionari."""
    with apri() as con:
        trova(con, "strumenti", strumento_id, "Lo strumento")
        campi = {}
        if "classi" in dati:
            classi = {}
            for classe, pct in (dati.get("classi") or {}).items():
                if classe not in ASSET_CLASS:
                    raise ErroreDati(f"Asset class sconosciuta: {classe}")
                valore = dec(pct, f"Quota {ASSET_CLASS[classe]}", obbligatorio=False, non_negativo=True) or ZERO
                if valore > 0:
                    classi[classe] = valore
            if abs(sum(classi.values(), ZERO) - 100) > Decimal("0.01"):
                raise ErroreDati("Le quote delle asset class devono sommare 100%")
            con.execute("DELETE FROM strumenti_classi WHERE strumento_id = ?", (strumento_id,))
            for classe, valore in classi.items():
                con.execute("INSERT INTO strumenti_classi (strumento_id, classe, pct) VALUES (?, ?, ?)",
                            (strumento_id, classe, testo_dec(valore)))
        for campo, etichetta in (("moltiplicatore", "Moltiplicatore"), ("lotto", "Lotto minimo"), ("cedola_pct", "Cedola annua")):
            if campo in dati:
                n = dec(dati.get(campo), etichetta, obbligatorio=False, non_negativo=True)
                campi[campo] = testo_dec(n) if n is not None and n > 0 else ""
        if "scadenza" in dati:
            campi["scadenza"] = data_da(dati["scadenza"], "Scadenza", futuro=True).isoformat() if dati.get("scadenza") else ""
        if "frequenza" in dati:
            f = int(dati.get("frequenza") or 0)
            if f and f not in obbligazioni.FREQUENZE:
                raise ErroreDati("Cedole all'anno: 1, 2, 4 o 12")
            campi["frequenza"] = f
        if "convenzione" in dati:
            c = str(dati.get("convenzione") or "")
            if c and c not in obbligazioni.CONVENZIONI:
                raise ErroreDati("Convenzione dei giorni non valida")
            campi["convenzione"] = c
        for campo, etichetta, massimo in (("isin", "ISIN", 12), ("sigla", "Ticker", 20), ("borsa", "Mercato", 60), ("nome", "Nome", 120)):
            if campo in dati:
                valore = testo(dati, campo, etichetta, obbligatorio=campo == "nome", massimo=massimo)
                campi[campo] = valore.upper() if campo in ("isin", "sigla") else valore
        if campi:
            con.execute(f"UPDATE strumenti SET {', '.join(c + ' = ?' for c in campi)} WHERE id = ?", (*campi.values(), strumento_id))
    return await fatto(request)


@router.get("/api/v2/rateo")
async def calcola_rateo(strumento_id: int, data: str, quantita: str):
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "Lo strumento")
    motivo = obbligazioni.motivo_non_determinabile(s)
    if motivo:
        return {"rateo": None, "motivo": motivo}
    r = obbligazioni.rateo(s, dec(quantita, "Quantità", positivo=True), data_da(data, "Data"), fattore(s))
    return {"rateo": float(round(r, 2)) if r is not None else None, "motivo": "" if r is not None else "periodo cedolare non regolare"}


# ------------------------------------------------------------------ indicatori e grafici

@router.get("/api/v2/indicatori")
async def leggi_indicatori(perimetro: str = "tutto", periodo: str = "inizio", dal: str | None = None, al: str | None = None,
                           telquel: str = "1"):
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        archivio = motore.Archivio(con)
        risultato = indicatori.calcola(archivio, p, periodo, dal, al, telquel=_vero(telquel))
        saldi = archivio.saldi_al(archivio.oggi)
        risultato["casse"] = [{"id": k, "nome": archivio.conti[k]["nome"], "saldo": float(round(saldi.get(k, ZERO), 2))}
                              for k in sorted(p.casse) if k in archivio.conti]
        return risultato


@router.get("/api/v2/andamento-strumenti")
async def leggi_andamento_strumenti(telquel: str = "1"):
    """Strumenti in portafoglio oggi (con l'andamento) e quelli venduti del tutto, su tutto il patrimonio."""
    with apri() as con:
        return andamento.per_strumento(motore.Archivio(con), telquel=_vero(telquel))


@router.get("/api/v2/serie")
async def leggi_serie(perimetro: str = "tutto", periodo: str = "inizio", dal: str | None = None, al: str | None = None,
                      telquel: str = "1"):
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        return indicatori.serie_grafici(motore.Archivio(con), p, periodo, dal, al, telquel=_vero(telquel))


@router.get("/api/v2/rischio")
async def leggi_rischio(perimetro: str = "tutto", periodo: str = "inizio", dal: str | None = None, al: str | None = None,
                        telquel: str = "1"):
    """Volatilità, calo massimo e confronto della parte investita con gli obiettivi del perimetro (o di «Tutto»)."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        obiettivi = ribilancia.leggi_obiettivi(con, p.aggregazione_id) or ribilancia.leggi_obiettivi(con, 0)
        return rischio.calcola(motore.Archivio(con), p, obiettivi, periodo, dal, al, telquel=_vero(telquel))


@router.get("/api/v2/resoconto")
async def leggi_resoconto(perimetro: str = "tutto", mese: str | None = None):
    """Resoconto di un mese (anno-mese, predefinito l'ultimo chiuso): variazione del patrimonio, rendimento,
    operazioni, conti, interessi, strumenti migliori e peggiori, fasce a fine mese e cosa resta da fare."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        return resoconto.calcola(con, motore.Archivio(con), p, mese)


@router.get("/api/v2/resoconto-anno")
async def leggi_resoconto_anno(perimetro: str = "tutto", anno: str | None = None):
    """Resoconto di un anno (predefinito quello in corso): variazione del patrimonio e rendimento, una riga per mese,
    spese per categoria, redditi e costi, strumenti migliori e peggiori, fasce a fine anno."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        return resoconto_anno.calcola(con, motore.Archivio(con), p, anno)


@router.post("/api/v2/autonomia/obiettivo")
async def salva_obiettivo_autonomia(dati: dict = Body(...)):
    """Obiettivo del fondo di emergenza in mesi di spese (vuoto o 0 lo toglie)."""
    with apri() as con:
        mesi = resoconto.salva_obiettivo(con, dati.get("mesi"))
        return {"mesi": float(mesi) if mesi is not None else None}


@router.get("/api/v2/proiezione")
async def leggi_proiezione(perimetro: str = "tutto", versamento: str | None = None, obiettivo: str | None = None):
    """Proiezione a 30 anni in tre scenari; il versamento predefinito è il PAC salvato del perimetro."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        return proiezione.per_perimetro(motore.Archivio(con), p, proiezione.leggi_impostazioni(con), _pac(con, p),
                                        versamento, obiettivo)


@router.post("/api/v2/proiezione/impostazioni")
async def salva_proiezione(dati: dict = Body(...)):
    """Salva i tassi dei tre scenari e l'inflazione (chiavi di `proiezione.IMPOSTAZIONI`)."""
    with apri() as con:
        proiezione.salva_impostazioni(con, dati)
        return {k: float(v) for k, v in proiezione.leggi_impostazioni(con).items()}


@router.get("/api/v2/chiusura")
async def leggi_chiusura():
    """Chiusura del mese chiuso: lista di controllo (estratti, controllo col broker, resoconto, fasce, TER, copia esterna)."""
    with apri() as con:
        return chiusura.calcola(con, motore.Archivio(con), copie.stato_esterna(con))


@router.post("/api/v2/chiusura/segna")
async def segna_chiusura(dati: dict = Body(...)):
    """Segna a mano una voce ({voce, fatto}: fatto falso la toglie) e restituisce la lista aggiornata."""
    with apri() as con:
        a = motore.Archivio(con)
        chiusura.segna(con, a, dati.get("voce"), dati.get("fatto", True) is not False)
        return chiusura.calcola(con, a, copie.stato_esterna(con))


@router.get("/api/v2/dichiarazione")
async def leggi_dichiarazione():
    """Promemoria per la dichiarazione dei redditi dell'anno chiuso: tre voci da segnare a mano."""
    with apri() as con:
        return dichiarazione.calcola(con, oggi())


@router.post("/api/v2/dichiarazione/segna")
async def segna_dichiarazione(dati: dict = Body(...)):
    """Segna a mano una voce ({voce, fatto}: fatto falso la toglie) e restituisce la lista aggiornata."""
    with apri() as con:
        g = oggi()
        dichiarazione.segna(con, g, dati.get("voce"), dati.get("fatto", True) is not False)
        return dichiarazione.calcola(con, g)


@router.get("/api/v2/quadratura")
async def leggi_quadratura():
    """Quantità di ogni strumento posseduto e saldo di ogni conto secondo l'app, con l'ultimo controllo col broker."""
    with apri() as con:
        return quadratura.stato(con, motore.Archivio(con))


@router.post("/api/v2/quadratura")
async def fai_quadratura(dati: dict = Body(...)):
    """Confronta quantità e saldi letti dall'utente nel broker o nella banca ({strumenti: {id: q}, conti: {id: €}})."""
    with apri() as con:
        return quadratura.confronta(con, motore.Archivio(con), dati)


@router.get("/api/v2/fisco")
async def leggi_fisco(perimetro: str = "tutto"):
    """Plusvalenze e minusvalenze per anno e per comparto, zainetto e bollo stimato (stima di controllo)."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        return fisco.riepilogo(con, motore.Archivio(con), p)


@router.post("/api/v2/fisco/perdite")
async def aggiungi_perdita(request: Request, dati: dict = Body(...)):
    """Perdita di partenza dello zainetto (nata prima dei dati dell'app), per comparto."""
    with apri() as con:
        try:
            comparto_id = int(dati.get("comparto_id"))
        except (TypeError, ValueError):
            raise ErroreDati("Comparto: valore mancante")
        trova(con, "comparti", comparto_id, "Il comparto")
        try:
            anno = int(str(dati.get("anno") or "").strip())
        except ValueError:
            raise ErroreDati("Anno: scrivi l'anno in cui è nata la perdita, per esempio 2024")
        if not 2000 <= anno <= oggi().year:
            raise ErroreDati(f"Anno: deve essere tra il 2000 e il {oggi().year}")
        gruppo = dati.get("gruppo") or "diversi"
        if gruppo not in ("diversi", "cripto"):
            raise ErroreDati("Tipo: scegli titoli ed ETF oppure cripto")
        importo = dec(dati.get("importo"), "Importo", positivo=True)
        ident = con.execute("""INSERT INTO perdite_di_partenza (comparto_id, anno, gruppo, importo, nota, creato_il)
                               VALUES (?, ?, ?, ?, ?, ?)""",
                            (comparto_id, anno, gruppo, testo_dec(importo), testo(dati, "nota", "Nota"), iso(adesso()))).lastrowid
    return await fatto(request, id=ident)


@router.delete("/api/v2/fisco/perdite/{perdita_id}")
async def elimina_perdita(perdita_id: int, request: Request):
    with apri() as con:
        trova(con, "perdite_di_partenza", perdita_id, "La perdita")
        con.execute("DELETE FROM perdite_di_partenza WHERE id = ?", (perdita_id,))
    return await fatto(request)


# ------------------------------------------------------------------ movimenti (registro unico)

@router.get("/api/v2/movimenti")
async def registro(perimetro: str = "tutto"):
    """Operazioni, movimenti di cassa e dividendi del perimetro, dal più recente."""
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        a = motore.Archivio(con)
        righe = []
        for o in a.operazioni:
            if o["comparto_id"] not in p.comparti and (o.get("comparto_dest_id") or 0) not in p.comparti:
                continue
            s = a.strumenti[o["strumento_id"]]
            parti = a.parti_eur(o)
            totale = a.totale_eur(o) if o["tipo"] != "trasferimento" else ZERO
            righe.append({
                "chiave": f"o{o['id']}", "id": o["id"], "genere": "operazione", "data": o["data"], "tipo": o["tipo"],
                "strumento_id": s["id"], "strumento": s["nome"], "isin": s["isin"], "quantita": float(D(o["quantita"])),
                "prezzo": float(D(o["prezzo"])), "valuta": o["valuta"], "cambio": float(D(o["cambio"] or "1")),
                "controvalore": float(round(parti["controvalore"], 2)), "rateo": float(round(parti["rateo"], 2)),
                "commissioni": float(round(parti["commissioni"], 2)), "imposte": float(round(parti["imposte"], 2)),
                "importo": float(round(-totale if o["tipo"] == "acquisto" else totale, 2)),
                "comparto_id": o["comparto_id"], "comparto": a.comparti.get(o["comparto_id"], {}).get("nome", ""),
                "comparto_dest": a.comparti.get(o.get("comparto_dest_id"), {}).get("nome", "") if o.get("comparto_dest_id") else "",
                "comparto_dest_id": o.get("comparto_dest_id"),
                "regolato": o["id"] in a.con_regolamento, "riferimento": o["riferimento"],
            })
        for m in a.movimenti:
            if m["operazione_id"]:
                continue                       # il regolamento è già nella riga dell'operazione
            comparto = m.get("comparto_id")
            if m["conto_id"] not in p.casse and (not comparto or comparto not in p.comparti):
                continue
            righe.append({
                "chiave": f"m{m['id']}", "id": m["id"], "genere": "cassa", "data": m["data"], "tipo": m["tipo"],
                "natura": a.natura(m), "natura_salvata": m.get("natura") or "", "descrizione": m["descrizione"],
                "categoria": m["categoria"], "importo": m["importo_cent"] / 100, "conto_id": m["conto_id"],
                "cassa": a.conti.get(m["conto_id"], {}).get("nome", ""), "comparto_id": comparto,
                "comparto": a.comparti.get(comparto, {}).get("nome", "") if comparto else "",
                "flusso": float(a.flusso_movimento(m, p)),
            })
        for d in a.dividendi:
            if d["in_cassa"] or d["comparto_id"] not in p.comparti:
                continue
            righe.append({"chiave": f"d{d['id']}", "id": d["id"], "genere": "dividendo", "data": d["data"], "tipo": "dividendo",
                          "strumento": a.strumenti[d["strumento_id"]]["nome"], "importo": d["importo_cent"] / 100,
                          "comparto": a.comparti.get(d["comparto_id"], {}).get("nome", ""), "descrizione": d["nota"]})
        righe.sort(key=lambda r: (r["data"], r["chiave"]), reverse=True)
        return {"righe": righe, "perimetro": p.nome}


@router.put("/api/v2/movimenti/{movimento_id}/natura")
async def classifica_movimento(movimento_id: int, request: Request, dati: dict = Body(...)):
    """Che cosa è un movimento di cassa (versamento, imposta, cedola...) e a quale comparto va attribuito."""
    natura = str(dati.get("natura") or "")
    if natura not in NATURE:
        raise ErroreDati("Natura del movimento non valida")
    with apri() as con:
        m = trova(con, "movimenti", movimento_id, "Il movimento")
        if m["operazione_id"]:
            raise ErroreDati("Il regolamento di un'operazione si modifica dall'operazione")
        comparto = int(dati["comparto_id"]) if dati.get("comparto_id") not in (None, "") else None
        if comparto:
            trova(con, "comparti", comparto, "Il comparto")
        con.execute("UPDATE movimenti SET natura = ?, comparto_id = ? WHERE id = ?", (natura, comparto, movimento_id))
    return await fatto(request)


@router.put("/api/v2/movimenti/{movimento_id}/categoria")
async def categoria_movimento(movimento_id: int, request: Request, dati: dict = Body(...)):
    """La categoria di un'entrata o un'uscita (vuota = nessuna). Scritta a mano, le regole non la cambiano più."""
    categoria = testo(dati, "categoria", "Categoria", massimo=categorie.LUNGHEZZA)
    with apri() as con:
        m = trova(con, "movimenti", movimento_id, "Il movimento")
        if categoria and not categorie.libero(m["tipo"], m["natura"], m["operazione_id"], m["gruppo"]):
            raise ErroreDati("Solo le entrate e le uscite libere hanno una categoria (non trasferimenti, acquisti, "
                             "rettifiche, interessi o imposte)")
        con.execute("UPDATE movimenti SET categoria = ? WHERE id = ?", (categoria, movimento_id))
    return await fatto(request)


@router.get("/api/v2/categorie")
async def regole_categorie():
    """Regole delle categorie, categorie già usate o suggerite e i movimenti a cui le regole darebbero una categoria."""
    with apri() as con:
        regole = categorie.leggi_regole(con)
        return {"regole": regole, "categorie": categorie.categorie_usate(con),
                "da_applicare": categorie.da_applicare(con, regole), "suggerimenti": categorie.suggerimenti(con, regole)}


@router.put("/api/v2/categorie/regole")
async def salva_regole_categorie(request: Request, dati: dict = Body(...)):
    with apri() as con:
        regole = categorie.salva_regole(con, dati.get("regole"))
        quanti = len(categorie.da_applicare(con, regole))
    return await fatto(request, regole=regole, da_applicare=quanti)


@router.post("/api/v2/categorie/applica")
async def applica_regole_categorie(request: Request):
    """Dà la categoria delle regole ai movimenti già salvati che non ne hanno (quelle scritte a mano restano)."""
    with apri() as con:
        cambiati = categorie.applica(con)
    return await fatto(request, cambiati=cambiati)


# ------------------------------------------------------------------ quotazioni

@router.get("/api/v2/quotazioni")
async def quotazioni():
    with apri() as con:
        a = motore.Archivio(con)
        libro = a.libro()
        detenuti = {sid for (sid, cid), pos in libro.items() if pos.quantita > 0}
        righe = []
        for sid, s in sorted(a.strumenti.items(), key=lambda x: x[1]["nome"].lower()):
            prezzo, stato, fonte = a.prezzo(sid, a.oggi)
            chiusura, stato_c, fonte_c = a.prezzo(sid, a.oggi, ultime_chiusure=True)
            serie = a.chiusure.get(sid)
            manuali = a.manuali.get(sid)
            attuale = a.attuali.get(sid) or {}
            primo = min((p.primo_acquisto for (x, c), p in libro.items() if x == sid and p.primo_acquisto), default=None)
            righe.append({
                "strumento_id": sid, "nome": s["nome"], "isin": s["isin"], "ticker": s["sigla"] or s["simbolo"],
                "fonte_configurata": s["fonte"], "valuta": s["valuta"], "detenuto": sid in detenuti,
                "prezzo": float(prezzo) if prezzo is not None else None, "stato": stato, "provenienza": fonte,
                "ora_quotazione": attuale.get("ora_quotazione"), "errore": attuale.get("errore"),
                "ultima_chiusura": float(chiusura) if chiusura is not None else None, "provenienza_chiusura": fonte_c,
                "chiusure": len(serie.date) if serie else 0, "prima_chiusura": serie.date[0] if serie and serie.date else None,
                "ultima_data_chiusura": serie.date[-1] if serie and serie.date else None,
                "prezzi_manuali": len(manuali.date) if manuali else 0,
                "primo_possesso": primo,
                "copertura": (None if not primo else
                              "completa" if serie and serie.date and serie.date[0] <= primo else
                              "manuale" if s["fonte"] == "manuale" else "parziale"),
            })
        return {"righe": righe}


# ------------------------------------------------------------------ qualità dei dati

@router.get("/api/v2/qualita")
async def leggi_qualita(request: Request):
    m = getattr(request.app.state, "mercato", None)
    stato = {"avvisi": m.avvisi()} if m else None
    with apri() as con:
        return qualita.elenco(con, motore.Archivio(con), stato)


@router.put("/api/v2/qualita/{chiave}")
async def stato_segnalazione(chiave: str, request: Request, dati: dict = Body(...)):
    with apri() as con:
        qualita.imposta_stato(con, chiave, str(dati.get("stato") or ""), str(dati.get("nota") or ""))
    return await fatto(request)


# ------------------------------------------------------------------ ribilanciamento

def _fasce_dal_corpo(dati) -> dict:
    """Fasce scritte dall'utente ({classe: {limite: testo}}) in numeri; vuoto = limite non indicato."""
    fasce = {}
    for classe, limiti in (dati or {}).items():
        nome = ASSET_CLASS.get(str(classe), str(classe))
        limiti = limiti if isinstance(limiti, dict) else {}
        fasce[str(classe)] = {k: dec(limiti.get(k), f"Fasce di {nome}", obbligatorio=False, non_negativo=True)
                              for k in ribilancia.LIMITI_FASCIA}
    return fasce


@router.get("/api/v2/obiettivi")
async def leggi_obiettivi(perimetro: str = "tutto"):
    with apri() as con:
        p = struttura.perimetro(con, perimetro)
        ob = ribilancia.leggi_obiettivi(con, p.aggregazione_id)
        fasce = ribilancia.leggi_fasce(con, p.aggregazione_id)
        return {"perimetro": p.nome, "chiave": p.chiave, "riserva_pct": float(D(p.riserva_pct)),
                "riserva_fissa": float(D(p.riserva_fissa)), "pac_mensile": float(_pac(con, p)),
                **_quota_pubblica(con, p),
                "obiettivi": {str(k): float(v) for k, v in ob.items()},
                "fasce": {c: {k: (None if v is None else float(v)) for k, v in limiti.items()} for c, limiti in fasce.items()}}


@router.put("/api/v2/obiettivi")
async def salva_obiettivi(request: Request, dati: dict = Body(...)):
    with apri() as con:
        p = struttura.perimetro(con, dati.get("perimetro"))
        obiettivi = {}
        for sid, pct in (dati.get("obiettivi") or {}).items():
            trova(con, "strumenti", int(sid), "Lo strumento")
            valore = dec(pct, "Obiettivo", obbligatorio=False, non_negativo=True) or ZERO
            if valore > 0:
                obiettivi[int(sid)] = valore
        ribilancia.salva_obiettivi(con, p.aggregazione_id, obiettivi)
        if "fasce" in dati:                       # assente = fasce invariate (interfaccia vecchia)
            ribilancia.salva_fasce(con, p.aggregazione_id, _fasce_dal_corpo(dati.get("fasce")))
        if "riserva_pct" in dati:
            riserva = dec(dati.get("riserva_pct"), "Riserva di liquidità", non_negativo=True)
            if riserva > 100:
                raise ErroreDati("Riserva di liquidità: non può superare il 100%")
            if p.chiave == struttura.TUTTO:
                con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES ('riserva_pct_tutto', ?)
                               ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (testo_dec(riserva),))
            elif p.chiave.startswith("a"):
                con.execute("UPDATE aggregazioni SET riserva_pct = ? WHERE id = ?", (testo_dec(riserva), p.aggregazione_id))
        if "riserva_fissa" in dati:               # assente = invariata (interfaccia vecchia)
            fissa = dec(dati.get("riserva_fissa"), "Riserva fissa", obbligatorio=False, non_negativo=True) or ZERO
            if fissa > 0:
                con.execute("""INSERT INTO riserve_fisse (aggregazione_id, importo) VALUES (?, ?)
                               ON CONFLICT(aggregazione_id) DO UPDATE SET importo = excluded.importo""",
                            (p.aggregazione_id, testo_dec(fissa)))
            else:
                con.execute("DELETE FROM riserve_fisse WHERE aggregazione_id = ?", (p.aggregazione_id,))
        if "pac_mensile" in dati:                 # assente = invariato (interfaccia vecchia)
            pac = dec(dati.get("pac_mensile"), "PAC mensile", obbligatorio=False, non_negativo=True) or ZERO
            if pac > 0:
                con.execute("""INSERT INTO pac_mensili (aggregazione_id, importo) VALUES (?, ?)
                               ON CONFLICT(aggregazione_id) DO UPDATE SET importo = excluded.importo""",
                            (p.aggregazione_id, testo_dec(pac)))
            else:
                con.execute("DELETE FROM pac_mensili WHERE aggregazione_id = ?", (p.aggregazione_id,))
        if "pac_quota_minima_pct" in dati:        # assente = invariata (interfaccia vecchia)
            quota = dec(dati.get("pac_quota_minima_pct"), "Quota minima del PAC", obbligatorio=False,
                        non_negativo=True) or ZERO
            if quota > 100:
                raise ErroreDati("Quota minima del PAC: non può superare il 100%")
            sid = None
            if quota > 0:
                try:
                    sid = int(dati.get("pac_quota_minima_strumento_id") or 0)
                except (TypeError, ValueError):
                    sid = 0
                if not sid:
                    raise ErroreDati("Quota minima del PAC: scegli lo strumento")
                trova(con, "strumenti", sid, "Lo strumento")
            con.execute("UPDATE pac_mensili SET quota_minima_pct = ?, quota_minima_strumento_id = ? WHERE aggregazione_id = ?",
                        (testo_dec(quota) if quota > 0 else None, sid, p.aggregazione_id))
    return await fatto(request)


def _pac(con: sqlite3.Connection, p: struttura.Perimetro) -> Decimal:
    """PAC mensile salvato per il perimetro (0 = non indicato)."""
    r = una(con, "SELECT importo FROM pac_mensili WHERE aggregazione_id = ?", p.aggregazione_id)
    return D(r["importo"]) if r else ZERO


def _quota(con: sqlite3.Connection, p: struttura.Perimetro) -> tuple[Decimal, int | None]:
    """Quota minima del PAC salvata per il perimetro: (percentuale, strumento); (0, None) se non c'è."""
    r = una(con, "SELECT quota_minima_pct, quota_minima_strumento_id FROM pac_mensili WHERE aggregazione_id = ?",
            p.aggregazione_id)
    if not r or not r["quota_minima_pct"] or not r["quota_minima_strumento_id"]:
        return ZERO, None
    return D(r["quota_minima_pct"]), int(r["quota_minima_strumento_id"])


def _quota_pubblica(con: sqlite3.Connection, p: struttura.Perimetro) -> dict:
    pct, sid = _quota(con, p)
    return {"pac_quota_minima_pct": float(pct), "pac_quota_minima_strumento_id": sid}


def _minimi(con: sqlite3.Connection, p: struttura.Perimetro, pac: Decimal) -> dict[int, Decimal]:
    """Euro della quota minima da comprare per primi con il PAC ({} se non c'è quota minima)."""
    pct, sid = _quota(con, p)
    return {sid: pac * pct / 100} if sid and pct > 0 and pac > 0 else {}


@router.post("/api/v2/ribilanciamento")
async def simula_ribilanciamento(dati: dict = Body(...)):
    with apri() as con:
        p = struttura.perimetro(con, dati.get("perimetro"))
        obiettivi = ribilancia.leggi_obiettivi(con, p.aggregazione_id)
        if dati.get("obiettivi"):                 # prova con obiettivi non ancora salvati
            obiettivi = {int(k): D(v) for k, v in dati["obiettivi"].items() if D(v or "0") > 0}
        riserva = dec(dati.get("riserva_pct"), "Riserva", obbligatorio=False, non_negativo=True)
        nuovi = dec(dati.get("nuovi_fondi"), "Nuovi fondi", obbligatorio=False, non_negativo=True) or ZERO
        fissa = dec(dati.get("riserva_fissa"), "Riserva fissa", obbligatorio=False, non_negativo=True)
        movimento = dec(dati.get("movimento_azioni"), "Movimento dell'azionario", obbligatorio=False) or ZERO
        fasce = ribilancia.leggi_fasce(con, p.aggregazione_id)
        if "fasce" in dati:                      # prova con fasce non ancora salvate
            fasce = _fasce_dal_corpo(dati["fasce"])
            ribilancia.controlla_fasce(fasce)
        solo_nuovi = bool(dati.get("solo_nuovi_fondi"))
        pac = None
        minimi: dict[int, Decimal] = {}
        if dati.get("usa_pac"):                   # «PAC di questo mese»: si spende solo il PAC salvato
            pac = _pac(con, p)
            nuovi, solo_nuovi = pac, True
            minimi = _minimi(con, p, pac)         # con la quota minima comprata per prima
        risultato = ribilancia.simula(motore.Archivio(con), p, obiettivi, str(dati.get("modalita") or "nuovi_fondi"), nuovi,
                                      riserva, fasce, fissa, movimento, solo_nuovi_fondi=solo_nuovi, minimi=minimi)
        if pac is not None:
            risultato["pac_mensile"] = float(pac)
            if minimi and risultato.get("stato") == "ok":
                (sid, importo), = minimi.items()
                pct, _ = _quota(con, p)
                nome = next((r["nome"] for r in risultato["righe"] if r["strumento_id"] == sid), "")
                risultato["quota_minima"] = {"strumento_id": sid, "nome": nome, "pct": float(pct),
                                             "importo": float(round(importo, 2))}
        # mesi di PAC indirizzato per tornare in verde: con il PAC del mese o con lo scenario sull'azionario
        if risultato.get("stato") == "ok" and (pac is not None or movimento) and ribilancia.fuori_verde(risultato):
            pac_salvato = pac if pac is not None else _pac(con, p)
            risultato["rientro"] = ribilancia.mesi_rientro(motore.Archivio(con), p, obiettivi, pac_salvato, fasce, movimento,
                                                           minimi=_minimi(con, p, pac_salvato))
        return risultato


@router.post("/api/v2/ribilanciamento/rate")
async def confronta_rate(dati: dict = Body(...)):
    """Tutto subito o in N mesi: come cambiano pesi e ordini investendo un importo extra in una volta o a rate."""
    with apri() as con:
        p = struttura.perimetro(con, dati.get("perimetro"))
        obiettivi = ribilancia.leggi_obiettivi(con, p.aggregazione_id)
        if dati.get("obiettivi"):
            obiettivi = {int(k): D(v) for k, v in dati["obiettivi"].items() if D(v or "0") > 0}
        extra = dec(dati.get("extra"), "Importo extra", non_negativo=True)
        pac = dec(dati.get("pac"), "PAC mensile", obbligatorio=False, non_negativo=True) or ZERO
        movimento = dec(dati.get("movimento_azioni"), "Movimento dell'azionario", obbligatorio=False) or ZERO
        try:
            mesi = int(dati.get("mesi") or 6)
        except (TypeError, ValueError):
            raise ErroreDati("I mesi devono essere un numero intero")
        fasce = ribilancia.leggi_fasce(con, p.aggregazione_id)
        if "fasce" in dati:
            fasce = _fasce_dal_corpo(dati["fasce"])
            ribilancia.controlla_fasce(fasce)
        return ribilancia.confronta_rate(motore.Archivio(con), p, obiettivi, extra, pac, mesi, fasce, movimento)
