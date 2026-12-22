"""Categorie dei movimenti (spesa, trasporti, stipendio...) e regole per darle da sole.

Una regola dice: «se la descrizione contiene questo testo, la categoria è questa». Le regole si provano nell'ordine
in cui sono scritte e vince la prima che va bene. Riempiono solo una categoria vuota: quella scritta a mano non si tocca.
Le regole stanno nelle impostazioni (chiave `categorie_regole`, testo JSON): nessuna migrazione dei dati.

La categoria riguarda solo entrate e uscite «libere» (versamenti e prelievi): non i trasferimenti fra conti, gli
acquisti e le vendite, le rettifiche, i saldi iniziali, gli interessi, i dividendi e le imposte, che hanno già un nome.
"""
from __future__ import annotations

import json
import re
import sqlite3
from decimal import Decimal

from app.db import tutte, una
from app.util import ErroreDati

CHIAVE = "categorie_regole"
MASSIMO_REGOLE = 200
LUNGHEZZA = 60
NATURE_LIBERE = ("", "versamento", "prelievo")
SENZA = "Senza categoria"
NOMI_REDDITI_COSTI = {"interessi": "Interessi", "dividendo": "Dividendi", "cedola": "Cedole", "imposta": "Imposte",
                      "commissione": "Commissioni"}
# solo suggerimenti per l'elenco a tendina: le categorie sono quelle che l'utente scrive
SUGGERITE = ("Spesa", "Ristoranti e bar", "Cibo a domicilio", "Trasporti", "Casa e bollette", "Telefono e internet",
             "Abbonamenti", "Svago", "Salute", "Regali", "Stipendio", "Altro")


def normalizza(testo: str | None) -> str:
    """Minuscole e spazi ridotti a uno: «Pastofast a1b2c3d4   bologna» → «pastofast a1b2c3d4 bologna»."""
    return re.sub(r"\s+", " ", (testo or "").strip().lower())


def leggi_regole(con: sqlite3.Connection) -> list[dict]:
    r = una(con, "SELECT valore FROM impostazioni WHERE chiave = ?", CHIAVE)
    if not r or not r["valore"]:
        return []
    try:
        dati = json.loads(r["valore"])
    except ValueError:
        return []
    return [{"contiene": str(x.get("contiene", "")), "categoria": str(x.get("categoria", ""))}
            for x in dati if isinstance(x, dict) and x.get("contiene") and x.get("categoria")]


def controlla_regole(regole) -> list[dict]:
    if not isinstance(regole, list):
        raise ErroreDati("Le regole devono essere un elenco")
    if len(regole) > MASSIMO_REGOLE:
        raise ErroreDati(f"Al massimo {MASSIMO_REGOLE} regole")
    pulite, viste = [], set()
    for i, x in enumerate(regole, 1):
        x = x if isinstance(x, dict) else {}
        contiene = re.sub(r"\s+", " ", str(x.get("contiene") or "").strip())
        categoria = re.sub(r"\s+", " ", str(x.get("categoria") or "").strip())
        if not contiene and not categoria:
            continue                                   # riga lasciata vuota: si ignora
        if not contiene:
            raise ErroreDati(f"Regola {i}: scrivi il testo da cercare nella descrizione")
        if not categoria:
            raise ErroreDati(f"Regola {i}: scrivi la categoria")
        if len(contiene) > LUNGHEZZA or len(categoria) > LUNGHEZZA:
            raise ErroreDati(f"Regola {i}: al massimo {LUNGHEZZA} caratteri")
        if normalizza(contiene) in viste:
            raise ErroreDati(f"Regola {i}: «{contiene}» c'è già in una regola prima")
        viste.add(normalizza(contiene))
        pulite.append({"contiene": contiene, "categoria": categoria})
    return pulite


def salva_regole(con: sqlite3.Connection, regole) -> list[dict]:
    pulite = controlla_regole(regole)
    con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                   ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""",
                (CHIAVE, json.dumps(pulite, ensure_ascii=False)))
    return pulite


def categoria_per(regole: list[dict], descrizione: str | None) -> str:
    """La categoria della prima regola il cui testo compare nella descrizione; '' se nessuna."""
    testo = normalizza(descrizione)
    if not testo:
        return ""
    for r in regole:
        if normalizza(r["contiene"]) in testo:
            return r["categoria"]
    return ""


def libero(tipo: str, natura: str | None = "", operazione_id=None, gruppo=None) -> bool:
    """Se un movimento può avere una categoria: entrata o uscita libera, non legata a operazioni o trasferimenti."""
    return tipo in ("entrata", "uscita") and (natura or "") in NATURE_LIBERE and not operazione_id and not gruppo


def per_nuovo(con: sqlite3.Connection, tipo: str, descrizione: str, categoria: str = "", natura: str = "",
              regole: list[dict] | None = None) -> str:
    """La categoria da salvare su un movimento nuovo: quella scritta, altrimenti quella delle regole."""
    if categoria or not libero(tipo, natura):
        return categoria
    return categoria_per(leggi_regole(con) if regole is None else regole, descrizione)


def da_applicare(con: sqlite3.Connection, regole: list[dict] | None = None) -> list[dict]:
    """I movimenti già salvati, senza categoria, a cui le regole ne darebbero una."""
    regole = leggi_regole(con) if regole is None else regole
    if not regole:
        return []
    righe = tutte(con, """SELECT m.id, m.data, m.importo_cent, m.tipo, m.natura, m.descrizione, c.nome AS conto
                          FROM movimenti m JOIN conti c ON c.id = m.conto_id
                          WHERE m.categoria = '' AND m.tipo IN ('entrata', 'uscita') AND m.operazione_id IS NULL
                            AND (m.gruppo IS NULL OR m.gruppo = '') ORDER BY m.data DESC, m.id DESC""")
    esito = []
    for m in righe:
        if (m["natura"] or "") not in NATURE_LIBERE:
            continue
        categoria = categoria_per(regole, m["descrizione"])
        if categoria:
            esito.append({"id": m["id"], "data": m["data"][:10], "conto": m["conto"], "descrizione": m["descrizione"],
                          "importo": m["importo_cent"] / 100, "categoria": categoria})
    return esito


def applica(con: sqlite3.Connection) -> int:
    """Dà la categoria delle regole ai movimenti che non ne hanno. Restituisce quanti ne ha cambiati."""
    elenco = da_applicare(con)
    for m in elenco:
        con.execute("UPDATE movimenti SET categoria = ? WHERE id = ? AND categoria = ''", (m["categoria"], m["id"]))
    return len(elenco)


_SENZA_SQL = """SELECT m.id, m.data, m.importo_cent, m.natura, m.descrizione FROM movimenti m
                WHERE m.categoria = '' AND m.tipo IN ('entrata', 'uscita') AND m.operazione_id IS NULL
                  AND (m.gruppo IS NULL OR m.gruppo = '')"""


def senza_categoria(con: sqlite3.Connection, dal: str | None = None, al: str | None = None) -> list[dict]:
    """Le entrate e uscite libere senza categoria (di tutti i conti), facoltativamente fra due giorni compresi."""
    righe = tutte(con, _SENZA_SQL + " ORDER BY m.data, m.id")
    return [m for m in righe if (m["natura"] or "") in NATURE_LIBERE
            and (dal is None or m["data"][:10] >= dal) and (al is None or m["data"][:10] <= al)]


# prefissi dei circuiti di pagamento davanti al nome del negozio («SumUp *Bar Rossi»)
_CIRCUITI = re.compile(r"^(sumup|sq|zettle|paypal|izettle|nexi|satispay)\s*\*\s*", re.I)
# descrizioni fatte solo di queste parole non dicono chi è dall'altra parte: niente suggerimento
_GENERICHE = {"bonifico", "bonifici", "eseguito", "ricevuto", "in", "entrata", "uscita", "pagamento", "pagamenti",
              "addebito", "accredito", "prelievo", "prelevamento", "giroconto", "sepa", "sct", "istantaneo", "carta",
              "disposizione", "a", "da", "di", "favore", "vostro", "vs", "ricarica", "trasferimento", "pos", "atm"}


def chiave_descrizione(descrizione: str | None) -> str:
    """Il pezzo della descrizione che dice chi è dall'altra parte, per proporre una regola.
    «Sumup  *bianchi anna» → «bianchi anna»; «Negozi riuniti spa- la    torino   it» → «negozi riuniti spa- la» (negli
    estratti della carta città e Paese stanno dopo più spazi); «pastofast a1b2c3d4 bologna» → «pastofast» (da un codice con
    numeri dopo la prima parola in poi la descrizione cambia a ogni pagamento). La chiave compare sempre così com'è nella
    descrizione, perché la regola che ne nasce la trovi. '' se resta solo una descrizione generica."""
    testo = _CIRCUITI.sub("", (descrizione or "").strip())
    testo = re.split(r"\s{2,}", testo)[0] if testo else ""
    parole = normalizza(testo).split(" ")
    while parole and parole[0] in _GENERICHE:
        parole = parole[1:]                            # «bonifico a favore di mario rossi» → «mario rossi»
    tenute = []
    for i, p in enumerate(parole):
        if i and re.search(r"\d", p):
            break                                      # da un codice in poi la descrizione cambia ogni volta
        tenute.append(p)
    chiave = " ".join(p for p in tenute if p)[:LUNGHEZZA].strip()
    if not chiave or chiave not in normalizza(descrizione):
        return ""
    return chiave


def suggerimenti(con: sqlite3.Connection, regole: list[dict] | None = None) -> list[dict]:
    """Testi da cui fare una regola: le descrizioni dei movimenti senza categoria, raggruppate per chiave_descrizione,
    escluse quelle che una regola già prende (stanno in `da_applicare`). Prima quelle che si ripetono di più."""
    regole = leggi_regole(con) if regole is None else regole
    gruppi: dict[str, dict] = {}
    for m in senza_categoria(con):
        if categoria_per(regole, m["descrizione"]):
            continue
        chiave = chiave_descrizione(m["descrizione"])
        if not chiave:
            continue
        g = gruppi.setdefault(chiave, {"contiene": chiave, "quanti": 0, "importo": 0, "ultimo": "", "esempio": m["descrizione"]})
        g["quanti"] += 1
        g["importo"] += m["importo_cent"]
        g["ultimo"] = max(g["ultimo"], m["data"][:10])
    elenco = sorted(gruppi.values(), key=lambda g: (-g["quanti"], g["importo"]))
    for g in elenco:
        g["importo"] = g["importo"] / 100
    return elenco


def categorie_usate(con: sqlite3.Connection) -> list[str]:
    usate = {r["categoria"] for r in tutte(con, "SELECT DISTINCT categoria FROM movimenti WHERE categoria <> ''")}
    usate |= {r["categoria"] for r in leggi_regole(con)}
    return sorted(usate | set(SUGGERITE), key=str.casefold)


def riepilogo(righe: list[dict]) -> dict:
    """Entrate, spese per categoria e risparmio del mese, dalle righe del resoconto (data, natura, categoria, importo).

    - Le entrate e uscite libere si sommano per categoria col loro segno: un rimborso riduce la spesa della sua
      categoria. Una categoria che alla fine è positiva (lo stipendio) è un'entrata, se è negativa è una spesa.
      Senza categoria le entrate e le uscite non si compensano: vanno in due righe «Senza categoria», una per parte.
    - Interessi, dividendi e cedole sono entrate; imposte e commissioni sono spese (col nome della natura).
    - Trasferimenti verso conti fuori dal perimetro, rettifiche, acquisti, vendite e rimborsi di titoli restano fuori: non sono né
      guadagni né spese. Il risparmio è entrate meno spese; la percentuale è sul totale delle entrate.
    """
    gruppi: dict[str, Decimal] = {}
    senza = {"entrate": Decimal(0), "spese": Decimal(0)}
    for r in righe:
        natura, importo = r["natura"], Decimal(str(r["importo"]))
        if natura in ("versamento", "prelievo"):
            if not r.get("categoria"):
                # senza categoria non si sa cosa compensare: entrate e uscite restano separate
                senza["entrate" if importo > 0 else "spese"] += importo
                continue
            nome = r["categoria"]
        elif natura in NOMI_REDDITI_COSTI:
            nome = NOMI_REDDITI_COSTI[natura]
        else:
            continue                  # trasferimenti, rettifiche, regolamenti, rimborsi di titoli: non sono né guadagni né spese
        gruppi[nome] = gruppi.get(nome, Decimal(0)) + importo
    entrate = sorted(((k, v) for k, v in gruppi.items() if v > 0), key=lambda x: -x[1])
    spese = sorted(((k, v) for k, v in gruppi.items() if v < 0), key=lambda x: x[1])
    if senza["entrate"]:
        entrate.append((SENZA, senza["entrate"]))
    if senza["spese"]:
        spese.append((SENZA, senza["spese"]))
    tot_entrate = sum((v for _, v in entrate), Decimal(0))
    tot_spese = sum((v for _, v in spese), Decimal(0))
    risparmio = tot_entrate + tot_spese
    fuori = sum((Decimal(str(r["importo"])) for r in righe if r["natura"] == "trasferimento"), Decimal(0))
    return {
        "entrate": float(tot_entrate), "spese": float(tot_spese), "risparmio": float(risparmio),
        "risparmio_pct": float(round(risparmio / tot_entrate * 100, 1)) if tot_entrate > 0 else None,
        "per_entrata": [{"categoria": k, "importo": float(v)} for k, v in entrate],
        "per_spesa": [{"categoria": k, "importo": float(v),
                       "pct": float(round(v / tot_spese * 100, 1)) if tot_spese else None} for k, v in spese],
        "senza_categoria": sum(1 for r in righe if r["natura"] in ("versamento", "prelievo") and not r.get("categoria")),
        "trasferimenti": float(fuori),
    }
