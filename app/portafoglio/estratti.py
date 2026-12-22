"""Importazione degli estratti conto: Broker Demo (CSV delle transazioni) e BancaDemo (xlsx «Ultime transazioni»).

Il lavoro si fa in due tempi con lo stesso calcolo: `piano_*` costruisce che cosa cambierebbe (anteprima) e
`applica_*` lo scrive. Ogni riga importata porta un `riferimento` (l'identificativo della banca, o una chiave
costruita con data, importo e testo): un estratto importato due volte non crea doppioni.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

from app.contabilita import categorie, struttura
from app.db import tutte, una
from app.portafoglio.calcoli import fattore
from app.util import adesso, D, ErroreDati, in_cent, iso, testo_dec, ZERO

SOGLIA_QUANTITA = Decimal("0.00001")
GIORNI_DI_TOLLERANZA = 4        # un movimento scritto a mano e quello della banca possono differire di qualche giorno
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
CLASSI_TR = {"STOCK": "azione", "FUND": "etf", "CRYPTO": "cripto", "BOND": "obbligazione"}


# ------------------------------------------------------------------ lettura dei file

def riconosci(contenuto: bytes) -> str:
    """'tr' per il CSV di Broker Demo, 'bancademo' per l'xlsx di BancaDemo."""
    if contenuto[:2] == b"PK":
        return "bancademo"
    testo = contenuto[:600].decode("utf-8-sig", errors="ignore")
    if "transaction_id" in testo and "account_type" in testo:
        return "tr"
    raise ErroreDati("Non riconosco il file: serve il CSV delle transazioni di Broker Demo o l'xlsx «Ultime transazioni» di BancaDemo")


def _dec(testo: str) -> Decimal | None:
    testo = (testo or "").strip()
    if not testo:
        return None
    try:
        return Decimal(testo)
    except InvalidOperation:
        raise ErroreDati(f"Numero non valido nell'estratto: «{testo}»") from None


def leggi_tr(contenuto: bytes) -> list[dict]:
    lettore = csv.DictReader(io.StringIO(contenuto.decode("utf-8-sig")))
    righe = []
    for r in lettore:
        if not r.get("transaction_id"):
            continue
        righe.append({
            "quando": r["datetime"], "data": r["date"], "categoria": r["category"], "tipo": r["type"],
            "classe": r["asset_class"], "nome": r["name"], "simbolo": r["symbol"],
            "quantita": _dec(r["shares"]), "prezzo": _dec(r["price"]), "importo": _dec(r["amount"]),
            "commissione": _dec(r["fee"]), "tasse": _dec(r["tax"]), "id": r["transaction_id"],
            "descrizione": r["description"],
        })
    return sorted(righe, key=lambda r: (r["quando"], r["id"]))


def _colonna(rif: str) -> str:
    return re.match(r"[A-Z]+", rif).group(0)


def leggi_bancademo(contenuto: bytes) -> list[dict]:
    try:
        z = zipfile.ZipFile(io.BytesIO(contenuto))
        stringhe = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", NS):
                stringhe.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
        foglio = ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise ErroreDati("Il file xlsx non si legge: scaricalo di nuovo da BancaDemo") from None
    righe = []
    for riga in foglio.iter("{%s}row" % NS["m"]):
        celle = {}
        for c in riga.findall("m:c", NS):
            v = c.find("m:v", NS)
            if v is None:
                continue
            celle[_colonna(c.get("r"))] = stringhe[int(v.text)] if c.get("t") == "s" else v.text
        if not re.match(r"^\d{2}/\d{2}/\d{4}$", celle.get("B", "")) or "F" not in celle:
            continue                                  # intestazioni e righe vuote
        giorno = lambda t: datetime.strptime(t, "%d/%m/%Y").date().isoformat()
        righe.append({"valuta_il": giorno(celle["B"]), "data": giorno(celle.get("C", celle["B"])),
                      "voce": celle.get("D", "").strip(), "movimento": celle.get("E", "").strip(),
                      "importo": D(celle["F"]), "disponibile": D(celle["H"]) if "H" in celle else None,
                      "osservazioni": celle.get("J", "").strip()})
    if not righe:
        raise ErroreDati("Nel file non ci sono movimenti: controlla che sia l'estratto «Ultime transazioni» di BancaDemo")
    return righe


def _chiave_bancademo(r: dict) -> str:
    """Identifica un movimento BancaDemo: due righe uguali (stessa data, importo e testo) si distinguono dal saldo."""
    return f"bancademo|{r['data']}|{r['importo']}|{r['voce'][:40]}|{r['osservazioni'][:30]}|{r['disponibile']}"


def _impronta_bancademo(riferimento: str) -> tuple | None:
    """Data, importo e saldo dopo il movimento, letti dal riferimento. BancaDemo a volte accorcia il testo
    tra un estratto e l'altro: per riconoscere un movimento già importato contano solo questi tre."""
    parti = riferimento.split("|")
    if len(parti) < 6 or parti[0] != "bancademo":
        return None
    try:
        return parti[1], Decimal(parti[2]), Decimal(parti[-1]) if parti[-1] != "None" else None
    except ArithmeticError:
        return None


# ------------------------------------------------------------------ Broker Demo

def _normalizza(testo: str) -> str:
    return re.sub(r"[^a-z0-9]", "", testo.lower())


def _trova_strumento(strumenti: list[dict], riga: dict) -> dict | None:
    simbolo = riga["simbolo"].upper()
    for s in strumenti:
        if s["isin"] and s["isin"].upper() == simbolo:
            return s
    nome = _normalizza(riga["nome"])
    for s in strumenti:
        if nome and nome in (_normalizza(s["nome"]), _normalizza(s["sigla"])) or (
                nome and _normalizza(s["nome"]).startswith(nome) and len(nome) >= 5):
            return s
    return None


def _fattore_frazionamenti(frazionamenti: list[dict], giorno: str) -> tuple[Decimal, Decimal]:
    """(moltiplicatore della quantità, divisore del prezzo) per un'operazione fatta in `giorno`."""
    m = Decimal(1)
    for f in frazionamenti:
        if giorno < f["data"]:
            m *= Decimal(f["a"]) / Decimal(f["da"])
    return m, m


def piano_tr(con: sqlite3.Connection, righe: list[dict], conto_id: int | None, saldo_reale: Decimal | None) -> dict:
    strumenti = tutte(con, "SELECT * FROM strumenti WHERE candidato = 0")
    frazionamenti = tutte(con, "SELECT * FROM frazionamenti")
    riferimenti = {r["riferimento"] for r in tutte(con, "SELECT riferimento FROM operazioni WHERE riferimento <> ''")}
    riferimenti_mov = {r["riferimento"] for r in tutte(con, "SELECT riferimento FROM movimenti WHERE riferimento <> ''")}
    riferimenti_div = {r["riferimento"] for r in tutte(con, "SELECT riferimento FROM dividendi WHERE riferimento <> ''")}
    problemi: list[str] = []
    piano = {"tipo": "tr", "righe": len(righe), "operazioni_nuove": [], "operazioni_da_collegare": [], "operazioni_da_togliere": [],
             "operazioni_da_correggere": [],
             "strumenti_nuovi": [], "strumenti": [], "movimenti": [], "dividendi": [], "problemi": problemi,
             "isin_da_scrivere": []}

    # --- operazioni sui titoli
    per_titolo: dict[tuple[str, str], list[dict]] = {}
    for r in righe:
        if r["categoria"] == "TRADING" and r["tipo"] in ("BUY", "SELL") and r["quantita"] is not None and r["id"] not in riferimenti:
            per_titolo.setdefault((r["simbolo"], r["nome"]), []).append(r)
    for (simbolo, nome), gruppo in per_titolo.items():
        s = _trova_strumento(strumenti, gruppo[0])
        fr = [f for f in frazionamenti if s and f["strumento_id"] == s["id"]]
        nuove = []
        for r in gruppo:
            moltiplicatore, _ = _fattore_frazionamenti(fr, r["data"])
            quantita = abs(r["quantita"]) * moltiplicatore
            prezzo = r["prezzo"] / moltiplicatore if r["prezzo"] is not None else ZERO
            nuove.append({"riferimento": r["id"], "tipo": "acquisto" if r["tipo"] == "BUY" else "vendita", "data": r["data"],
                          "quantita": quantita, "prezzo": prezzo,
                          "commissioni": abs(r["commissione"]) if r["commissione"] else ZERO})
        voce = {"nome": nome, "isin": simbolo if re.match(r"^[A-Z]{2}[A-Z0-9]{9}\d$", simbolo) else "", "operazioni": len(nuove)}
        if s is None:
            classe = CLASSI_TR.get(gruppo[0]["classe"], "azione")
            if gruppo[0]["classe"] == "DERIVATIVE":
                # shortcut: niente classe «derivato» (servirebbe una colonna nello storico e una migrazione), si crea come azione
                problemi.append(f"«{nome}» è un derivato (knock-out, warrant o certificato): lo creo come azione con prezzo manuale, "
                                "senza leva né scadenza. Aggiorna il prezzo a mano finché è aperto.")
            quantita_netta = sum((o["quantita"] if o["tipo"] == "acquisto" else -o["quantita"]) for o in nuove)
            piano["strumenti_nuovi"].append({"nome": nome, "isin": voce["isin"], "classe": classe,
                                             "sigla": "" if classe == "cripto" else (nome[:20]), "operazioni": nuove,
                                             "chiuso": abs(quantita_netta) < SOGLIA_QUANTITA})
            voce["azione"] = "nuovo, già chiuso" if abs(quantita_netta) < SOGLIA_QUANTITA else "nuovo, ancora in portafoglio"
            if abs(quantita_netta) >= SOGLIA_QUANTITA:
                voce["azione"] = "nuovo (con quantità residua: verrà creato con prezzo manuale)"
            piano["strumenti"].append(voce)
            continue
        if voce["isin"] and not s["isin"]:
            piano["isin_da_scrivere"].append({"strumento_id": s["id"], "isin": voce["isin"]})
        esistenti = tutte(con, "SELECT * FROM operazioni WHERE strumento_id = ? AND riferimento = '' AND tipo <> 'trasferimento' ORDER BY data, id", s["id"])
        # 1) operazioni già registrate a mano con stessa data, tipo e quantità: si collegano all'estratto
        collegate = []
        for o in list(nuove):
            for e in list(esistenti):
                if (e["data"] == o["data"] and e["tipo"] == o["tipo"]
                        and abs(D(e["quantita"]) - o["quantita"]) <= SOGLIA_QUANTITA * 100):
                    collegate.append({"id": e["id"], "riferimento": o["riferimento"]})
                    nuove.remove(o)
                    esistenti.remove(e)
                    break
        piano["operazioni_da_collegare"] += collegate
        # 1b) acquisti scritti a mano con la quantità calcolata dall'app (per esempio con «Registra il PAC»): stesso
        #     strumento, data entro GIORNI_DI_TOLLERANZA giorni e importo simile. Si collegano e prendono data,
        #     quantità, prezzo e commissioni dell'estratto; il loro movimento di cassa segue il nuovo importo.
        corrette = _correggi_acquisti_a_mano(con, s, nome, nuove, esistenti) if s["valuta"] == "EUR" else []
        piano["operazioni_da_correggere"] += corrette
        # 2) il resto: se ci sono ancora operazioni a mano (per esempio il caricamento iniziale) si sostituiscono,
        #    ma solo se le quantità tornano esattamente
        if nuove and esistenti:
            netto = lambda ops, q="quantita": sum((D(o[q]) if o["tipo"] == "acquisto" else -D(o[q])) for o in ops)
            if abs(netto(esistenti) - netto(nuove)) <= SOGLIA_QUANTITA * 10:
                piano["operazioni_da_togliere"] += [e["id"] for e in esistenti]
                voce["azione"] = f"sostituisce {len(esistenti)} operazion{'e' if len(esistenti) == 1 else 'i'} con {len(nuove)} vere"
            else:
                problemi.append(f"{nome}: le quantità non tornano (nell'app {testo_dec(netto(esistenti))}, "
                                f"nell'estratto {testo_dec(netto(nuove))}). Non importo questo titolo.")
                voce["azione"] = "da controllare"
                piano["strumenti"].append(voce)
                continue
        else:
            voce["azione"] = f"aggiunge {len(nuove)}" if nuove else "già presente"
            if corrette:
                voce["azione"] = (voce["azione"] + ", " if nuove else "") +                     f"corregge {len(corrette)} acquist{'o' if len(corrette) == 1 else 'i'} scritt{'o' if len(corrette) == 1 else 'i'} a mano"
        piano["operazioni_nuove"] += [{**o, "strumento_id": s["id"], "valuta_strumento": s["valuta"]} for o in nuove]
        piano["strumenti"].append(voce)

    # --- movimenti di cassa e dividendi
    conto = una(con, "SELECT * FROM conti WHERE id = ?", conto_id) if conto_id else None
    taglio = None
    if conto:
        r = una(con, "SELECT MIN(data) AS d FROM movimenti WHERE conto_id = ? AND tipo = 'saldo_iniziale'", conto["id"])
        taglio = r["d"] if r else None
    regole = categorie.leggi_regole(con)
    for r in righe:
        if r["id"] in riferimenti_mov or r["id"] in riferimenti_div:
            continue
        if "DIVIDEND" in r["tipo"]:
            s = _trova_strumento(strumenti, r)
            netto = (r["importo"] or ZERO) + (r["tasse"] or ZERO)
            if s is None or netto <= 0:
                problemi.append(f"Dividendo di «{r['nome']}» del {r['data']} non collegato a una posizione: l'ho saltato.")
                continue
            piano["dividendi"].append({"riferimento": r["id"], "strumento_id": s["id"], "nome": s["nome"], "data": r["data"],
                                       "importo": netto})
            continue
        if r["categoria"] == "CASH" and conto and taglio and r["data"] >= taglio:
            netto = (r["importo"] or ZERO) + (r["tasse"] or ZERO)
            if netto == 0:
                continue
            nome = {"INTEREST_PAYMENT": "Interessi Broker Demo"}.get(r["tipo"], r["descrizione"][:80] or r["tipo"])
            natura = "interessi" if "INTEREST" in r["tipo"] else "imposta" if "TAX" in r["tipo"] else ""
            tipo = "entrata" if netto > 0 else "uscita"
            piano["movimenti"].append({"riferimento": r["id"], "data": r["data"], "importo": netto,
                                       "tipo": tipo, "descrizione": nome, "natura": natura,
                                       "categoria": categorie.per_nuovo(con, tipo, nome, natura=natura, regole=regole)})
    for d in piano["dividendi"]:
        # il dividendo accreditato sul conto è già un movimento di cassa: lo si registra anche lì
        if conto and taglio and d["data"] >= taglio:
            piano["movimenti"].append({"riferimento": "div-" + d["riferimento"], "data": d["data"], "importo": d["importo"],
                                       "tipo": "entrata", "descrizione": "Dividendo " + d["nome"], "categoria": "Dividendi",
                                       "natura": "dividendo"})
    # Versione 27: acquisti e vendite muovono la cassa. Ogni operazione nuova dopo il saldo iniziale del conto
    # ha il suo movimento di regolamento; quelle sostituite portano via il loro.
    piano["regolamenti"] = {}
    if conto and taglio:
        per_id = {s["id"]: s for s in strumenti}
        nuove = [(o, per_id.get(o["strumento_id"])) for o in piano["operazioni_nuove"]]
        nuove += [(o, None) for s in piano["strumenti_nuovi"] for o in s["operazioni"]]
        for o, s in nuove:
            if o["data"] < taglio:
                continue
            lordo = o["quantita"] * o["prezzo"] * (fattore(s) if s else Decimal(1))
            importo = -(lordo + o["commissioni"]) if o["tipo"] == "acquisto" else lordo - o["commissioni"]
            piano["regolamenti"][o["riferimento"]] = {"data": o["data"], "importo": importo}
    piano["regolamenti_tolti"] = Decimal(0)
    if piano["operazioni_da_togliere"]:
        segnaposto = ", ".join("?" * len(piano["operazioni_da_togliere"]))
        r = con.execute(f"SELECT COALESCE(SUM(importo_cent), 0) FROM movimenti WHERE operazione_id IN ({segnaposto})",
                        piano["operazioni_da_togliere"]).fetchone()[0]
        piano["regolamenti_tolti"] = Decimal(r) / 100
    _collega_movimenti_a_mano(con, piano, conto)
    _saldo(con, piano, conto, saldo_reale)
    _avvisa_righe_non_lette(piano, righe, strumenti, frazionamenti)
    return piano


def _avvisa_righe_non_lette(piano: dict, righe: list[dict], strumenti: list[dict], frazionamenti: list[dict]) -> None:
    """Dice quali righe dell'estratto non si leggono (frazionamenti, trasferimenti di titoli, saveback...).
    Solo se l'estratto porta qualcosa di nuovo: altrimenti lo stesso file riavvisa all'infinito.
    shortcut: i tipi non riconosciuti avvisano a ogni anteprima con novità, quando se ne aggiunge uno gestito lo si toglie da qui."""
    if not (piano["operazioni_nuove"] or piano["strumenti_nuovi"] or piano["movimenti"] or piano["dividendi"]):
        return
    for r in righe:
        if r["categoria"] == "CASH" or "DIVIDEND" in r["tipo"] or (r["categoria"] == "TRADING" and r["tipo"] in ("BUY", "SELL")):
            continue
        s = _trova_strumento(strumenti, r)
        if r["tipo"] == "SPLIT":
            if s and any(f["strumento_id"] == s["id"] and f["data"] == r["data"] for f in frazionamenti):
                continue        # già registrato a mano
            piano["problemi"].append(
                f"Frazionamento (split) di «{r['nome']}» del {date.fromisoformat(r['data']).strftime('%d/%m/%Y')}: non lo leggo da solo. "
                "Registralo in Strumenti → Scheda della posizione → Frazionamento, altrimenti la quantità resta sbagliata.")
        else:
            piano["problemi"].append(
                f"Riga non letta del {date.fromisoformat(r['data']).strftime('%d/%m/%Y')}: {r['categoria']} / {r['tipo']}"
                f"{' · ' + r['nome'] if r['nome'] else ''}. Controllala a mano.")


def _totale_acquisto(s: dict, quantita, prezzo, commissioni, extra=ZERO) -> Decimal:
    return D(quantita) * D(prezzo) * fattore(s) + D(commissioni) + extra


def _correggi_acquisti_a_mano(con: sqlite3.Connection, s: dict, nome: str, nuove: list[dict], esistenti: list[dict]) -> list[dict]:
    """Abbina gli acquisti dell'estratto rimasti a quelli scritti a mano in euro con importo simile (scarto fino a 1 € o
    al 2%) e data vicina; toglie gli abbinati da `nuove` ed `esistenti` e dice come correggerli."""
    corrette = []
    for o in [x for x in nuove if x["tipo"] == "acquisto"]:
        giorno = date.fromisoformat(o["data"][:10])
        vero = _totale_acquisto(s, o["quantita"], o["prezzo"], o["commissioni"])
        tolleranza = max(Decimal(1), vero * Decimal("0.02"))
        vicini = []
        for e in esistenti:
            if e["tipo"] != "acquisto" or e["valuta"] != "EUR":
                continue
            scritto = _totale_acquisto(s, e["quantita"], e["prezzo"], e["commissioni"], D(e.get("rateo") or "0") + D(e.get("imposte") or "0"))
            giorni = abs((date.fromisoformat(e["data"][:10]) - giorno).days)
            if giorni <= GIORNI_DI_TOLLERANZA and abs(scritto - vero) <= tolleranza:
                vicini.append((giorni, abs(scritto - vero), e["id"], e, scritto))
        if not vicini:
            continue
        _, _, _, e, scritto = min(vicini, key=lambda v: v[:3])
        esistenti.remove(e)
        nuove.remove(o)
        cassa = una(con, "SELECT conto_id, importo_cent FROM movimenti WHERE operazione_id = ?", e["id"])
        corrette.append({"id": e["id"], "riferimento": o["riferimento"], "nome": nome, "data": o["data"],
                         "quantita": o["quantita"], "prezzo": o["prezzo"], "commissioni": o["commissioni"],
                         "quantita_prima": D(e["quantita"]), "data_prima": e["data"], "importo_prima": scritto, "importo": vero,
                         "conto_id": cassa["conto_id"] if cassa else None,
                         # di quanto cambia il saldo della cassa: il movimento passa da −scritto a −vero
                         "differenza_cassa": (Decimal(cassa["importo_cent"]) / 100 + vero.quantize(Decimal("0.01"))) if cassa else ZERO})
    return corrette


def _parla_di_interessi(*testi) -> bool:
    return any(p in (t or "").lower() for t in testi for p in ("interess", "intereses"))


def _e_interesse(m: dict) -> bool:
    return m["importo"] > 0 and (m.get("natura") == "interessi" or _parla_di_interessi(m.get("descrizione")))


def _collega_movimenti_a_mano(con: sqlite3.Connection, piano: dict, conto: dict | None) -> None:
    """Un movimento dell'estratto già scritto a mano (per esempio il bonifico del PAC registrato dalla carta «Da fare»
    o gli interessi) non si aggiunge una seconda volta: stesso conto, stesso importo, data entro GIORNI_DI_TOLLERANZA
    giorni. Al movimento a mano si attacca il riferimento della banca, così anche le importazioni dopo lo riconoscono.
    Ogni movimento a mano si collega a una sola riga, la più vicina per data."""
    piano["movimenti_da_collegare"] = []
    if not conto or not piano["movimenti"]:
        return
    liberi = tutte(con, """SELECT * FROM movimenti WHERE conto_id = ? AND riferimento = '' AND operazione_id IS NULL
                             AND tipo IN ('entrata', 'uscita', 'trasferimento')""", conto["id"])
    restano = []
    for m in piano["movimenti"]:
        giorno, cent = date.fromisoformat(m["data"][:10]), in_cent(m["importo"])
        vicini = [l for l in liberi if l["importo_cent"] == cent
                  and abs(date.fromisoformat(l["data"][:10]) - giorno) <= timedelta(days=GIORNI_DI_TOLLERANZA)]
        correggi = False
        if not vicini and _e_interesse(m):
            # interessi registrati a mano con l'importo stimato («Da fare»): importo simile (fino a 1 € o al 25%),
            # si collegano e prendono importo e data della banca
            vicini = [l for l in liberi if l["natura"] == "interessi" and l["importo_cent"] > 0
                      and abs(l["importo_cent"] - cent) <= max(100, cent // 4)
                      and abs(date.fromisoformat(l["data"][:10]) - giorno) <= timedelta(days=GIORNI_DI_TOLLERANZA)]
            correggi = bool(vicini)
        if not vicini:
            restano.append(m)
            continue
        scelto = min(vicini, key=lambda l: (abs(date.fromisoformat(l["data"][:10]) - giorno), abs(l["importo_cent"] - cent), l["id"]))
        liberi.remove(scelto)
        collegato = {"id": scelto["id"], "riferimento": m["riferimento"], "data": scelto["data"],
                     "importo": Decimal(scelto["importo_cent"]) / 100, "descrizione": scelto["descrizione"]}
        if correggi:
            collegato.update({"importo_banca": m["importo"], "data_banca": m["data"]})
        piano["movimenti_da_collegare"].append(collegato)
    piano["movimenti"] = restano


def _saldo(con: sqlite3.Connection, piano: dict, conto: dict | None, atteso: Decimal | None) -> None:
    """Saldo del conto dopo l'importazione e, se la banca ne dà uno, l'allineamento con una rettifica."""
    piano["saldo"] = None
    if not conto:
        return
    r = una(con, "SELECT COALESCE(SUM(importo_cent), 0) AS s FROM movimenti WHERE conto_id = ?", conto["id"])
    attuale = Decimal(r["s"]) / 100
    tolte = sum((Decimal(m["importo_cent"]) / 100 for m in piano.get("movimenti_da_togliere", [])), ZERO)
    dopo = attuale - tolte + sum((m["importo"] for m in piano["movimenti"]), ZERO)
    dopo += sum((r["importo"] for r in piano.get("regolamenti", {}).values()), ZERO) - piano.get("regolamenti_tolti", ZERO)
    dopo -= sum((c["differenza_cassa"] for c in piano.get("operazioni_da_correggere", []) if c["conto_id"] == conto["id"]), ZERO)
    dopo += sum((m["importo_banca"] - m["importo"] for m in piano.get("movimenti_da_collegare", []) if "importo_banca" in m), ZERO)
    rettifica = (atteso - dopo).quantize(Decimal("0.01")) if atteso is not None else ZERO
    piano["rettifica"] = rettifica
    piano["saldo"] = {"conto": conto["nome"], "conto_id": conto["id"], "attuale": float(attuale),
                      "dopo": float(dopo + rettifica), "atteso": float(atteso) if atteso is not None else None,
                      "rettifica": float(rettifica)}


# ------------------------------------------------------------------ BancaDemo

def _ultima_riga(righe: list[dict]) -> dict | None:
    """La riga più recente, ricavata dalla catena dei saldi (le righe del file non sono in ordine cronologico)."""
    con_saldo = [r for r in righe if r["disponibile"] is not None]
    precedenti = set()
    for i, r in enumerate(con_saldo):
        for j, p in enumerate(con_saldo):
            if i != j and abs(p["disponibile"] + r["importo"] - r["disponibile"]) < Decimal("0.005"):
                precedenti.add(j)
                break
    ultime = [r for k, r in enumerate(con_saldo) if k not in precedenti]
    return ultime[0] if len(ultime) == 1 else None


def piano_bancademo(con: sqlite3.Connection, righe: list[dict], conto_id: int | None) -> dict:
    problemi: list[str] = []
    piano = {"tipo": "bancademo", "righe": len(righe), "operazioni_nuove": [], "operazioni_da_collegare": [], "operazioni_da_togliere": [],
             "strumenti_nuovi": [], "strumenti": [], "movimenti": [], "movimenti_da_togliere": [], "dividendi": [],
             "problemi": problemi, "isin_da_scrivere": []}
    conto = una(con, "SELECT * FROM conti WHERE id = ?", conto_id) if conto_id else None
    if not conto:
        problemi.append("Scegli il conto BancaDemo a cui appartiene l'estratto.")
        piano["saldo"] = None
        return piano
    r0 = una(con, "SELECT MIN(data) AS d FROM movimenti WHERE conto_id = ? AND tipo = 'saldo_iniziale'", conto["id"])
    taglio = r0["d"] if r0 and r0["d"] else None
    if not taglio:
        problemi.append("Il conto non ha un saldo iniziale: non so da quale data importare i movimenti.")
        piano["saldo"] = None
        return piano
    esistenti = {r["riferimento"] for r in tutte(con, "SELECT riferimento FROM movimenti WHERE riferimento <> ''")}
    impronte = {i for i in map(_impronta_bancademo, esistenti) if i and i[2] is not None}
    nuovi = [r for r in righe if r["data"] >= taglio and _chiave_bancademo(r) not in esistenti
             and (r["disponibile"] is None or (r["data"], r["importo"], r["disponibile"]) not in impronte)]
    regole = categorie.leggi_regole(con)
    for r in sorted(nuovi, key=lambda r: (r["data"], r["valuta_il"])):
        tipo = "entrata" if r["importo"] > 0 else "uscita"
        descrizione = r["voce"].capitalize() if r["voce"] else r["movimento"]
        natura = "interessi" if r["importo"] > 0 and _parla_di_interessi(r["voce"], r["movimento"]) else ""
        piano["movimenti"].append({"riferimento": _chiave_bancademo(r), "data": r["data"], "importo": r["importo"],
                                   "tipo": tipo, "descrizione": descrizione, "natura": natura,
                                   "categoria": categorie.per_nuovo(con, tipo, descrizione, natura=natura, regole=regole)})
    if nuovi:
        prima = min(r["data"] for r in nuovi)
        dopo = max(r["data"] for r in nuovi)
        # le rettifiche fatte a mano nello stesso periodo (aggiornamenti di saldo) sono sostituite dai movimenti veri
        piano["movimenti_da_togliere"] = tutte(
            con, """SELECT * FROM movimenti WHERE conto_id = ? AND tipo = 'rettifica' AND riferimento = ''
                    AND data >= ? AND data <= ?""", conto["id"], prima, dopo)
    ultima = _ultima_riga(righe)
    atteso = ultima["disponibile"] if ultima else None
    if atteso is None:
        problemi.append("Non riesco a ricavare il saldo finale dell'estratto: non allineo il saldo alla banca.")
    _collega_movimenti_a_mano(con, piano, conto)
    if atteso is not None:
        # Il saldo della banca è quello dell'ultimo giorno dell'estratto. Se sul conto ci sono movimenti più recenti
        # che il file non ha (scritti a mano, ricorrenti, interessi), allineare annullerebbe quei movimenti con una
        # rettifica sbagliata: meglio non allineare e dirlo (succede con un estratto vecchio).
        fine = max(r["data"] for r in righe)
        esclusi = {m["id"] for m in piano["movimenti_da_collegare"]} | {m["id"] for m in piano.get("movimenti_da_togliere", [])}
        dopo = [m for m in tutte(con, "SELECT id FROM movimenti WHERE conto_id = ? AND substr(data, 1, 10) > ?", conto["id"], fine)
                if m["id"] not in esclusi]
        if dopo:
            quanti = "c'è un movimento più recente" if len(dopo) == 1 else f"ci sono {len(dopo)} movimenti più recenti"
            problemi.append(f"L'estratto arriva al {date.fromisoformat(fine).strftime('%d/%m/%Y')} e sul conto {quanti}: "
                            "il saldo della banca è di quel giorno, quindi non allineo il saldo "
                            "(controllalo con il Controllo col broker o importa un estratto più recente).")
            atteso = None
    _saldo(con, piano, conto, atteso)
    piano["saldo_banca"] = float(atteso) if atteso is not None else None
    return piano


# ------------------------------------------------------------------ scrittura

def applica(con: sqlite3.Connection, piano: dict, cambi: dict[tuple[str, str], Decimal]) -> dict:
    """Scrive il piano nel database. `cambi` = {(valuta, data): tasso} per le operazioni in valuta estera."""
    ora = iso(adesso())
    contatori = {"operazioni": 0, "strumenti": 0, "movimenti": 0, "dividendi": 0, "tolte": 0, "corrette": 0}
    conto_id = (piano.get("saldo") or {}).get("conto_id")
    # il comparto che usa il conto come cassa (versione 27); altrimenti quello predefinito
    r = una(con, "SELECT id FROM comparti WHERE cassa_id = ? ORDER BY id LIMIT 1", conto_id) if conto_id else None
    comparto_id = r["id"] if r else struttura.comparto_predefinito(con)
    for e in piano["isin_da_scrivere"]:
        con.execute("UPDATE strumenti SET isin = ? WHERE id = ? AND isin = ''", (e["isin"], e["strumento_id"]))
    for c in piano["operazioni_da_collegare"]:
        con.execute("UPDATE operazioni SET riferimento = ? WHERE id = ?", (c["riferimento"], c["id"]))
    for c in piano.get("operazioni_da_correggere", []):
        con.execute("""UPDATE operazioni SET riferimento = ?, data = ?, quantita = ?, prezzo = ?, commissioni = ?, valuta = 'EUR',
                              cambio = '1', cambio_manuale = 0 WHERE id = ?""",
                    (c["riferimento"], c["data"], testo_dec(c["quantita"]), testo_dec(c["prezzo"]), testo_dec(c["commissioni"]), c["id"]))
        con.execute("UPDATE movimenti SET data = ?, importo_cent = ? WHERE operazione_id = ?",
                    (c["data"], -in_cent(c["importo"]), c["id"]))
        contatori["corrette"] += 1
    for oid in piano["operazioni_da_togliere"]:
        con.execute("DELETE FROM operazioni WHERE id = ?", (oid,))
        contatori["tolte"] += 1

    def inserisci(strumento_id: int, o: dict, valuta_strumento: str) -> None:
        cambio = cambi.get((valuta_strumento, o["data"]), Decimal(1)) if valuta_strumento != "EUR" else Decimal(1)
        oid = con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, commissioni, cambio,
                                                     cambio_manuale, riferimento, creato_il, comparto_id)
                             VALUES (?, ?, ?, ?, ?, 'EUR', ?, ?, 0, ?, ?, ?)""",
                          (strumento_id, o["tipo"], o["data"], testo_dec(o["quantita"]), testo_dec(o["prezzo"]),
                           testo_dec(o["commissioni"]), testo_dec(cambio), o["riferimento"], ora, comparto_id)).lastrowid
        contatori["operazioni"] += 1
        regolamento = piano.get("regolamenti", {}).get(o["riferimento"])
        if regolamento and conto_id:
            con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                                  operazione_id, natura, comparto_id)
                           VALUES (?, ?, ?, 'investimento', ?, '', ?, ?, 'regolamento', ?)""",
                        (conto_id, o["data"], in_cent(regolamento["importo"]),
                         "Acquisto" if o["tipo"] == "acquisto" else "Vendita", ora, oid, comparto_id))

    for s in piano["strumenti_nuovi"]:
        esiste = una(con, "SELECT id FROM strumenti WHERE isin = ? AND isin <> ''", s["isin"]) if s["isin"] else None
        if esiste:
            sid = esiste["id"]
        else:
            sid = con.execute(
                """INSERT INTO strumenti (classe, nome, sigla, isin, simbolo, fonte, borsa, valuta, quotazione, creato_il, ruolo)
                   VALUES (?, ?, ?, ?, '', 'manuale', '', 'EUR', 'unita', ?, '')""",
                (s["classe"], s["nome"], s["sigla"], s["isin"], ora)).lastrowid
            contatori["strumenti"] += 1
        for o in s["operazioni"]:
            inserisci(sid, o, "EUR")
    for o in piano["operazioni_nuove"]:
        inserisci(o["strumento_id"], o, o["valuta_strumento"])

    for m in piano.get("movimenti_da_togliere", []):
        con.execute("DELETE FROM movimenti WHERE id = ?", (m["id"],))
    for m in piano.get("movimenti_da_collegare", []):
        con.execute("UPDATE movimenti SET riferimento = ? WHERE id = ? AND riferimento = ''", (m["riferimento"], m["id"]))
        if "importo_banca" in m:              # interessi scritti con l'importo stimato: si prendono quelli della banca
            con.execute("UPDATE movimenti SET importo_cent = ?, data = ? WHERE id = ?",
                        (in_cent(m["importo_banca"]), m["data_banca"], m["id"]))
    for d in piano["dividendi"]:
        con.execute("""INSERT INTO dividendi (strumento_id, data, importo_cent, nota, creato_il, riferimento, comparto_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?)""",
                    (d["strumento_id"], d["data"], in_cent(d["importo"]), "Da estratto conto", ora, d["riferimento"], comparto_id))
        contatori["dividendi"] += 1
    for m in piano["movimenti"]:
        natura = m.get("natura", "")
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, riferimento,
                                              natura, comparto_id)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (conto_id, m["data"], in_cent(m["importo"]), m["tipo"], m["descrizione"], m["categoria"], ora, m["riferimento"],
                     natura, comparto_id if natura == "dividendo" else None))
        contatori["movimenti"] += 1
    if conto_id and piano.get("rettifica"):
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, riferimento)
                       VALUES (?, ?, ?, 'rettifica', 'Allineamento al saldo della banca', '', ?, '')""",
                    (conto_id, adesso().date().isoformat(), in_cent(piano["rettifica"]), ora))
        contatori["movimenti"] += 1
    if conto_id:
        con.execute("UPDATE conti SET saldo_aggiornato_il = ? WHERE id = ?", (ora, conto_id))
    return contatori


def piano_da_contenuto(con: sqlite3.Connection, grezzo: bytes, conto_id: int | None = None,
                       saldo_reale: Decimal | None = None) -> dict:
    """Riconosce il file e costruisce il piano; senza conto scelto usa quello col nome della banca."""
    tipo = riconosci(grezzo)
    conti = tutte(con, "SELECT id, nome FROM conti ORDER BY id")
    parola = "broker" if tipo == "tr" else "bancademo"
    suggerito = next((c["id"] for c in conti if parola in c["nome"].lower()), None)
    scelto = conto_id if conto_id is not None else suggerito
    if tipo == "tr":
        piano = piano_tr(con, leggi_tr(grezzo), scelto, saldo_reale)
    else:
        piano = piano_bancademo(con, leggi_bancademo(grezzo), scelto)
    piano["conto_suggerito"] = suggerito
    piano["conto_id"] = scelto
    return piano


def descrivi(piano: dict) -> dict:
    """La parte del piano che si mostra nell'anteprima (numeri semplici, senza oggetti Decimal)."""
    def num(v):
        return float(v) if isinstance(v, Decimal) else v
    return {
        "tipo": piano["tipo"], "righe": piano["righe"], "problemi": piano["problemi"],
        "operazioni_nuove": len(piano["operazioni_nuove"]) + sum(len(s["operazioni"]) for s in piano["strumenti_nuovi"]),
        "operazioni_collegate": len(piano["operazioni_da_collegare"]),
        "operazioni_corrette": [{"nome": c["nome"], "data": c["data"], "quantita_prima": num(c["quantita_prima"]),
                                 "quantita": num(c["quantita"]), "importo_prima": num(c["importo_prima"]), "importo": num(c["importo"])}
                                for c in piano.get("operazioni_da_correggere", [])],
        "operazioni_sostituite": len(piano["operazioni_da_togliere"]),
        "strumenti": piano["strumenti"],
        "strumenti_nuovi": [{"nome": s["nome"], "chiuso": s["chiuso"]} for s in piano["strumenti_nuovi"]],
        "movimenti": [{"data": m["data"], "importo": num(m["importo"]), "descrizione": m["descrizione"],
                       "categoria": m.get("categoria", "")} for m in piano["movimenti"]],
        "movimenti_collegati": [{"data": m["data"], "importo": num(m["importo"]), "descrizione": m["descrizione"],
                                 "importo_banca": num(m["importo_banca"]) if "importo_banca" in m else None}
                                for m in piano.get("movimenti_da_collegare", [])],
        "movimenti_sostituiti": [{"data": m["data"], "importo": m["importo_cent"] / 100, "descrizione": m["descrizione"]}
                                 for m in piano.get("movimenti_da_togliere", [])],
        "dividendi": [{"nome": d["nome"], "data": d["data"], "importo": num(d["importo"])} for d in piano["dividendi"]],
        "saldo": piano["saldo"], "saldo_banca": piano.get("saldo_banca"),
    }
