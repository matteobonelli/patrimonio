"""Motore contabile: ricostruzione cronologica di posizioni, casse e flussi, e valorizzazione giornaliera.

Tutto si ricava dai movimenti registrati (operazioni, movimenti dei conti, dividendi), giorno per giorno:
- le posizioni sono separate per strumento e comparto, col costo medio ponderato; una vendita riduce il costo
  residuo in proporzione; un trasferimento di titoli porta con sé il costo (continuità contabile);
- per le obbligazioni il costo «secco» (controvalore + commissioni + imposte) e il costo del rateo pagato
  sono tenuti separati, così la plusvalenza si può calcolare a corso secco o tel quel;
- i flussi di un perimetro sono i movimenti che ne attraversano il confine (vedi `_flusso_movimento`).

Le quotazioni vengono solo dall'archivio (chiusure, prezzi manuali, ultimi prezzi, cambi BCE): qui non si
scarica nulla. Ogni valore porta uno stato: «disponibile», «stimato» (prezzo vecchio o preso da un'operazione)
o «mancante» (nessun prezzo: lo strumento non è contato).
"""
from __future__ import annotations

import bisect
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal

from app.db import tutte
from app.portafoglio.calcoli import fattore
from app.util import D, UNO, ZERO, oggi as oggi_roma

from . import obbligazioni
from .classi import predefinita
from .struttura import Perimetro

EPS = Decimal("0.000001")
TOLLERANZA_TITOLI = 7
TOLLERANZA_CRIPTO = 3
TOLLERANZA_MANUALI = 45
TOLLERANZA_CAMBI = 7
REDDITI = ("dividendo", "cedola", "interessi")
COSTI = ("commissione", "imposta")
ATTRIBUITI = ("regolamento", "rimborso") + REDDITI + COSTI


@dataclass
class Posizione:
    strumento_id: int
    comparto_id: int
    quantita: Decimal = ZERO
    costo_eur: Decimal = ZERO             # costo residuo a corso secco, commissioni e imposte comprese
    costo_rateo_eur: Decimal = ZERO       # rateo pagato negli acquisti, ancora da recuperare
    realizzato_eur: Decimal = ZERO        # plusvalenze/minusvalenze delle vendite (corso secco)
    realizzato_rateo_eur: Decimal = ZERO  # rateo incassato nelle vendite meno il rateo pagato per quelle quantità
    primo_acquisto: str | None = None


@dataclass
class Giorno:
    data: date
    valore: Decimal = ZERO
    liquidita: Decimal = ZERO
    ratei: Decimal = ZERO
    flusso: Decimal = ZERO                # capitale entrato (+) o uscito (−) dal perimetro in questo giorno
    redditi: Decimal = ZERO               # dividendi, cedole e interessi maturati nel perimetro
    imposte: Decimal = ZERO               # imposte attribuite al perimetro (positive = pagate)
    per_classe: dict[str, Decimal] = field(default_factory=dict)
    stato: str = "disponibile"            # disponibile, stimato, mancante
    mancanti: list[int] = field(default_factory=list)
    stimati: list[int] = field(default_factory=list)


def _ordine(o: dict) -> tuple:
    peso = {"acquisto": 0, "trasferimento": 1}.get(o["tipo"], 2)
    return (o["data"], peso, o["id"])


class _Serie:
    """Valori datati in ordine, con ricerca dell'ultimo valore fino a un giorno."""

    def __init__(self) -> None:
        self.date: list[str] = []
        self.valori: list[Decimal] = []

    def aggiungi(self, giorno: str, valore) -> None:
        self.date.append(giorno)
        self.valori.append(D(valore))

    def ordina(self) -> None:
        coppie = sorted(zip(self.date, self.valori))
        self.date = [c[0] for c in coppie]
        self.valori = [c[1] for c in coppie]

    def fino_a(self, giorno: str) -> tuple[str, Decimal] | None:
        i = bisect.bisect_right(self.date, giorno)
        return (self.date[i - 1], self.valori[i - 1]) if i else None

    def primo(self) -> tuple[str, Decimal] | None:
        return (self.date[0], self.valori[0]) if self.date else None


class Archivio:
    """Tutti i dati necessari ai calcoli, letti una volta dal database."""

    def __init__(self, con: sqlite3.Connection, oggi: date | None = None) -> None:
        self.oggi = oggi or oggi_roma()
        self.strumenti = {s["id"]: s for s in tutte(con, "SELECT * FROM strumenti WHERE candidato = 0")}
        self.conti = {c["id"]: c for c in tutte(con, "SELECT * FROM conti")}
        self.comparti = {c["id"]: c for c in tutte(con, "SELECT * FROM comparti")}
        self.legami = {(r["comparto_id"], r["conto_id"]) for r in tutte(con, "SELECT * FROM comparti_casse")}
        self.operazioni = sorted((o for o in tutte(con, "SELECT * FROM operazioni") if o["strumento_id"] in self.strumenti),
                                 key=_ordine)
        primo_comparto = min(self.comparti) if self.comparti else 0
        for o in self.operazioni:
            o["comparto_id"] = o.get("comparto_id") or primo_comparto
        self.op_per_id = {o["id"]: o for o in self.operazioni}
        # Un movimento con data futura (per esempio la data valuta della banca) conta nel saldo di oggi, come nelle
        # altre schermate: `giorno` è la data in cui entra nei calcoli.
        oggi_iso = self.oggi.isoformat()
        self.movimenti = sorted(tutte(con, "SELECT * FROM movimenti"), key=lambda m: (min(m["data"], oggi_iso), m["id"]))
        for m in self.movimenti:
            m["giorno"] = min(m["data"], oggi_iso)
        self.con_regolamento = {m["operazione_id"] for m in self.movimenti if m["operazione_id"]}
        per_gruppo: dict[str, list[dict]] = {}
        for m in self.movimenti:
            if m["gruppo"]:
                per_gruppo.setdefault(m["gruppo"], []).append(m)
        self.controparte = {}
        for gruppo, lati in per_gruppo.items():
            for m in lati:
                altri = [x["conto_id"] for x in lati if x["id"] != m["id"]]
                self.controparte[m["id"]] = altri[0] if altri else None
        rif_movimenti = {m["riferimento"] for m in self.movimenti if m["riferimento"]}
        self.dividendi = [d for d in tutte(con, "SELECT * FROM dividendi ORDER BY data, id") if d["strumento_id"] in self.strumenti]
        for d in self.dividendi:
            d["in_cassa"] = bool(d["riferimento"]) and ("div-" + d["riferimento"]) in rif_movimenti
            d["comparto_id"] = d.get("comparto_id") or primo_comparto
        self.chiusure: dict[int, _Serie] = {}
        for r in tutte(con, "SELECT strumento_id, data, prezzo FROM chiusure"):
            self.chiusure.setdefault(r["strumento_id"], _Serie()).aggiungi(r["data"], r["prezzo"])
        self.manuali: dict[int, _Serie] = {}
        for r in tutte(con, "SELECT strumento_id, data, prezzo FROM prezzi_manuali"):
            self.manuali.setdefault(r["strumento_id"], _Serie()).aggiungi(r["data"], r["prezzo"])
        self.da_operazioni: dict[int, _Serie] = {}
        for o in self.operazioni:
            if o["tipo"] != "trasferimento" and D(o["prezzo"]) > 0:
                # prezzo nella valuta dello strumento (un'operazione pagata in euro su un titolo in dollari si riconverte)
                stessa = o["valuta"] == self.strumenti[o["strumento_id"]]["valuta"]
                prezzo = D(o["prezzo"]) if stessa else D(o["prezzo"]) * D(o["cambio"] or "1")
                self.da_operazioni.setdefault(o["strumento_id"], _Serie()).aggiungi(o["data"], prezzo)
        self.cambi: dict[str, _Serie] = {}
        for r in tutte(con, "SELECT valuta, data, tasso FROM cambi"):
            self.cambi.setdefault(r["valuta"], _Serie()).aggiungi(r["data"], r["tasso"])
        for gruppo in (self.chiusure, self.manuali, self.da_operazioni, self.cambi):
            for serie in gruppo.values():
                serie.ordina()
        self.attuali = {r["strumento_id"]: r for r in tutte(con, "SELECT * FROM prezzi_attuali WHERE prezzo IS NOT NULL")}
        self.cambi_attuali = {r["valuta"]: D(r["tasso"]) for r in tutte(con, "SELECT valuta, tasso FROM cambi_attuali")}
        self.classi: dict[int, dict[str, Decimal]] = {}
        for r in tutte(con, "SELECT * FROM strumenti_classi"):
            self.classi.setdefault(r["strumento_id"], {})[r["classe"]] = D(r["pct"]) / 100
        for sid, s in self.strumenti.items():
            if not self.classi.get(sid):
                self.classi[sid] = {predefinita(s): UNO}
        self.anomalie: list[dict] = []

    # ---------- inizio della storia
    def primo_giorno(self) -> date | None:
        date_ = [o["data"] for o in self.operazioni] + [m["giorno"] for m in self.movimenti]
        return date.fromisoformat(min(date_)) if date_ else None

    # ---------- quotazioni
    def prezzo(self, sid: int, giorno: date, *, ultime_chiusure: bool = False) -> tuple[Decimal | None, str, str]:
        """(prezzo nella valuta dello strumento, stato, provenienza) al `giorno`."""
        s = self.strumenti[sid]
        g = giorno.isoformat()
        if giorno >= self.oggi and not ultime_chiusure and sid in self.attuali:
            return D(self.attuali[sid]["prezzo"]), "disponibile", "ultimo prezzo"
        tolleranza = TOLLERANZA_CRIPTO if s["classe"] == "cripto" else TOLLERANZA_TITOLI
        candidati = []
        c = self.chiusure.get(sid)
        trovato = c.fino_a(g) if c else None
        if trovato:
            candidati.append((trovato[0], trovato[1], tolleranza, "chiusura"))
        m = self.manuali.get(sid)
        trovato = m.fino_a(g) if m else None
        if trovato:
            candidati.append((trovato[0], trovato[1], TOLLERANZA_MANUALI, "prezzo manuale"))
        o = self.da_operazioni.get(sid)
        trovato = o.fino_a(g) if o else None
        if candidati:
            quando, valore, toll, fonte = max(candidati, key=lambda x: x[0])
            vecchio = (giorno - date.fromisoformat(quando)).days > toll
            if not vecchio:
                return valore, "disponibile", fonte
            if trovato and trovato[0] > quando:
                return trovato[1], "stimato", "prezzo dell'ultima operazione"
            return valore, "stimato", fonte
        if trovato:
            return trovato[1], "stimato", "prezzo dell'ultima operazione"
        if sid in self.attuali:
            return D(self.attuali[sid]["prezzo"]), "stimato", "ultimo prezzo (successivo)"
        return None, "mancante", ""

    def cambio(self, valuta: str, giorno: date) -> tuple[Decimal | None, str]:
        if valuta == "EUR":
            return UNO, "disponibile"
        if giorno >= self.oggi and valuta in self.cambi_attuali:
            return self.cambi_attuali[valuta], "disponibile"
        c = self.cambi.get(valuta)
        trovato = c.fino_a(giorno.isoformat()) if c else None
        if trovato:
            vecchio = (giorno - date.fromisoformat(trovato[0])).days > TOLLERANZA_CAMBI
            return trovato[1], "stimato" if vecchio else "disponibile"
        if valuta in self.cambi_attuali:
            return self.cambi_attuali[valuta], "stimato"
        return None, "mancante"

    # ---------- importi di un'operazione in euro
    def _in_eur(self, o: dict, importo: Decimal) -> Decimal:
        s = self.strumenti[o["strumento_id"]]
        return importo / D(o["cambio"] or "1") if o["valuta"] == s["valuta"] else importo

    def parti_eur(self, o: dict) -> dict[str, Decimal]:
        s = self.strumenti[o["strumento_id"]]
        lordo = D(o["quantita"]) * D(o["prezzo"]) * fattore(s)
        return {"controvalore": self._in_eur(o, lordo), "rateo": self._in_eur(o, D(o.get("rateo") or "0")),
                "commissioni": self._in_eur(o, D(o["commissioni"] or "0")), "imposte": self._in_eur(o, D(o.get("imposte") or "0"))}

    def totale_eur(self, o: dict) -> Decimal:
        """Acquisto: controvalore + rateo + commissioni + imposte. Vendita: controvalore + rateo − commissioni − imposte."""
        p = self.parti_eur(o)
        if o["tipo"] == "acquisto":
            return p["controvalore"] + p["rateo"] + p["commissioni"] + p["imposte"]
        return p["controvalore"] + p["rateo"] - p["commissioni"] - p["imposte"]

    # ---------- libro delle posizioni
    def applica(self, libro: dict[tuple[int, int], Posizione], o: dict) -> None:
        sid, cid = o["strumento_id"], o["comparto_id"]
        pos = libro.setdefault((sid, cid), Posizione(sid, cid))
        q = D(o["quantita"])
        if o["tipo"] == "acquisto":
            p = self.parti_eur(o)
            pos.quantita += q
            pos.costo_eur += p["controvalore"] + p["commissioni"] + p["imposte"]
            pos.costo_rateo_eur += p["rateo"]
            pos.primo_acquisto = pos.primo_acquisto or o["data"]
            return
        if q > pos.quantita + EPS:
            self.anomalie.append({"tipo": "vendita_eccessiva", "operazione_id": o["id"], "strumento_id": sid, "comparto_id": cid,
                                  "data": o["data"], "quantita": q, "posseduta": pos.quantita})
            q = pos.quantita
        if pos.quantita <= 0:
            return
        quota = min(UNO, q / pos.quantita)
        costo, costo_rateo = pos.costo_eur * quota, pos.costo_rateo_eur * quota
        if o["tipo"] == "trasferimento":
            dest = libro.setdefault((sid, o["comparto_dest_id"] or cid), Posizione(sid, o["comparto_dest_id"] or cid))
            dest.quantita += q
            dest.costo_eur += costo
            dest.costo_rateo_eur += costo_rateo
            dest.primo_acquisto = min(filter(None, [dest.primo_acquisto, pos.primo_acquisto, o["data"]]))
        else:
            p = self.parti_eur(o)
            pos.realizzato_eur += p["controvalore"] - p["commissioni"] - p["imposte"] - costo
            pos.realizzato_rateo_eur += p["rateo"] - costo_rateo
        pos.quantita -= q
        pos.costo_eur -= costo
        pos.costo_rateo_eur -= costo_rateo
        if pos.quantita <= EPS:
            pos.quantita = pos.costo_eur = pos.costo_rateo_eur = ZERO

    def libro(self, fino_a: date | None = None) -> dict[tuple[int, int], Posizione]:
        libro: dict[tuple[int, int], Posizione] = {}
        self.anomalie = []
        for o in self.operazioni:
            if fino_a and o["data"] > fino_a.isoformat():
                break
            self.applica(libro, o)
        return libro

    # ---------- flussi
    def _attribuzione(self, m: dict) -> int | None:
        if m["operazione_id"] and m["operazione_id"] in self.op_per_id:
            return self.op_per_id[m["operazione_id"]]["comparto_id"]
        return m.get("comparto_id")

    def natura(self, m: dict) -> str:
        if m["operazione_id"] or m["tipo"] == "investimento":
            return "regolamento"
        if m.get("natura"):
            return m["natura"]
        return {"entrata": "versamento", "uscita": "prelievo", "saldo_iniziale": "saldo_iniziale",
                "rettifica": "rettifica", "trasferimento": "trasferimento"}.get(m["tipo"], "versamento")

    def flusso_movimento(self, m: dict, p: Perimetro) -> Decimal:
        """Quanto capitale porta dentro (+) o fuori (−) dal perimetro questo movimento di cassa.

        Movimenti attribuiti a un comparto (regolamenti, redditi, costi): se cassa e comparto sono entrambi nel
        perimetro il movimento è interno; se solo la cassa, è denaro che entra da fuori (+importo); se solo il
        comparto, è denaro che esce verso una cassa esterna (−importo). Senza comparto vale la cassa.
        Trasferimenti: interni se anche l'altro conto è nel perimetro. Il resto (versamenti, prelievi, saldi
        iniziali, rettifiche): flusso se la cassa è nel perimetro."""
        importo = Decimal(m["importo_cent"]) / 100
        in_cassa = m["conto_id"] in p.casse
        natura = self.natura(m)
        if natura in ATTRIBUITI:
            comparto = self._attribuzione(m)
            in_comparto = (comparto in p.comparti) if comparto else in_cassa
            if in_cassa == in_comparto:
                return ZERO
            return importo if in_cassa else -importo
        if natura == "trasferimento":
            altro = self.controparte.get(m["id"])
            if in_cassa and altro in p.casse:
                return ZERO
        return importo if in_cassa else ZERO

    # ---------- valorizzazione
    def valore_posizione(self, pos: Posizione, giorno: date, *, telquel: bool, ultime_chiusure: bool = False) -> dict:
        s = self.strumenti[pos.strumento_id]
        prezzo, stato_p, fonte = self.prezzo(pos.strumento_id, giorno, ultime_chiusure=ultime_chiusure)
        cambio, stato_c = self.cambio(s["valuta"], giorno)
        f = fattore(s)
        if prezzo is None or cambio is None:
            return {"valore": None, "rateo": ZERO, "stato": "mancante", "prezzo": prezzo, "fonte": fonte, "cambio": cambio,
                    "rateo_stato": "non_applicabile"}
        valore = pos.quantita * prezzo * f / cambio
        rateo, rateo_stato = ZERO, "non_applicabile"
        if obbligazioni.e_obbligazione(s):
            r = obbligazioni.rateo(s, pos.quantita, giorno, f)
            if r is None:
                rateo_stato = "non_determinabile"
            else:
                rateo, rateo_stato = r / cambio, "calcolato"
        stato = "stimato" if "stimato" in (stato_p, stato_c) else "disponibile"
        return {"valore": valore + (rateo if telquel else ZERO), "secco": valore, "rateo": rateo, "stato": stato,
                "prezzo": prezzo, "fonte": fonte, "cambio": cambio, "rateo_stato": rateo_stato}

    def serie(self, p: Perimetro, dal: date | None = None, al: date | None = None, *, telquel: bool = True) -> list[Giorno]:
        """Un punto al giorno, dal primo movimento (o `dal`) fino ad `al` (predefinito oggi)."""
        primo = self.primo_giorno()
        al = al or self.oggi
        if primo is None or al < primo:
            return []
        inizio = max(primo, dal) if dal else primo
        libro: dict[tuple[int, int], Posizione] = {}
        self.anomalie = []
        saldi: dict[int, Decimal] = {}
        ops, movs, divs = self.operazioni, self.movimenti, self.dividendi
        io = im = idv = 0
        risultato: list[Giorno] = []
        giorno = primo
        while giorno <= al:
            g = giorno.isoformat()
            punto = Giorno(giorno)
            while io < len(ops) and ops[io]["data"] <= g:
                o = ops[io]
                io += 1
                if o["tipo"] == "trasferimento":
                    da_dentro = o["comparto_id"] in p.comparti
                    a_dentro = (o["comparto_dest_id"] or o["comparto_id"]) in p.comparti
                    if da_dentro != a_dentro:
                        pos = libro.get((o["strumento_id"], o["comparto_id"]))
                        if pos and pos.quantita > 0:
                            parziale = Posizione(o["strumento_id"], o["comparto_id"], min(D(o["quantita"]), pos.quantita))
                            v = self.valore_posizione(parziale, giorno, telquel=telquel)["valore"] or ZERO
                            punto.flusso += v if a_dentro else -v
                elif o["comparto_id"] in p.comparti:
                    if o["id"] not in self.con_regolamento:
                        totale = self.totale_eur(o)
                        punto.flusso += totale if o["tipo"] == "acquisto" else -totale
                    punto.imposte += self.parti_eur(o)["imposte"]
                self.applica(libro, o)
            while im < len(movs) and movs[im]["giorno"] <= g:
                m = movs[im]
                im += 1
                saldi[m["conto_id"]] = saldi.get(m["conto_id"], ZERO) + Decimal(m["importo_cent"]) / 100
                punto.flusso += self.flusso_movimento(m, p)
                natura = self.natura(m)
                comparto = self._attribuzione(m)
                dentro = (comparto in p.comparti) if comparto else (m["conto_id"] in p.casse)
                if dentro and natura in REDDITI:
                    punto.redditi += Decimal(m["importo_cent"]) / 100
                if dentro and natura == "imposta":
                    punto.imposte -= Decimal(m["importo_cent"]) / 100
            while idv < len(divs) and divs[idv]["data"] <= g:
                d = divs[idv]
                idv += 1
                if d["in_cassa"] or d["comparto_id"] not in p.comparti:
                    continue
                importo = Decimal(d["importo_cent"]) / 100
                punto.redditi += importo
                punto.flusso -= importo                  # incassato su una cassa che qui non c'è: esce dal perimetro
            if giorno < inizio:
                giorno += timedelta(days=1)
                continue
            for (sid, cid), pos in libro.items():
                if cid not in p.comparti or pos.quantita <= 0:
                    continue
                v = self.valore_posizione(pos, giorno, telquel=telquel)
                if v["valore"] is None:
                    punto.mancanti.append(sid)
                    continue
                if v["stato"] == "stimato":
                    punto.stimati.append(sid)
                punto.valore += v["valore"]
                punto.ratei += v["rateo"]
                for classe, quota in self.classi[sid].items():
                    punto.per_classe[classe] = punto.per_classe.get(classe, ZERO) + v["valore"] * quota
            liquidita = sum((saldi.get(k, ZERO) for k in p.casse), ZERO)
            punto.liquidita = liquidita
            punto.valore += liquidita
            if liquidita:
                punto.per_classe["liquidita"] = punto.per_classe.get("liquidita", ZERO) + liquidita
            punto.stato = "mancante" if punto.mancanti else "stimato" if punto.stimati else "disponibile"
            risultato.append(punto)
            giorno += timedelta(days=1)
        return risultato

    def saldi_al(self, giorno: date) -> dict[int, Decimal]:
        saldi: dict[int, Decimal] = {k: ZERO for k in self.conti}
        for m in self.movimenti:
            if m["giorno"] > giorno.isoformat():
                break
            saldi[m["conto_id"]] = saldi.get(m["conto_id"], ZERO) + Decimal(m["importo_cent"]) / 100
        return saldi
