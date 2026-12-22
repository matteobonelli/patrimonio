"""Aggiornamenti del database: portano i file di dati vecchi alla struttura nuova, un passo alla volta."""
from __future__ import annotations

import sqlite3
from datetime import date

from app.util import adesso, iso


# Il numero di versione dello schema è scritto nel file dei dati (PRAGMA user_version).
# SCHEMA descrive sempre l'ultima versione: i database nuovi nascono già aggiornati.
# Per cambiare la struttura: aggiornare SCHEMA e aggiungere in fondo a MIGRAZIONI una funzione
# che porta i database esistenti alla versione successiva, senza toccare le precedenti.

def _aggiungi_colonne(con: sqlite3.Connection, tabella: str, colonne: dict[str, str]) -> None:
    presenti = {r[1] for r in con.execute(f"PRAGMA table_info({tabella})")}
    for nome, tipo in colonne.items():
        if nome not in presenti:
            con.execute(f"ALTER TABLE {tabella} ADD COLUMN {nome} {tipo}")


def _v1_ruoli_e_tassi(con: sqlite3.Connection) -> None:
    _aggiungi_colonne(con, "strumenti", {"ruolo": "TEXT NOT NULL DEFAULT ''"})
    _aggiungi_colonne(con, "conti", {
        "tasso": "TEXT NOT NULL DEFAULT ''",          # tasso annuo lordo in %, '' se non indicato
        "tasso_nuovo": "TEXT NOT NULL DEFAULT ''",    # tasso che vale da `tasso_dal`
        "tasso_dal": "TEXT NOT NULL DEFAULT ''",
        "soglia_bollo_cent": "INTEGER",               # giacenza media da non superare
    })


def _v2_collegamenti(con: sqlite3.Connection) -> None:
    """Trasferimenti tra conti e movimenti generati dalle operazioni. I movimenti esistenti restano
    come sono (colonne vuote): i collegamenti valgono da ora in poi."""
    _aggiungi_colonne(con, "movimenti", {
        "gruppo": "TEXT",
        "operazione_id": "INTEGER REFERENCES operazioni(id) ON DELETE CASCADE",
    })


def _v3_obiettivi_risparmio(con: sqlite3.Connection) -> None:
    """Obiettivi di risparmio: due tabelle nuove, create da SCHEMA (CREATE TABLE IF NOT EXISTS) prima
    delle migrazioni. Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v4_avvisi_di_prezzo(con: sqlite3.Connection) -> None:
    """Soglie di prezzo per ogni strumento: colonne nuove, vuote (nessun avviso) per quelli esistenti."""
    _aggiungi_colonne(con, "strumenti", {
        "soglia_sotto": "TEXT NOT NULL DEFAULT ''",
        "soglia_sopra": "TEXT NOT NULL DEFAULT ''",
        "nota_soglia": "TEXT NOT NULL DEFAULT ''",
        "soglia_vista": "TEXT NOT NULL DEFAULT ''",
    })


def _v5_costi(con: sqlite3.Connection) -> None:
    """Costo annuo (TER) di ogni strumento: colonna nuova, vuota (non indicato) per quelli esistenti."""
    _aggiungi_colonne(con, "strumenti", {"ter": "TEXT NOT NULL DEFAULT ''"})


def _v6_frazionamenti(con: sqlite3.Connection) -> None:
    """Tabella dei frazionamenti (creata da SCHEMA) e un promemoria annuale per rivedere ciò che cambia
    (aliquote, bollo, TER, frazionamenti, limiti). È un promemoria normale: si modifica o si elimina."""
    oggi = date.today()
    scadenza = date(oggi.year, 1, 15)
    if scadenza <= oggi:
        scadenza = date(oggi.year + 1, 1, 15)
    con.execute("INSERT INTO promemoria (data, titolo, testo, ripeti, creato_il) VALUES (?, ?, ?, 'annuale', ?)",
                (scadenza.isoformat(), "Rivedi le regole che cambiano",
                 "Controlla: aliquote e imposta di bollo, TER dei fondi (Panoramica → Costi), frazionamenti annunciati "
                 "dai titoli che possiedi, limiti e obiettivi di allocazione nelle Regole.",
                 iso(adesso())))


def _v7_quotazione_europea(con: sqlite3.Connection) -> None:
    """Sigla della quotazione europea di ogni strumento: colonna nuova, vuota per quelli esistenti
    (la tabella `prezzi_europei` è creata da SCHEMA)."""
    _aggiungi_colonne(con, "strumenti", {"simbolo_eu": "TEXT NOT NULL DEFAULT ''"})


def _v8_radar(con: sqlite3.Connection) -> None:
    """Tabella dei post del radar, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v9_trailing_stop(con: sqlite3.Connection) -> None:
    """Trailing stop di ogni strumento: colonna nuova, vuota (nessuno) per quelli esistenti."""
    _aggiungi_colonne(con, "strumenti", {"trailing_pct": "TEXT NOT NULL DEFAULT ''"})


def _v10_diario(con: sqlite3.Connection) -> None:
    """Tabella delle decisioni, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v11_soglie(con: sqlite3.Connection) -> None:
    """Soglie dal carico e valore equo: due tabelle nuove, create da SCHEMA (CREATE TABLE IF NOT EXISTS) prima
    delle migrazioni. Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v12_tesi(con: sqlite3.Connection) -> None:
    """Scheda tesi: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v13_checklist(con: sqlite3.Connection) -> None:
    """Checklist dei numeri: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v14_utile_futuro(con: sqlite3.Connection) -> None:
    """Utile per azione tra 2-3 anni nella forchetta di valore equo (per il test del prezzo): colonna nuova, vuota
    (nessun test) per le forchette esistenti."""
    _aggiungi_colonne(con, "valore_equo", {"utile_futuro": "TEXT NOT NULL DEFAULT ''"})


def _v15_candidati(con: sqlite3.Connection) -> None:
    """Candidati: colonna nuova su strumenti, 0 (posizione normale) per tutto ciò che esiste già."""
    _aggiungi_colonne(con, "strumenti", {"candidato": "INTEGER NOT NULL DEFAULT 0"})


def _v16_brief(con: sqlite3.Connection) -> None:
    """Istantanee del brief: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v17_diario_note(con: sqlite3.Connection) -> None:
    """Note di correzione del diario: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v18_stime_analisti(con: sqlite3.Connection) -> None:
    """Stime degli analisti: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle migrazioni.
    Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v19_consenso_riferimento(con: sqlite3.Connection) -> None:
    """Colonna nuova nella forchetta di valore equo: il consenso su cui poggia la base, vuoto per quelle esistenti."""
    _aggiungi_colonne(con, "valore_equo", {"consenso_rif": "TEXT NOT NULL DEFAULT ''"})


def _v20_multipli(con: sqlite3.Connection) -> None:
    """Concorrenti, multipli proposti e storico delle forchette: tabelle nuove, create da SCHEMA (CREATE TABLE IF NOT EXISTS)
    prima delle migrazioni; qui si aggiungono le colonne nuove alle tabelle già esistenti. Nessun dato esistente cambia."""
    _aggiungi_colonne(con, "stime_analisti", {"trimestre": "TEXT NOT NULL DEFAULT ''"})
    _aggiungi_colonne(con, "valore_equo", {"trimestre_rif": "TEXT NOT NULL DEFAULT ''"})


def _v21_ricavi_e_azioni(con: sqlite3.Connection) -> None:
    """Stime degli analisti: analisti dei ricavi e azioni in circolazione, vuoti per le righe esistenti (si riempiono al prossimo scarico)."""
    _aggiungi_colonne(con, "stime_analisti", {"analisti_ricavi": "INTEGER NOT NULL DEFAULT 0", "azioni": "TEXT NOT NULL DEFAULT ''"})
    _aggiungi_colonne(con, "multipli_proposti", {"metodo": "TEXT NOT NULL DEFAULT 'pe'"})


def _v22_dividendi_beni_profilo(con: sqlite3.Connection) -> None:
    """Dividendi e beni: tabelle nuove create da SCHEMA; qui si aggiungono paese e settore a strumenti (vuoti)."""
    _aggiungi_colonne(con, "strumenti", {"paese": "TEXT NOT NULL DEFAULT ''", "settore": "TEXT NOT NULL DEFAULT ''",
                                       "nota_libera": "TEXT NOT NULL DEFAULT ''"})


def _v23_riferimenti(con: sqlite3.Connection) -> None:
    """Riferimento dell'estratto conto su operazioni, movimenti e dividendi (vuoto per ciò che esiste già)."""
    for tabella in ("operazioni", "movimenti", "dividendi"):
        _aggiungi_colonne(con, tabella, {"riferimento": "TEXT NOT NULL DEFAULT ''"})


def _v24_controllo_scelte(con: sqlite3.Connection) -> None:
    """Scelte del valore equo semplice (P/E e margine per titolo): una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS)
    prima delle migrazioni. Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v25_allarmi(con: sqlite3.Connection) -> None:
    """Allarmi di prezzo scelti dall'utente: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima delle
    migrazioni. Stop e target già salvati restano nelle colonne di `strumenti` e continuano a funzionare: non si copiano."""


def _testo_tesi_vecchia(riga) -> str:
    """Il testo di una scheda tesi vecchia in un solo blocco, con i titoletti di allora (niente va perso)."""
    import json

    parti = [("Perché cresce", riga["perche"]), ("Cosa dà per scontato il prezzo", riga["scontato"]),
             ("Pre-mortem", riga["pre_mortem"])]
    try:
        scenari = json.loads(riga["scenari"] or "{}")
    except ValueError:
        scenari = {}
    righe_scenari = []
    for chiave, nome in (("base", "Base"), ("rialzo", "Rialzo"), ("ribasso", "Ribasso")):
        s = scenari.get(chiave) or {}
        prob, testo = str(s.get("prob") or "").strip(), str(s.get("testo") or "").strip()
        if prob or testo:
            righe_scenari.append(f"- {nome}" + (f" ({prob}%)" if prob else "") + (f": {testo}" if testo else ""))
    parti.append(("Scenari", "\n".join(righe_scenari)))
    parti.append(("Nota", riga["nota"]))
    return "\n\n".join(f"{titolo}:\n{testo.strip()}" for titolo, testo in parti if (testo or "").strip())


def _v26_tesi_versioni(con: sqlite3.Connection) -> None:
    """La mia tesi a versioni: tabella nuova creata da SCHEMA. Ogni scheda tesi vecchia diventa la prima versione, con la sua
    data: «Cosa la smentisce» va in «Cosa mi farebbe cambiare idea», il resto nel testo sotto i titoletti di allora.
    Il prezzo è l'ultima chiusura nota fino a 7 giorni prima della data della tesi. La tabella `tesi` non si tocca."""
    if not con.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'tesi'").fetchone():
        return
    for r in con.execute("SELECT * FROM tesi").fetchall():
        if con.execute("SELECT 1 FROM tesi_versioni WHERE strumento_id = ?", (r["strumento_id"],)).fetchone():
            continue
        giorno = date.fromisoformat(r["data_tesi"])
        chiusura = con.execute("SELECT prezzo FROM chiusure WHERE strumento_id = ? AND data <= ? AND data >= ? ORDER BY data DESC LIMIT 1",
                               (r["strumento_id"], giorno.isoformat(), date.fromordinal(giorno.toordinal() - 7).isoformat())).fetchone()
        con.execute("""INSERT INTO tesi_versioni (strumento_id, data, storia, deve_succedere, cambio_idea, prezzo, valore_equo, origine, creato_il)
                       VALUES (?, ?, ?, '', ?, ?, '', 'scheda_vecchia', ?)""",
                    (r["strumento_id"], giorno.isoformat(), _testo_tesi_vecchia(r), (r["smentita_se"] or "").strip(),
                     str(chiusura["prezzo"]) if chiusura else "", iso(adesso())))


def _v27_comparti_e_casse(con: sqlite3.Connection) -> None:
    """Struttura patrimoniale: comparti, casse, aggregazioni, asset class multiple, rateo e imposte.

    Le tabelle nuove sono create da SCHEMA. Qui:
    - colonne nuove su strumenti, operazioni, movimenti e dividendi (vuote o zero: nessun valore cambia);
    - un comparto per le operazioni esistenti («Broker Demo» con la sua cassa se c'è un conto con quel nome,
      altrimenti «Principale» senza cassa) e tutte le operazioni assegnate a lui;
    - la composizione di ogni strumento: 100% nella classe dedotta da classe, ruolo e nome;
    - la natura dei movimenti già noti (dividendi, interessi);
    - da ora acquisti e vendite muovono la cassa del comparto: per le operazioni successive al saldo iniziale
      della cassa si crea il movimento di regolamento, e una sola rettifica di compensazione lascia il saldo
      di oggi identico a prima (le vecchie rettifiche di allineamento contenevano già quegli importi).
    """
    from app.contabilita.classi import predefinita
    from app.portafoglio.calcoli import totale_operazione_eur
    from app.util import in_cent

    _aggiungi_colonne(con, "strumenti", {
        "moltiplicatore": "TEXT NOT NULL DEFAULT ''", "lotto": "TEXT NOT NULL DEFAULT ''",
        "cedola_pct": "TEXT NOT NULL DEFAULT ''", "scadenza": "TEXT NOT NULL DEFAULT ''",
        "frequenza": "INTEGER NOT NULL DEFAULT 0", "convenzione": "TEXT NOT NULL DEFAULT ''",
    })
    _aggiungi_colonne(con, "operazioni", {
        "comparto_id": "INTEGER REFERENCES comparti(id) ON DELETE SET NULL",
        "rateo": "TEXT NOT NULL DEFAULT '0'", "imposte": "TEXT NOT NULL DEFAULT '0'",
        "comparto_dest_id": "INTEGER REFERENCES comparti(id) ON DELETE SET NULL",
    })
    _aggiungi_colonne(con, "movimenti", {
        "natura": "TEXT NOT NULL DEFAULT ''",
        "comparto_id": "INTEGER REFERENCES comparti(id) ON DELETE SET NULL",
    })
    _aggiungi_colonne(con, "dividendi", {"comparto_id": "INTEGER REFERENCES comparti(id) ON DELETE SET NULL"})
    con.execute("CREATE INDEX IF NOT EXISTS operazioni_comparto ON operazioni(comparto_id)")
    con.execute("CREATE INDEX IF NOT EXISTS movimenti_operazione ON movimenti(operazione_id)")
    ora = iso(adesso())

    for s in con.execute("SELECT * FROM strumenti").fetchall():
        if not con.execute("SELECT 1 FROM strumenti_classi WHERE strumento_id = ?", (s["id"],)).fetchone():
            con.execute("INSERT INTO strumenti_classi (strumento_id, classe, pct) VALUES (?, ?, '100')",
                        (s["id"], predefinita(dict(s))))

    con.execute("UPDATE movimenti SET natura = 'dividendo' WHERE natura = '' AND (riferimento LIKE 'div-%' OR categoria = 'Dividendi')")
    con.execute("UPDATE movimenti SET natura = 'interessi' WHERE natura = '' AND descrizione LIKE 'Interessi%'")

    if not con.execute("SELECT 1 FROM operazioni").fetchone() or con.execute("SELECT 1 FROM comparti").fetchone():
        return
    conto = con.execute("SELECT * FROM conti WHERE nome LIKE '%broker demo%' ORDER BY id LIMIT 1").fetchone()
    nome = "Broker Demo" if conto else "Principale"
    comparto_id = con.execute("INSERT INTO comparti (nome, descrizione, cassa_id, creato_il) VALUES (?, ?, ?, ?)",
                              (nome, "Creato dall'aggiornamento: contiene tutte le operazioni registrate fino ad allora.",
                               conto["id"] if conto else None, ora)).lastrowid
    con.execute("UPDATE operazioni SET comparto_id = ? WHERE comparto_id IS NULL", (comparto_id,))
    con.execute("UPDATE dividendi SET comparto_id = ? WHERE comparto_id IS NULL", (comparto_id,))
    if not conto:
        return
    con.execute("INSERT INTO comparti_casse (comparto_id, conto_id) VALUES (?, ?)", (comparto_id, conto["id"]))
    con.execute("UPDATE movimenti SET comparto_id = ? WHERE conto_id = ? AND natura = 'dividendo'", (comparto_id, conto["id"]))
    inizio = con.execute("SELECT MIN(data) FROM movimenti WHERE conto_id = ? AND tipo = 'saldo_iniziale'",
                         (conto["id"],)).fetchone()[0]
    if not inizio:
        return
    strumenti = {r["id"]: dict(r) for r in con.execute("SELECT * FROM strumenti")}
    totale, ultima = 0, inizio
    for o in con.execute("""SELECT * FROM operazioni WHERE data >= ? AND id NOT IN
                            (SELECT operazione_id FROM movimenti WHERE operazione_id IS NOT NULL) ORDER BY data, id""",
                         (inizio,)).fetchall():
        s = strumenti[o["strumento_id"]]
        importo = in_cent(totale_operazione_eur(s, dict(o)))
        importo = -importo if o["tipo"] == "acquisto" else importo
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                              operazione_id, natura, comparto_id)
                       VALUES (?, ?, ?, 'investimento', ?, '', ?, ?, 'regolamento', ?)""",
                    (conto["id"], o["data"], importo, ("Acquisto " if o["tipo"] == "acquisto" else "Vendita ") + s["nome"],
                     ora, o["id"], comparto_id))
        totale += importo
        ultima = max(ultima, o["data"])
    if totale:
        ultima = max(ultima, con.execute("SELECT MAX(data) FROM movimenti WHERE conto_id = ? AND operazione_id IS NULL",
                                         (conto["id"],)).fetchone()[0] or ultima)
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il, natura)
                       VALUES (?, ?, ?, 'rettifica', ?, '', ?, '')""",
                    (conto["id"], ultima, -totale,
                     "Compensazione: da ora acquisti e vendite muovono la cassa (aggiornamento dell'app)", ora))


def _v28_fasce_ribilanciamento(con: sqlite3.Connection) -> None:
    """Fasce del ribilanciamento per asset class: una tabella nuova, creata da SCHEMA (CREATE TABLE IF NOT EXISTS) prima
    delle migrazioni. Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v29_riserva_fissa(con: sqlite3.Connection) -> None:
    """Riserva fissa in euro per perimetro: una tabella nuova, creata da SCHEMA prima delle migrazioni. Nessun dato
    esistente cambia (senza riga la riserva fissa è 0 €); la versione serve a far fare la copia di sicurezza."""


def _v30_pac_mensile(con: sqlite3.Connection) -> None:
    """PAC mensile in euro per perimetro: una tabella nuova, creata da SCHEMA prima delle migrazioni. Nessun dato
    esistente cambia (senza riga il PAC non è indicato); la versione serve a far fare la copia di sicurezza."""



def _v31_perdite_di_partenza(con: sqlite3.Connection) -> None:
    """Perdite di partenza dello zainetto fiscale (scheda «Tasse»): una tabella nuova, creata da SCHEMA prima delle
    migrazioni. Nessun dato esistente cambia; la versione serve a far fare la copia di sicurezza."""


def _v32_quota_minima_pac(con: sqlite3.Connection) -> None:
    """Quota minima del PAC su uno strumento: due colonne nuove in pac_mensili, vuote (nessuna quota minima)."""
    _aggiungi_colonne(con, "pac_mensili", {"quota_minima_pct": "TEXT",
                                           "quota_minima_strumento_id": "INTEGER REFERENCES strumenti(id) ON DELETE SET NULL"})


def _v33_ricorrenti(con: sqlite3.Connection) -> None:
    """Movimenti che si ripetono ogni mese: una tabella nuova, creata da SCHEMA prima delle migrazioni. Nessun dato
    esistente cambia; la versione serve a far fare la copia di sicurezza."""



def _v34_interessi_dei_conti(con: sqlite3.Connection) -> None:
    """Interessi dei conti: data di fine del tasso garantito, giorno dell'accredito e se è al netto della ritenuta.
    Colonne nuove, vuote per i conti esistenti (nessun accredito indicato, netto)."""
    _aggiungi_colonne(con, "conti", {"tasso_fino_al": "TEXT NOT NULL DEFAULT ''", "interessi_giorno": "INTEGER",
                                     "interessi_netti": "INTEGER NOT NULL DEFAULT 1"})


def _v35_spese_previste(con: sqlite3.Connection) -> None:
    """Spese previste: una tabella nuova, creata da SCHEMA prima delle migrazioni. Nessun dato esistente cambia; la
    versione serve a far fare la copia di sicurezza."""


MIGRAZIONI = [_v1_ruoli_e_tassi, _v2_collegamenti, _v3_obiettivi_risparmio, _v4_avvisi_di_prezzo, _v5_costi,
              _v6_frazionamenti, _v7_quotazione_europea, _v8_radar, _v9_trailing_stop, _v10_diario, _v11_soglie,
              _v12_tesi, _v13_checklist, _v14_utile_futuro, _v15_candidati, _v16_brief, _v17_diario_note,
              _v18_stime_analisti, _v19_consenso_riferimento, _v20_multipli, _v21_ricavi_e_azioni, _v22_dividendi_beni_profilo, _v23_riferimenti,
              _v24_controllo_scelte, _v25_allarmi, _v26_tesi_versioni, _v27_comparti_e_casse,
              _v28_fasce_ribilanciamento, _v29_riserva_fissa, _v30_pac_mensile, _v31_perdite_di_partenza,
              _v32_quota_minima_pac, _v33_ricorrenti, _v34_interessi_dei_conti, _v35_spese_previste]
