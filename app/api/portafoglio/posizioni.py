"""Posizioni, strumenti, prezzi manuali e operazioni di acquisto e vendita."""
from __future__ import annotations

from decimal import Decimal

from fastapi import APIRouter, Body, Request

from app.contabilita import obbligazioni, struttura

from app.portafoglio import calcoli, costi, frazionamenti, regole
from app.sicurezza import cestino, copie
from app.portafoglio.calcoli import CLASSI, FONTI, VALUTE
from app.db import apri, tutte, una
from app.fornitori import ErroreFornitore
from app.aggiornamenti.mercato import ISIN, Mercato, salva_prezzo
from app.util import (
    adesso, borsa_aperta, D, data_da, dec, ErroreDati, in_cent, iso, oggi, testo_dec, UNO, virgola, ZERO)
from app.api.comuni import fatto, mercato, scelta, testo, tocca_conto, trova, verifica_coerenza


router = APIRouter()


def _ruolo(dati: dict) -> str:
    ruolo = str(dati.get("ruolo") or "").strip()
    if ruolo and ruolo not in regole.RUOLI:
        raise ErroreDati("Ruolo: valore non valido")
    return ruolo


def _leggi_strumento(dati: dict) -> dict:
    classe = scelta(dati, "classe", "Tipo di strumento", CLASSI)
    fonte = scelta(dati, "fonte", "Fonte del prezzo", FONTI)
    simbolo = testo(dati, "simbolo", "Simbolo", massimo=60)
    if fonte == "finnhub":
        valuta = "USD"
    elif fonte in ("kraken", "coingecko"):
        valuta, classe = "EUR", "cripto"
    elif fonte == "yahoo":
        valuta = scelta(dati, "valuta", "Valuta", VALUTE)
        simbolo = simbolo.upper()
    else:
        valuta = scelta(dati, "valuta", "Valuta", VALUTE)
        simbolo = ""
    if fonte != "manuale" and not simbolo:
        raise ErroreDati("Simbolo mancante")
    isin = testo(dati, "isin", "ISIN", massimo=12).upper()
    if isin and not ISIN.match(isin):
        raise ErroreDati("ISIN: deve avere 12 caratteri (per esempio IT0005422891)")
    predefinita = "percentuale" if classe == "obbligazione" else "unita"
    quotazione = dati.get("quotazione") or predefinita
    if fonte != "manuale":
        quotazione = "unita"
    if quotazione not in ("unita", "percentuale"):
        raise ErroreDati("Quotazione: valore non valido")
    return {
        "classe": classe, "fonte": fonte, "simbolo": simbolo, "valuta": valuta, "isin": isin, "ruolo": _ruolo(dati),
        "quotazione": quotazione, "nome": testo(dati, "nome", "Nome", obbligatorio=True, massimo=120),
        "sigla": testo(dati, "sigla", "Sigla", massimo=20).upper(), "borsa": testo(dati, "borsa", "Borsa", massimo=60),
    }


def _leggi_comparti(con, dati: dict, tipo: str) -> tuple[int, int | None]:
    """Il comparto dell'operazione (indicato, oppure quello predefinito) e, per un trasferimento, quello che riceve."""
    if dati.get("comparto_id") not in (None, ""):
        comparto = trova(con, "comparti", int(dati["comparto_id"]), "Il comparto")["id"]
    else:
        comparto = struttura.comparto_predefinito(con)
    dest = None
    if tipo == "trasferimento":
        if dati.get("comparto_dest_id") in (None, ""):
            raise ErroreDati("Trasferimento: indica il comparto che riceve i titoli")
        dest = trova(con, "comparti", int(dati["comparto_dest_id"]), "Il comparto che riceve")["id"]
        if dest == comparto:
            raise ErroreDati("Trasferimento: il comparto che riceve deve essere diverso")
    return comparto, dest


async def _leggi_operazione(m: Mercato, strumento: dict, dati: dict) -> dict:
    tipo = scelta(dati, "tipo", "Tipo", ("acquisto", "vendita", "rimborso", "trasferimento"))
    giorno = data_da(dati.get("data"), "Data")
    valuta = str(dati.get("valuta") or strumento["valuta"]).upper()
    if valuta not in (strumento["valuta"], "EUR"):
        raise ErroreDati(f"Valuta: deve essere {strumento['valuta']} oppure EUR")
    cambio_utente = dec(dati.get("cambio"), "Cambio", obbligatorio=False, positivo=True)
    if strumento["valuta"] == "EUR":
        cambio, manuale = UNO, 0
    elif cambio_utente:
        cambio, manuale = cambio_utente, 1
    else:
        cambio, manuale = await m.cambio_del_giorno(strumento["valuta"], giorno), 0
    quantita = dec(dati.get("quantita"), "Quantità", positivo=True)
    rateo = dec(dati.get("rateo"), "Rateo", obbligatorio=False, non_negativo=True)
    if rateo is None and tipo in ("acquisto", "vendita") and obbligazioni.e_obbligazione(strumento):
        # rateo calcolato da cedola, scadenza, frequenza e convenzione (obbligazioni in euro a tasso fisso)
        calcolato = obbligazioni.rateo(strumento, quantita, giorno, calcoli.fattore(strumento))
        rateo = calcolato.quantize(Decimal("0.01")) if calcolato is not None else None
    return {
        "tipo": tipo, "data": giorno.isoformat(), "valuta": valuta,
        "quantita": testo_dec(quantita),
        "prezzo": testo_dec(dec(dati.get("prezzo"), "Prezzo", obbligatorio=tipo != "trasferimento", non_negativo=True) or ZERO),
        "commissioni": testo_dec(dec(dati.get("commissioni"), "Commissioni", obbligatorio=False, non_negativo=True) or ZERO),
        "cambio": testo_dec(cambio), "cambio_manuale": manuale,
        "rateo": testo_dec(rateo or ZERO),
        "imposte": testo_dec(dec(dati.get("imposte"), "Imposte", obbligatorio=False) or ZERO),
    }


def _inserisci_operazione(con, strumento_id: int, o: dict) -> int:
    return con.execute(
        """INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, commissioni, cambio, cambio_manuale, creato_il,
                                   comparto_id, rateo, imposte, comparto_dest_id)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (strumento_id, o["tipo"], o["data"], o["quantita"], o["prezzo"], o["valuta"], o["commissioni"],
         o["cambio"], o["cambio_manuale"], iso(adesso()), o["comparto_id"], o["rateo"], o["imposte"],
         o.get("comparto_dest_id"))).lastrowid


CONSERVA = object()      # «Addebita su» non indicato: resta il conto già collegato (se c'è)


def _leggi_addebito(con, dati: dict):
    """Il conto su cui addebitare (acquisto) o accreditare (vendita) l'operazione.
    Chiave assente: CONSERVA; vuota: nessun conto; altrimenti il conto, che deve esistere."""
    if "conto_id" not in dati:
        return CONSERVA if "comparto_id" not in dati else struttura.cassa_del_comparto(con, dati.get("comparto_id") or None) or CONSERVA
    if dati["conto_id"] in (None, ""):
        return None
    return trova(con, "conti", int(dati["conto_id"]), "Il conto da addebitare")["id"]


def _totale_eur_cent(strumento: dict, o: dict) -> int:
    return in_cent(calcoli.totale_operazione_eur(strumento, o))


def _aggiorna_addebito(con, strumento: dict, operazione_id: int, o: dict, conto_id) -> None:
    """Tiene allineato il movimento «investimento» dell'operazione (uscita per un acquisto, entrata per una vendita)."""
    esistente = una(con, "SELECT * FROM movimenti WHERE operazione_id = ?", operazione_id)
    if conto_id is CONSERVA:
        conto_id = esistente["conto_id"] if esistente else None
    if esistente:
        con.execute("DELETE FROM movimenti WHERE id = ?", (esistente["id"],))
        tocca_conto(con, esistente["conto_id"])
    cent = _totale_eur_cent(strumento, o) if o["tipo"] != "trasferimento" else 0      # un trasferimento non muove liquidità
    if conto_id and cent:
        nome = strumento["sigla"] or strumento["nome"]
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, operazione_id)
                       VALUES (?, ?, ?, 'investimento', ?, '', ?, ?)""",
                    (conto_id, o["data"], -cent if o["tipo"] == "acquisto" else cent,
                     ("Acquisto " if o["tipo"] == "acquisto" else "Vendita ") + nome, iso(adesso()), operazione_id))
        tocca_conto(con, conto_id)


def _salva_prezzo_manuale(con, strumento_id: int, prezzo, giorno: str) -> None:
    con.execute("""INSERT INTO prezzi_manuali (strumento_id, data, prezzo, inserito_il) VALUES (?, ?, ?, ?)
                   ON CONFLICT(strumento_id, data) DO UPDATE SET prezzo = excluded.prezzo, inserito_il = excluded.inserito_il""",
                (strumento_id, giorno, testo_dec(prezzo), iso(adesso())))


@router.post("/api/posizioni")
async def crea_posizione(request: Request, dati: dict = Body(...)):
    """Nuova posizione: strumento e primo acquisto insieme.

    Non salva mai uno strumento senza prezzo all'insaputa dell'utente: se il prezzo non è
    disponibile risponde con un errore, a meno che la richiesta non contenga `forza`.
    """
    m = mercato(request)
    s = _leggi_strumento(dati.get("strumento") or {})
    forza = bool(dati.get("forza"))
    prezzo_manuale = dec((dati.get("prezzo_manuale") or {}).get("prezzo"), "Prezzo attuale",
                         obbligatorio=False, non_negativo=True)

    with apri() as con:
        if s["fonte"] == "manuale":
            esistente = una(con, """SELECT * FROM strumenti WHERE fonte = 'manuale' AND nome = ? COLLATE NOCASE
                                    AND classe = ? AND valuta = ?""", s["nome"], s["classe"], s["valuta"])
        else:
            esistente = una(con, "SELECT * FROM strumenti WHERE fonte = ? AND simbolo = ?", s["fonte"], s["simbolo"])

    quotazione = None
    if s["fonte"] == "manuale":
        if prezzo_manuale is None and not esistente and not forza:
            raise ErroreDati("Inserisci il prezzo attuale, oppure conferma di voler salvare la posizione senza prezzo.",
                             "prezzo_mancante")
    elif not esistente:
        try:
            quotazione = await m.verifica_prezzo(s["fonte"], s["simbolo"], s["valuta"])
        except ErroreFornitore as e:
            if not forza:
                raise ErroreDati(f"Non riesco a verificare il prezzo in questo momento ({e}). "
                                 "Puoi riprovare, oppure salvare comunque: la posizione resterà "
                                 "«non disponibile» finché il prezzo non arriva.", "verifica_impossibile") from e
        else:
            if quotazione is None and not forza:
                raise ErroreDati(f"Nessun prezzo disponibile per {s['sigla'] or s['simbolo']}. "
                                 "Puoi inserirlo come strumento con prezzo manuale.", "prezzo_non_disponibile")

    base = esistente or s
    dati_operazione = {**(dati.get("operazione") or {}), "tipo": "acquisto"}
    operazione = await _leggi_operazione(m, base, dati_operazione)
    with apri() as con:
        operazione["comparto_id"], _ = _leggi_comparti(con, dati_operazione, "acquisto")
        addebito = _leggi_addebito(con, dati_operazione)
        if esistente:
            strumento_id = esistente["id"]
            if esistente.get("candidato"):       # il candidato che si compra diventa una posizione normale
                con.execute("UPDATE strumenti SET candidato = 0 WHERE id = ?", (strumento_id,))
        else:
            strumento_id = con.execute(
                """INSERT INTO strumenti (classe, nome, sigla, isin, simbolo, fonte, borsa, valuta, quotazione, creato_il, ruolo)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (s["classe"], s["nome"], s["sigla"], s["isin"], s["simbolo"], s["fonte"], s["borsa"],
                 s["valuta"], s["quotazione"], iso(adesso()), s["ruolo"])).lastrowid
        operazione_id = _inserisci_operazione(con, strumento_id, operazione)
        _aggiorna_addebito(con, base, operazione_id, operazione, addebito)
        if quotazione:
            aperto = borsa_aperta(s["simbolo"]) if s["fonte"] == "yahoo" else bool(m.aperto) or s["classe"] == "cripto"
            salva_prezzo(con, strumento_id, quotazione, aperto)
        if s["fonte"] == "manuale" and prezzo_manuale is not None:
            _salva_prezzo_manuale(con, strumento_id, prezzo_manuale, oggi().isoformat())
    return await fatto(request, id=strumento_id, esistente=bool(esistente))


@router.get("/api/strumenti/{strumento_id}")
async def dettaglio_strumento(strumento_id: int):
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
        ops = calcoli.ordina(tutte(con, "SELECT * FROM operazioni WHERE strumento_id = ?", strumento_id))
        prezzi = tutte(con, "SELECT id, data, prezzo FROM prezzi_manuali WHERE strumento_id = ? ORDER BY data DESC LIMIT 60",
                       strumento_id)
        conti_op = {r["operazione_id"]: r["conto_id"] for r in tutte(
            con, "SELECT operazione_id, conto_id FROM movimenti WHERE operazione_id IN "
                 "(SELECT id FROM operazioni WHERE strumento_id = ?)", strumento_id)}
    f = calcoli.fattore(s)
    operazioni = []
    for o in reversed(ops):
        lordo = D(o["quantita"]) * D(o["prezzo"]) * f
        commissioni = D(o["commissioni"] or "0")
        totale = lordo + commissioni if o["tipo"] == "acquisto" else lordo - commissioni
        totale_eur = totale / D(o["cambio"]) if o["valuta"] == s["valuta"] else totale
        operazioni.append({
            "id": o["id"], "tipo": o["tipo"], "data": o["data"], "quantita": o["quantita"], "prezzo": o["prezzo"],
            "valuta": o["valuta"], "commissioni": o["commissioni"] or "0", "cambio": o["cambio"],
            "cambio_manuale": bool(o["cambio_manuale"]), "totale": virgola(totale), "totale_eur": virgola(totale_eur),
            "conto_id": conti_op.get(o["id"]),
        })
    with apri() as con:
        frazionamenti_fatti = frazionamenti.elenco(con, strumento_id)
    return {"strumento": s, "operazioni": operazioni, "frazionamenti": frazionamenti_fatti,
            "prezzi_manuali": [{"id": p["id"], "data": p["data"], "prezzo": p["prezzo"]} for p in prezzi]}


@router.post("/api/strumenti/{strumento_id}/frazionamento/anteprima")
async def anteprima_frazionamento(strumento_id: int, dati: dict = Body(...)):
    """Che cosa cambierebbe con il frazionamento (non modifica nulla)."""
    f = frazionamenti.leggi(dati)
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
        return frazionamenti.anteprima(con, s, f)


@router.post("/api/strumenti/{strumento_id}/frazionamento")
async def applica_frazionamento(strumento_id: int, request: Request, dati: dict = Body(...)):
    """Rettifica le operazioni precedenti alla data. Prima salva una copia dei dati («prima del frazionamento»)."""
    if not dati.get("conferma"):
        raise ErroreDati("Serve la conferma del frazionamento")
    f = frazionamenti.leggi(dati)
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
        frazionamenti.controlla(con, s, f)           # prima di fare la copia: se non ha senso, non si fa nulla
    copia = copie.prima_del_frazionamento()
    with apri() as con:
        rettificate = frazionamenti.applica(con, s, f)
    cestino.svuota()                                  # gli «Annulla» pendenti avrebbero i valori di prima
    return await fatto(request, rettificate=rettificate, copia=copia.name)


@router.put("/api/strumenti/{strumento_id}")
async def modifica_strumento(strumento_id: int, request: Request, dati: dict = Body(...)):
    nome = testo(dati, "nome", "Nome", obbligatorio=True, massimo=120)
    isin = testo(dati, "isin", "ISIN", massimo=12).upper()
    if isin and not ISIN.match(isin):
        raise ErroreDati("ISIN: deve avere 12 caratteri (per esempio IT0005422891)")
    sim_eu = None
    if "simbolo_eu" in dati:
        sim_eu = testo(dati, "simbolo_eu", "Quotazione europea", massimo=30).upper()
        with apri() as con:
            attuale = trova(con, "strumenti", strumento_id, "La posizione")
        if sim_eu and sim_eu != attuale["simbolo_eu"]:
            if attuale["fonte"] != "finnhub":
                raise ErroreDati("La quotazione europea serve solo ai titoli USA con prezzo automatico")
            try:
                d = await mercato(request).yahoo.dettagli(sim_eu)
            except ErroreFornitore as e:
                raise ErroreDati(f"Non riesco a verificare {sim_eu} su Yahoo Finance ({e}).", "verifica_impossibile") from e
            if d.valuta != "EUR":
                raise ErroreDati(f"{sim_eu} è quotato in {d.valuta}: serve una quotazione in euro.", "valuta_diversa")
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
        if sim_eu is not None and sim_eu != s["simbolo_eu"]:
            con.execute("UPDATE strumenti SET simbolo_eu = ? WHERE id = ?", (sim_eu, strumento_id))
            con.execute("DELETE FROM prezzi_europei WHERE strumento_id = ?", (strumento_id,))
        classe = s["classe"] if s["classe"] == "cripto" and s["fonte"] != "manuale" else scelta(
            dati, "classe", "Tipo di strumento", CLASSI)
        ruolo = _ruolo(dati) if "ruolo" in dati else s["ruolo"]
        con.execute("UPDATE strumenti SET nome = ?, isin = ?, classe = ?, sigla = ?, ruolo = ? WHERE id = ?",
                    (nome, isin, classe, testo(dati, "sigla", "Sigla", massimo=20).upper(), ruolo, strumento_id))
        if "ter" in dati:
            con.execute("UPDATE strumenti SET ter = ? WHERE id = ?", (costi.leggi_ter(dati), strumento_id))
        if dati.get("passa_a_manuale") and s["fonte"] != "manuale":
            # Da qui in poi il prezzo lo inserisce l'utente.
            con.execute("UPDATE strumenti SET fonte = 'manuale', simbolo = '' WHERE id = ?", (strumento_id,))
            con.execute("DELETE FROM prezzi_attuali WHERE strumento_id = ?", (strumento_id,))
    return await fatto(request)


@router.post("/api/strumenti/{strumento_id}/avviso-visto")
async def avviso_prezzo_visto(strumento_id: int, request: Request, dati: dict = Body(...)):
    """Segna come visto l'avviso di prezzo: non riappare finché il prezzo non rientra fra le soglie."""
    lato = scelta(dati, "lato", "Lato", ("sotto", "sopra", "pareggio"))
    with apri() as con:
        trova(con, "strumenti", strumento_id, "La posizione")
        if lato == "pareggio":
            regole.segna_pareggio_visto(con, strumento_id)
        else:
            con.execute("UPDATE strumenti SET soglia_vista = ? WHERE id = ?", (lato, strumento_id))
    return await fatto(request)


@router.delete("/api/strumenti/{strumento_id}")
async def elimina_strumento(strumento_id: int, request: Request):
    with apri() as con:
        trova(con, "strumenti", strumento_id, "La posizione")
        # I soldi già mossi sui conti restano: i movimenti diventano liberi, non spariscono con la posizione.
        con.execute("""UPDATE movimenti SET operazione_id = NULL WHERE operazione_id IN
                       (SELECT id FROM operazioni WHERE strumento_id = ?)""", (strumento_id,))
        con.execute("DELETE FROM strumenti WHERE id = ?", (strumento_id,))
    return await fatto(request)


@router.post("/api/strumenti/{strumento_id}/prezzi")
async def inserisci_prezzo_manuale(strumento_id: int, request: Request, dati: dict = Body(...)):
    prezzo = dec(dati.get("prezzo"), "Prezzo", non_negativo=True)
    giorno = data_da(dati.get("data") or oggi().isoformat(), "Data")
    with apri() as con:
        s = trova(con, "strumenti", strumento_id, "La posizione")
        if s["fonte"] != "manuale":
            raise ErroreDati("Il prezzo di questo strumento è aggiornato automaticamente")
        _salva_prezzo_manuale(con, strumento_id, prezzo, giorno.isoformat())
    return await fatto(request)


@router.delete("/api/prezzi-manuali/{prezzo_id}")
async def elimina_prezzo_manuale(prezzo_id: int, request: Request):
    with apri() as con:
        esistente = trova(con, "prezzi_manuali", prezzo_id, "Il prezzo")
        con.execute("DELETE FROM prezzi_manuali WHERE id = ?", (prezzo_id,))
    return await fatto(request, annulla=cestino.metti("prezzi_manuali", esistente))


@router.post("/api/operazioni")
async def crea_operazione(request: Request, dati: dict = Body(...)):
    with apri() as con:
        s = trova(con, "strumenti", int(dati.get("strumento_id") or 0), "La posizione")
    o = await _leggi_operazione(mercato(request), s, dati)
    with apri() as con:
        o["comparto_id"], o["comparto_dest_id"] = _leggi_comparti(con, dati, o["tipo"])
        addebito = _leggi_addebito(con, dati)
        operazione_id = _inserisci_operazione(con, s["id"], o)
        _aggiorna_addebito(con, s, operazione_id, o, addebito)
        verifica_coerenza(con, s)
    return await fatto(request)


@router.put("/api/operazioni/{operazione_id}")
async def modifica_operazione(operazione_id: int, request: Request, dati: dict = Body(...)):
    with apri() as con:
        esistente = trova(con, "operazioni", operazione_id, "L'operazione")
        s = trova(con, "strumenti", esistente["strumento_id"], "La posizione")
    o = await _leggi_operazione(mercato(request), s, dati)
    with apri() as con:
        if "comparto_id" not in dati:
            dati = {**dati, "comparto_id": esistente.get("comparto_id"), "comparto_dest_id": esistente.get("comparto_dest_id")}
        if "rateo" not in dati and D(esistente.get("rateo") or "0"):
            o["rateo"] = esistente["rateo"]                       # la vecchia finestra non conosce il rateo: si conserva
        if "imposte" not in dati:
            o["imposte"] = esistente.get("imposte") or "0"
        o["comparto_id"], o["comparto_dest_id"] = _leggi_comparti(con, dati, o["tipo"])
        addebito = _leggi_addebito(con, dati)
        if "conto_id" not in dati:
            addebito = CONSERVA
        con.execute("""UPDATE operazioni SET tipo = ?, data = ?, quantita = ?, prezzo = ?, valuta = ?, commissioni = ?,
                              cambio = ?, cambio_manuale = ?, comparto_id = ?, rateo = ?, imposte = ?, comparto_dest_id = ?
                       WHERE id = ?""",
                    (o["tipo"], o["data"], o["quantita"], o["prezzo"], o["valuta"], o["commissioni"],
                     o["cambio"], o["cambio_manuale"], o["comparto_id"], o["rateo"], o["imposte"], o["comparto_dest_id"],
                     operazione_id))
        _aggiorna_addebito(con, s, operazione_id, o, addebito)
        verifica_coerenza(con, s)
    return await fatto(request)


@router.delete("/api/operazioni/{operazione_id}")
async def elimina_operazione(operazione_id: int, request: Request):
    with apri() as con:
        esistente = trova(con, "operazioni", operazione_id, "L'operazione")
        s = trova(con, "strumenti", esistente["strumento_id"], "La posizione")
        collegati = tutte(con, "SELECT * FROM movimenti WHERE operazione_id = ?", operazione_id)
        con.execute("DELETE FROM operazioni WHERE id = ?", (operazione_id,))     # porta via anche i suoi movimenti
        for mov in collegati:
            tocca_conto(con, mov["conto_id"])
        verifica_coerenza(con, s)
        rimaste = con.execute("SELECT COUNT(*) FROM operazioni WHERE strumento_id = ?", (s["id"],)).fetchone()[0]
    return await fatto(request, rimaste=rimaste, annulla=cestino.metti("operazioni", esistente, collegati))
