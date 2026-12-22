"""Esportazione e importazione CSV: punto e virgola come separatore, virgola decimale."""
from __future__ import annotations

import csv
import io
import sqlite3
from datetime import date

from app.contabilita import struttura
from app.portafoglio import calcoli
from app.portafoglio.calcoli import CLASSI, FONTI, TIPI_CONTO, VALUTE
from app.db import tutte, una
from app.portafoglio.regole import RUOLI
from app.util import (D, UNO, ErroreDati, adesso, da_cent, data_da, data_it, dec, dec_csv, in_cent,
                   iso, testo_dec)

# trasferimento e investimento si esportano e si reimportano con il loro importo (segno compreso),
# ma senza il legame con l'altro lato o con l'operazione: il file CSV non lo può descrivere.
TIPI_MOVIMENTO = ("entrata", "uscita", "rettifica", "saldo_iniziale", "trasferimento", "investimento")
NATURE_MOVIMENTO = ("versamento", "prelievo", "dividendo", "cedola", "interessi", "commissione", "imposta", "rimborso",
                    "regolamento")
MASSIMO_ERRORI = 300
RIGHE_ANTEPRIMA = 50

INSIEMI = {
    "conti": {
        "titolo": "Conti",
        "colonne": ["nome", "tipo", "saldo", "ultimo_aggiornamento", "tasso", "tasso_nuovo", "tasso_dal", "soglia_bollo"],
        "obbligatorie": ["nome", "tipo"],
        "note": ["Il saldo non viene importato: è sempre la somma dei movimenti (importa anche movimenti.csv).",
                 "«Sostituisci» elimina i conti assenti dal file insieme ai loro movimenti; "
                 "i conti con lo stesso nome restano con i loro movimenti."],
    },
    "movimenti": {
        "titolo": "Movimenti",
        "colonne": ["conto", "data", "tipo", "importo", "descrizione", "categoria", "natura", "comparto"],
        "obbligatorie": ["conto", "data", "tipo", "importo"],
        "note": ["I conti devono già esistere (importa prima conti.csv).",
                 "«Aggiungi» non riconosce i doppioni: importare due volte lo stesso file raddoppia i movimenti.",
                 "Trasferimenti e addebiti degli investimenti tornano con il loro importo, ma come movimenti "
                 "singoli: il collegamento tra i due lati non è nel file. Gli addebiti si ricollegano da soli "
                 "all'operazione con la stessa data e lo stesso importo.",
                 "natura (versamento, dividendo, imposta...) e comparto sono facoltativi."],
    },
    "operazioni": {
        "titolo": "Operazioni sugli investimenti",
        "colonne": ["strumento", "sigla", "isin", "classe", "fonte", "simbolo", "borsa", "valuta_strumento",
                    "quotazione", "tipo", "data", "quantita", "prezzo", "valuta", "commissioni", "cambio", "ruolo",
                    "comparto", "rateo", "imposte", "comparto_destinazione", "cassa"],
        "obbligatorie": ["strumento", "classe", "valuta_strumento", "tipo", "data", "quantita", "prezzo"],
        "note": ["Gli strumenti mancanti vengono creati. Se il cambio è vuoto viene usato quello BCE del giorno.",
                 "Il ruolo (nucleo, emergenza, lungo termine, satellite), se indicato, viene assegnato allo strumento.",
                 "Le vendite che superano la quantità posseduta vengono scartate ed elencate dopo l'importazione.",
                 "comparto, rateo, imposte, comparto_destinazione (trasferimenti) e cassa sono facoltativi: un comparto "
                 "che non esiste viene creato; con la cassa l'operazione ne muove il saldo."],
    },
    "storico": {
        "titolo": "Storico del patrimonio",
        "colonne": ["data", "totale", "liquidita", "azioni", "etf", "cripto", "obbligazioni", "completo", "origine"],
        "obbligatorie": ["data", "liquidita"],
        "note": ["«Aggiungi» sovrascrive i giorni già presenti con i valori del file."],
    },
    "prezzi_manuali": {
        "titolo": "Prezzi manuali",
        "colonne": ["strumento", "valuta", "data", "prezzo"],
        "obbligatorie": ["strumento", "data", "prezzo"],
        "note": ["Gli strumenti devono già esistere (importa prima operazioni.csv)."],
    },
}


def insieme(nome: str) -> dict:
    if nome not in INSIEMI:
        raise ErroreDati("Insieme di dati sconosciuto")
    return INSIEMI[nome]


# ------------------------------------------------------------ esportazione

def esporta(con: sqlite3.Connection, nome: str) -> str:
    definizione = insieme(nome)
    uscita = io.StringIO()
    scrittore = csv.writer(uscita, delimiter=";", lineterminator="\r\n")
    scrittore.writerow(definizione["colonne"])
    for riga in _righe_esportazione(con, nome):
        scrittore.writerow(riga)
    return uscita.getvalue()


def _righe_esportazione(con: sqlite3.Connection, nome: str):
    if nome == "conti":
        for c in calcoli.saldi_conti(con):
            yield [c["nome"], TIPI_CONTO.get(c["tipo"], c["tipo"]), dec_csv(da_cent(c["saldo_cent"])),
                   c["saldo_aggiornato_il"] or "", (c["tasso"] or "").replace(".", ","),
                   (c["tasso_nuovo"] or "").replace(".", ","), data_it(c["tasso_dal"]) if c["tasso_dal"] else "",
                   dec_csv(da_cent(c["soglia_bollo_cent"])) if c["soglia_bollo_cent"] is not None else ""]
    elif nome == "movimenti":
        for m in tutte(con, """SELECT m.*, c.nome AS conto, k.nome AS comparto FROM movimenti m
                               JOIN conti c ON c.id = m.conto_id LEFT JOIN comparti k ON k.id = m.comparto_id
                               ORDER BY m.data, m.id"""):
            yield [m["conto"], data_it(m["data"]), m["tipo"], dec_csv(da_cent(m["importo_cent"])),
                   m["descrizione"], m["categoria"], m["natura"] or "", m["comparto"] or ""]
    elif nome == "operazioni":
        for o in tutte(con, """SELECT o.*, s.nome, s.sigla, s.isin, s.classe, s.fonte, s.simbolo, s.borsa,
                                      s.valuta AS valuta_strumento, s.quotazione, s.ruolo,
                                      k.nome AS comparto, kd.nome AS comparto_dest,
                                      (SELECT c.nome FROM movimenti m JOIN conti c ON c.id = m.conto_id
                                       WHERE m.operazione_id = o.id LIMIT 1) AS cassa
                               FROM operazioni o JOIN strumenti s ON s.id = o.strumento_id
                               LEFT JOIN comparti k ON k.id = o.comparto_id LEFT JOIN comparti kd ON kd.id = o.comparto_dest_id
                               ORDER BY o.data, o.id"""):
            yield [o["nome"], o["sigla"], o["isin"], o["classe"], o["fonte"], o["simbolo"], o["borsa"],
                   o["valuta_strumento"], o["quotazione"], o["tipo"], data_it(o["data"]),
                   dec_csv(D(o["quantita"])), dec_csv(D(o["prezzo"])), o["valuta"],
                   dec_csv(D(o["commissioni"] or "0")), dec_csv(D(o["cambio"] or "1")), o["ruolo"],
                   o["comparto"] or "", dec_csv(D(o["rateo"] or "0")), dec_csv(D(o["imposte"] or "0")),
                   o["comparto_dest"] or "", o["cassa"] or ""]
    elif nome == "storico":
        for r in tutte(con, "SELECT * FROM storico ORDER BY data"):
            yield [data_it(r["data"])] + [dec_csv(da_cent(r[c])) for c in (
                "totale_cent", "liquidita_cent", "azioni_cent", "etf_cent", "cripto_cent", "obbligazioni_cent")] + [
                "si" if r["completo"] else "no", r["origine"]]
    elif nome == "prezzi_manuali":
        for p in tutte(con, """SELECT p.*, s.nome, s.valuta FROM prezzi_manuali p
                               JOIN strumenti s ON s.id = p.strumento_id ORDER BY s.nome, p.data"""):
            yield [p["nome"], p["valuta"], data_it(p["data"]), dec_csv(D(p["prezzo"]))]


# -------------------------------------------------------------- lettura

def _leggi(testo: str, definizione: dict) -> list[tuple[int, dict, str]]:
    """Restituisce [(numero di riga, {colonna: valore}, riga originale)]."""
    testo = testo.lstrip("﻿")
    righe = [r for r in csv.reader(io.StringIO(testo), delimiter=";")]
    while righe and not any(c.strip() for c in righe[0]):
        righe.pop(0)
    if not righe:
        raise ErroreDati("Il file è vuoto")
    intestazione = [c.strip().lower() for c in righe[0]]
    if len(intestazione) == 1 and "," in intestazione[0]:
        raise ErroreDati("Il file deve usare il punto e virgola (;) come separatore, non la virgola")
    mancanti = [c for c in definizione["obbligatorie"] if c not in intestazione]
    if mancanti:
        raise ErroreDati("Colonne mancanti nella prima riga: " + ", ".join(mancanti)
                         + ". Colonne previste: " + "; ".join(definizione["colonne"]))
    risultato = []
    for numero, celle in enumerate(righe[1:], start=2):
        if not any(c.strip() for c in celle):
            continue
        valori = {col: (celle[i].strip() if i < len(celle) else "") for i, col in enumerate(intestazione)}
        risultato.append((numero, valori, ";".join(celle)))
    return risultato


def _scelta(valore: str, ammessi: dict[str, str] | tuple, campo: str) -> str:
    """Accetta sia il codice sia l'etichetta, senza distinguere maiuscole e minuscole."""
    v = valore.strip().lower()
    if isinstance(ammessi, dict):
        for codice, etichetta in ammessi.items():
            if v in (codice.lower(), etichetta.lower()):
                return codice
        possibili = ", ".join(ammessi.values())
    else:
        if v in ammessi:
            return v
        possibili = ", ".join(ammessi)
    raise ErroreDati(f"{campo}: «{valore}» non valido (valori ammessi: {possibili})")


def _valida(con: sqlite3.Connection, nome: str, v: dict, conti: dict[str, int], strumenti: dict[str, int]) -> dict:
    if nome == "conti":
        if not v["nome"]:
            raise ErroreDati("nome: valore mancante")
        tasso = dec(v.get("tasso"), "tasso", obbligatorio=False, non_negativo=True, italiano=True)
        tasso_nuovo = dec(v.get("tasso_nuovo"), "tasso_nuovo", obbligatorio=False, non_negativo=True, italiano=True)
        soglia = dec(v.get("soglia_bollo"), "soglia_bollo", obbligatorio=False, non_negativo=True, italiano=True)
        tasso_dal = data_da(v["tasso_dal"], "tasso_dal", futuro=True).isoformat() if v.get("tasso_dal") else ""
        if tasso_nuovo is not None and not tasso_dal:
            raise ErroreDati("tasso_dal: obbligatorio se c'è un nuovo tasso")
        return {"nome": v["nome"][:80], "tipo": _scelta(v["tipo"], TIPI_CONTO, "tipo"),
                "tasso": testo_dec(tasso) if tasso is not None else "",
                "tasso_nuovo": testo_dec(tasso_nuovo) if tasso_nuovo is not None else "",
                "tasso_dal": tasso_dal if tasso_nuovo is not None else "",
                "soglia_bollo_cent": in_cent(soglia) if soglia is not None else None}

    if nome == "movimenti":
        conto_id = conti.get(v["conto"].lower())
        if conto_id is None:
            raise ErroreDati(f"conto «{v['conto']}» inesistente")
        tipo = _scelta(v["tipo"], TIPI_MOVIMENTO, "tipo")
        importo = dec(v["importo"], "importo", italiano=True)
        if tipo == "entrata":
            importo = abs(importo)
        elif tipo == "uscita":
            importo = -abs(importo)
        if importo == 0 and tipo in ("entrata", "uscita"):
            raise ErroreDati("importo: non può essere zero")
        natura = (v.get("natura") or "").strip().lower()
        if natura and natura not in NATURE_MOVIMENTO:
            raise ErroreDati(f"natura: «{v['natura']}» non valida")
        return {"conto_id": conto_id, "data": data_da(v["data"], "data").isoformat(), "tipo": tipo,
                "importo_cent": in_cent(importo), "descrizione": v.get("descrizione", "")[:200],
                "categoria": v.get("categoria", "")[:60], "natura": natura, "comparto": (v.get("comparto") or "").strip()[:80]}

    if nome == "operazioni":
        if not v["strumento"]:
            raise ErroreDati("strumento: valore mancante")
        classe = _scelta(v["classe"], CLASSI, "classe")
        fonte = _scelta(v.get("fonte") or "manuale", FONTI, "fonte")
        simbolo = v.get("simbolo", "")
        if fonte != "manuale" and not simbolo:
            raise ErroreDati("simbolo: obbligatorio se la fonte non è «manuale»")
        valuta_strumento = v["valuta_strumento"].upper()
        if valuta_strumento not in VALUTE:
            raise ErroreDati(f"valuta_strumento: «{v['valuta_strumento']}» non gestita")
        valuta = (v.get("valuta") or valuta_strumento).upper()
        if valuta not in (valuta_strumento, "EUR"):
            raise ErroreDati(f"valuta: deve essere {valuta_strumento} oppure EUR")
        predefinita = "percentuale" if classe == "obbligazione" else "unita"
        quotazione = _scelta(v.get("quotazione") or predefinita, ("unita", "percentuale"), "quotazione")
        cambio = dec(v.get("cambio"), "cambio", obbligatorio=False, positivo=True, italiano=True)
        if valuta_strumento == "EUR":
            cambio = UNO
        return {
            "nome": v["strumento"][:120], "sigla": v.get("sigla", "")[:20], "isin": v.get("isin", "").upper()[:12],
            "classe": classe, "fonte": fonte, "simbolo": simbolo, "borsa": v.get("borsa", "")[:60],
            "valuta_strumento": valuta_strumento, "quotazione": quotazione,
            "tipo": _scelta(v["tipo"], ("acquisto", "vendita", "rimborso", "trasferimento"), "tipo"),
            "data": data_da(v["data"], "data").isoformat(),
            "quantita": dec(v["quantita"], "quantita", positivo=True, italiano=True),
            "prezzo": dec(v["prezzo"], "prezzo", non_negativo=True, italiano=True),
            "valuta": valuta,
            "commissioni": dec(v.get("commissioni"), "commissioni", obbligatorio=False, non_negativo=True,
                               italiano=True) or D(0),
            "cambio": cambio,
            "ruolo": _scelta(v["ruolo"], RUOLI, "ruolo") if v.get("ruolo") else "",
            "comparto": (v.get("comparto") or "").strip()[:80],
            "comparto_dest": (v.get("comparto_destinazione") or "").strip()[:80],
            "rateo": dec(v.get("rateo"), "rateo", obbligatorio=False, non_negativo=True, italiano=True) or D(0),
            "imposte": dec(v.get("imposte"), "imposte", obbligatorio=False, italiano=True) or D(0),
            "cassa": (v.get("cassa") or "").strip(),
        }

    if nome == "storico":
        valori = {c: dec(v.get(c), c, obbligatorio=(c == "liquidita"), italiano=True) or D(0)
                  for c in ("liquidita", "azioni", "etf", "cripto", "obbligazioni")}
        completo = (v.get("completo") or "si").strip().lower() not in ("no", "0", "false", "n")
        return {"data": data_da(v["data"], "data").isoformat(), "completo": completo,
                "origine": (v.get("origine") or "importato")[:20],
                **{c: in_cent(n) for c, n in valori.items()}}

    if nome == "prezzi_manuali":
        chiave = _chiave_strumento(v["strumento"], v.get("valuta", ""))
        strumento_id = strumenti.get(chiave) or strumenti.get(_chiave_strumento(v["strumento"], ""))
        if strumento_id is None:
            raise ErroreDati(f"strumento «{v['strumento']}» inesistente")
        return {"strumento_id": strumento_id, "data": data_da(v["data"], "data").isoformat(),
                "prezzo": dec(v["prezzo"], "prezzo", non_negativo=True, italiano=True)}

    raise ErroreDati("Insieme di dati sconosciuto")


def _chiave_strumento(nome: str, valuta: str) -> str:
    return f"{nome.strip().lower()}|{valuta.strip().upper()}"


def analizza(con: sqlite3.Connection, nome: str, testo: str) -> dict:
    """Controlla ogni riga: quelle non valide vengono elencate e non bloccano le altre."""
    definizione = insieme(nome)
    righe = _leggi(testo, definizione)
    conti = {c["nome"].lower(): c["id"] for c in tutte(con, "SELECT id, nome FROM conti")}
    strumenti: dict[str, int] = {}
    for s in tutte(con, "SELECT id, nome, valuta FROM strumenti"):
        strumenti[_chiave_strumento(s["nome"], s["valuta"])] = s["id"]
        strumenti.setdefault(_chiave_strumento(s["nome"], ""), s["id"])
    valide, errori = [], []
    for numero, valori, originale in righe:
        try:
            dato = _valida(con, nome, valori, conti, strumenti)
        except ErroreDati as e:
            errori.append({"riga": numero, "motivo": str(e), "contenuto": originale[:200]})
            continue
        except Exception:
            errori.append({"riga": numero, "motivo": "riga non leggibile", "contenuto": originale[:200]})
            continue
        dato["_riga"] = numero
        dato["_mostra"] = [valori.get(c, "") for c in definizione["colonne"]]
        valide.append(dato)
    return {"valide": valide, "errori": errori}


def anteprima(con: sqlite3.Connection, nome: str, testo: str) -> dict:
    definizione = insieme(nome)
    esito = analizza(con, nome, testo)
    tabella = {"conti": "conti", "movimenti": "movimenti", "operazioni": "operazioni",
               "storico": "storico", "prezzi_manuali": "prezzi_manuali"}[nome]
    esistenti = con.execute(f"SELECT COUNT(*) FROM {tabella}").fetchone()[0]
    return {
        "insieme": nome, "titolo": definizione["titolo"], "colonne": definizione["colonne"],
        "righe": [d["_mostra"] for d in esito["valide"][:RIGHE_ANTEPRIMA]],
        "valide": len(esito["valide"]), "errori": esito["errori"][:MASSIMO_ERRORI],
        "errori_totali": len(esito["errori"]), "esistenti": esistenti, "note": definizione["note"],
    }


# ------------------------------------------------------------ importazione

async def importa(con: sqlite3.Connection, nome: str, testo: str, modalita: str, mercato) -> dict:
    """Applica le righe valide. `modalita`: "aggiungi" oppure "sostituisci"."""
    if modalita not in ("aggiungi", "sostituisci"):
        raise ErroreDati("Scegli se aggiungere o sostituire")
    esito = analizza(con, nome, testo)
    valide, scartate = esito["valide"], list(esito["errori"])
    sostituisci = modalita == "sostituisci"
    ora = iso(adesso())
    importate = 0

    if nome == "conti":
        esistenti = {c["nome"].lower(): c["id"] for c in tutte(con, "SELECT id, nome FROM conti")}
        nel_file = set()
        for d in valide:
            chiave = d["nome"].lower()
            if chiave in nel_file:
                scartate.append({"riga": d["_riga"], "motivo": "conto ripetuto nel file", "contenuto": d["nome"]})
                continue
            nel_file.add(chiave)
            tassi = (d["tasso"], d["tasso_nuovo"], d["tasso_dal"], d["soglia_bollo_cent"])
            if chiave in esistenti:
                if sostituisci:
                    con.execute("""UPDATE conti SET tipo = ?, tasso = ?, tasso_nuovo = ?, tasso_dal = ?, soglia_bollo_cent = ?
                                   WHERE id = ?""", (d["tipo"], *tassi, esistenti[chiave]))
                    importate += 1
                else:
                    scartate.append({"riga": d["_riga"], "motivo": "conto già esistente", "contenuto": d["nome"]})
                continue
            con.execute("""INSERT INTO conti (nome, tipo, creato_il, tasso, tasso_nuovo, tasso_dal, soglia_bollo_cent)
                           VALUES (?, ?, ?, ?, ?, ?, ?)""", (d["nome"], d["tipo"], ora, *tassi))
            importate += 1
        if sostituisci:
            for chiave, conto_id in esistenti.items():
                if chiave not in nel_file:
                    con.execute("DELETE FROM conti WHERE id = ?", (conto_id,))

    elif nome == "movimenti":
        if sostituisci:
            con.execute("DELETE FROM movimenti")
        for d in valide:
            comparto = _comparto(con, d["comparto"], ora, crea=False)
            con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                                  natura, comparto_id)
                           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (d["conto_id"], d["data"], d["importo_cent"], d["tipo"], d["descrizione"], d["categoria"], ora,
                         d["natura"], comparto))
            importate += 1
        ricollega_regolamenti(con)
        con.execute("UPDATE conti SET saldo_aggiornato_il = ? WHERE id IN (SELECT DISTINCT conto_id FROM movimenti)", (ora,))

    elif nome == "operazioni":
        importate = await _importa_operazioni(con, valide, scartate, sostituisci, mercato, ora)

    elif nome == "storico":
        if sostituisci:
            con.execute("DELETE FROM storico")
        from app.portafoglio.storico import scrivi
        for d in valide:
            scrivi(con, d["data"], d["liquidita"],
                   {"azione": d["azioni"], "etf": d["etf"], "cripto": d["cripto"], "obbligazione": d["obbligazioni"]},
                   d["completo"], d["origine"])
            importate += 1

    elif nome == "prezzi_manuali":
        if sostituisci:
            con.execute("DELETE FROM prezzi_manuali")
        for d in valide:
            con.execute("""INSERT INTO prezzi_manuali (strumento_id, data, prezzo, inserito_il) VALUES (?, ?, ?, ?)
                           ON CONFLICT(strumento_id, data) DO UPDATE SET prezzo = excluded.prezzo""",
                        (d["strumento_id"], d["data"], testo_dec(d["prezzo"]), ora))
            importate += 1

    scartate.sort(key=lambda e: e["riga"])
    return {"importate": importate, "scartate": scartate[:MASSIMO_ERRORI], "scartate_totali": len(scartate)}


async def _importa_operazioni(con, valide: list[dict], scartate: list[dict], sostituisci: bool,
                              mercato, ora: str) -> int:
    # Cambi mancanti: quello BCE del giorno dell'operazione.
    pronte = []
    for d in valide:
        d["_cambio_manuale"] = int(d["cambio"] is not None and d["valuta_strumento"] != "EUR")
        if d["cambio"] is None:
            try:
                d["cambio"] = await mercato.cambio_del_giorno(d["valuta_strumento"], date.fromisoformat(d["data"]))
            except ErroreDati as e:
                scartate.append({"riga": d["_riga"], "motivo": str(e), "contenuto": d["nome"]})
                continue
        pronte.append(d)

    if sostituisci:
        # I movimenti di conto legati alle operazioni restano (i saldi non cambiano), ma non sono più collegati.
        con.execute("UPDATE movimenti SET operazione_id = NULL WHERE operazione_id IS NOT NULL")
        con.execute("DELETE FROM operazioni")
    nuove: dict[int, list[tuple[int, int]]] = {}      # strumento -> [(id operazione, riga)]
    casse_op: dict[int, str] = {}                       # operazione -> nome della cassa su cui si regola
    for d in pronte:
        if d["fonte"] != "manuale":
            s = una(con, "SELECT * FROM strumenti WHERE fonte = ? AND simbolo = ?", d["fonte"], d["simbolo"])
        else:
            s = una(con, """SELECT * FROM strumenti WHERE fonte = 'manuale' AND nome = ? COLLATE NOCASE
                            AND classe = ? AND valuta = ?""", d["nome"], d["classe"], d["valuta_strumento"])
        if s and s["valuta"] != d["valuta_strumento"]:
            scartate.append({"riga": d["_riga"], "contenuto": d["nome"],
                             "motivo": f"lo strumento esiste già con valuta {s['valuta']}"})
            continue
        if s:
            strumento_id = s["id"]
            if d["ruolo"]:
                con.execute("UPDATE strumenti SET ruolo = ? WHERE id = ?", (d["ruolo"], strumento_id))
        else:
            strumento_id = con.execute(
                """INSERT INTO strumenti (classe, nome, sigla, isin, simbolo, fonte, borsa, valuta, quotazione, creato_il, ruolo)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (d["classe"], d["nome"], d["sigla"], d["isin"], d["simbolo"], d["fonte"], d["borsa"],
                 d["valuta_strumento"], d["quotazione"], ora, d["ruolo"])).lastrowid
        comparto = _comparto(con, d["comparto"], ora, crea=True) or struttura.comparto_predefinito(con)
        dest = _comparto(con, d["comparto_dest"], ora, crea=True) if d["tipo"] == "trasferimento" else None
        if d["tipo"] == "trasferimento" and (not dest or dest == comparto):
            scartate.append({"riga": d["_riga"], "contenuto": d["nome"], "motivo": "trasferimento senza comparto_destinazione valido"})
            continue
        op_id = con.execute(
            """INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, commissioni, cambio, cambio_manuale, creato_il,
                                       comparto_id, rateo, imposte, comparto_dest_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (strumento_id, d["tipo"], d["data"], testo_dec(d["quantita"]), testo_dec(d["prezzo"]), d["valuta"],
             testo_dec(d["commissioni"]), testo_dec(d["cambio"]), d["_cambio_manuale"], ora,
             comparto, testo_dec(d["rateo"]), testo_dec(d["imposte"]), dest)).lastrowid
        if d["cassa"]:
            casse_op[op_id] = d["cassa"]
        nuove.setdefault(strumento_id, []).append((op_id, d["_riga"]))

    # Coerenza: una vendita importata non può superare la quantità posseduta in quel momento.
    importate = sum(len(v) for v in nuove.values())
    for strumento_id, aggiunte in nuove.items():
        s = una(con, "SELECT * FROM strumenti WHERE id = ?", strumento_id)
        righe_nuove = dict(aggiunte)
        while True:
            ops = tutte(con, "SELECT * FROM operazioni WHERE strumento_id = ?", strumento_id)
            try:
                calcoli.carico(s, ops)
                break
            except ErroreDati as e:
                vendite = [o for o in calcoli.ordina(ops) if o["tipo"] == "vendita" and o["id"] in righe_nuove]
                if not vendite:
                    raise ErroreDati(f"Importazione annullata: operazioni incoerenti per {s['nome']} ({e})") from e
                # Si scarta la vendita importata più recente e si ricontrolla.
                peggiore = vendite[-1]
                con.execute("DELETE FROM operazioni WHERE id = ?", (peggiore["id"],))
                scartate.append({"riga": righe_nuove.pop(peggiore["id"]), "contenuto": s["nome"],
                                 "motivo": "vendita superiore alla quantità posseduta"})
                importate -= 1
    if sostituisci:
        con.execute("DELETE FROM strumenti WHERE candidato = 0 AND id NOT IN (SELECT DISTINCT strumento_id FROM operazioni)")
    # Prima si ricollegano gli addebiti già presenti (stessa data e stesso importo); poi, per le operazioni con una
    # cassa nel file e ancora senza addebito, lo si crea.
    ricollega_regolamenti(con)
    conti = {c["nome"].lower(): c["id"] for c in tutte(con, "SELECT id, nome FROM conti")}
    for op_id, nome_cassa in casse_op.items():
        conto_id = conti.get(nome_cassa.lower())
        o = una(con, "SELECT * FROM operazioni WHERE id = ?", op_id)
        if not conto_id or not o or o["tipo"] == "trasferimento" or una(con, "SELECT 1 FROM movimenti WHERE operazione_id = ?", op_id):
            continue
        s = una(con, "SELECT * FROM strumenti WHERE id = ?", o["strumento_id"])
        cent = in_cent(calcoli.totale_operazione_eur(s, o))
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                              operazione_id, natura, comparto_id)
                       VALUES (?, ?, ?, 'investimento', ?, '', ?, ?, 'regolamento', ?)""",
                    (conto_id, o["data"], -cent if o["tipo"] == "acquisto" else cent,
                     ("Acquisto " if o["tipo"] == "acquisto" else "Vendita ") + s["nome"], ora, op_id, o["comparto_id"]))
    return importate


def _comparto(con: sqlite3.Connection, nome: str, ora: str, *, crea: bool) -> int | None:
    """Il comparto con quel nome; se manca lo crea (senza cassa) oppure restituisce None."""
    if not nome:
        return None
    r = una(con, "SELECT id FROM comparti WHERE nome = ? COLLATE NOCASE", nome)
    if r:
        return r["id"]
    if not crea:
        return None
    return con.execute("INSERT INTO comparti (nome, descrizione, cassa_id, creato_il) VALUES (?, '', NULL, ?)",
                       (nome, ora)).lastrowid


def ricollega_regolamenti(con: sqlite3.Connection) -> int:
    """Gli addebiti degli investimenti rimasti senza operazione (dopo un'importazione che sostituisce) si ricollegano
    all'operazione senza addebito con la stessa data e lo stesso importo. Restituisce quanti ne ha ricollegati."""
    orfani = tutte(con, "SELECT * FROM movimenti WHERE tipo = 'investimento' AND operazione_id IS NULL ORDER BY data, id")
    if not orfani:
        return 0
    strumenti = {s["id"]: s for s in tutte(con, "SELECT * FROM strumenti")}
    liberi: dict[tuple[str, int], list[dict]] = {}
    for o in tutte(con, """SELECT * FROM operazioni WHERE tipo <> 'trasferimento'
                           AND id NOT IN (SELECT operazione_id FROM movimenti WHERE operazione_id IS NOT NULL) ORDER BY id"""):
        cent = in_cent(calcoli.totale_operazione_eur(strumenti[o["strumento_id"]], o))
        liberi.setdefault((o["data"], -cent if o["tipo"] == "acquisto" else cent), []).append(o)
    collegati = 0
    for m in orfani:
        candidati = liberi.get((m["data"], m["importo_cent"]))
        if candidati:
            o = candidati.pop(0)
            con.execute("UPDATE movimenti SET operazione_id = ?, natura = 'regolamento', comparto_id = ? WHERE id = ?",
                        (o["id"], o["comparto_id"], m["id"]))
            collegati += 1
    return collegati
