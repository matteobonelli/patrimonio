"""Copie di sicurezza del database: una al giorno e una prima di ogni aggiornamento dello schema."""
from __future__ import annotations

import json
import re
import sqlite3
from datetime import date, datetime
from pathlib import Path

from app.config import cfg
from app.util import oggi

DA_TENERE = 14
AUTOMATICA = re.compile(r"^patrimonio-(\d{4}-\d{2}-\d{2})\.db$")


def cartella() -> Path:
    return cfg.percorso_db.parent / "copie"


def scrivi(destinazione: Path) -> None:
    """Copia coerente del database, anche con l'app in funzione."""
    destinazione.parent.mkdir(parents=True, exist_ok=True)
    # Si scrive su un file provvisorio: una copia interrotta a metà non prende mai il nome definitivo.
    provvisorio = destinazione.with_name(destinazione.name + ".parziale")
    provvisorio.unlink(missing_ok=True)
    origine = sqlite3.connect(cfg.percorso_db)
    copia = sqlite3.connect(provvisorio)
    try:
        origine.backup(copia)
    finally:
        copia.close()
        origine.close()
    provvisorio.replace(destinazione)


def automatiche() -> list[Path]:
    """Le copie giornaliere, dalla più recente."""
    if not cartella().is_dir():
        return []
    return sorted((f for f in cartella().iterdir() if AUTOMATICA.match(f.name)), reverse=True)


def copia_del_giorno() -> Path | None:
    """Crea la copia di oggi, se manca, e conserva solo le ultime DA_TENERE. Restituisce il file creato."""
    destinazione = cartella() / f"patrimonio-{oggi().isoformat()}.db"
    if destinazione.exists() or not cfg.percorso_db.exists():
        return None
    scrivi(destinazione)
    for vecchia in automatiche()[DA_TENERE:]:
        vecchia.unlink()
    return destinazione


def prima_della_versione(versione: int) -> Path:
    """Copia fatta prima di aggiornare lo schema: non viene mai eliminata in automatico."""
    destinazione = cartella() / f"patrimonio-{oggi().isoformat()}-prima-della-versione-{versione}.db"
    if not destinazione.exists():       # dopo un aggiornamento fallito resta valida la prima copia
        scrivi(destinazione)
    return destinazione


TIPI = (
    (AUTOMATICA, "giornaliera"),
    (re.compile(r"^patrimonio-(\d{4}-\d{2}-\d{2})-prima-della-versione-\d+\.db$"), "prima_aggiornamento"),
    (re.compile(r"^patrimonio-(\d{4}-\d{2}-\d{2})-\d{6}(?:-\d+)?-prima-del-ripristino\.db$"), "prima_ripristino"),
    (re.compile(r"^patrimonio-(\d{4}-\d{2}-\d{2})-\d{6}(?:-\d+)?-prima-del-frazionamento\.db$"), "prima_frazionamento"),
    (re.compile(r"^patrimonio-(\d{4}-\d{2}-\d{2})-\d{6}(?:-\d+)?-prima-dell-importazione\.db$"), "prima_importazione"),
)
TABELLE_ATTESE = {"conti", "movimenti", "strumenti", "operazioni"}


def elenco() -> list[dict]:
    """Tutte le copie nella cartella (giornaliere, prima di un aggiornamento, prima di un ripristino), dalla più recente."""
    if not cartella().is_dir():
        return []
    esito = []
    for f in cartella().iterdir():
        for modello, tipo in TIPI:
            trovato = modello.match(f.name)
            if trovato:
                esito.append({"nome": f.name, "tipo": tipo, "data": trovato.group(1), "byte": f.stat().st_size,
                              "modificata": f.stat().st_mtime})
                break
    return sorted(esito, key=lambda c: (c["modificata"], c["nome"]), reverse=True)


def percorso_di(nome: str) -> Path:
    """Il file di una copia dell'elenco, dato il nome (mai un percorso qualsiasi)."""
    if nome not in {c["nome"] for c in elenco()}:
        raise ValueError("Copia non trovata")
    return cartella() / nome


def controlla(percorso: Path, versione_massima: int) -> dict:
    """Verifica che il file sia un database dell'app che si può ripristinare e ne riassume il contenuto.
    Solleva ValueError con un messaggio da mostrare."""
    try:
        con = sqlite3.connect(f"{percorso.resolve().as_uri()}?mode=ro", uri=True)
    except sqlite3.Error:
        raise ValueError("Il file non si può aprire") from None
    try:
        try:
            if con.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("Il file è danneggiato")
            tabelle = {r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        except sqlite3.DatabaseError:
            raise ValueError("Il file non è un database valido") from None
        if not TABELLE_ATTESE <= tabelle:
            raise ValueError("Il file non sembra una copia di questa app")
        versione = con.execute("PRAGMA user_version").fetchone()[0]
        if versione > versione_massima:
            raise ValueError(f"La copia è di una versione più recente dell'app (schema {versione}, questa arriva a "
                             f"{versione_massima}): aggiorna l'app prima di ripristinarla")
        conta = lambda t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        ultimo = con.execute("SELECT MAX(data) FROM movimenti").fetchone()[0]
        return {"versione": versione, "conti": conta("conti"), "movimenti": conta("movimenti"),
                "posizioni": conta("strumenti"), "operazioni": conta("operazioni"), "ultimo_movimento": ultimo}
    finally:
        con.close()


def ripristina(percorso: Path) -> Path:
    """Sostituisce i dati attuali con quelli della copia. Prima salva lo stato attuale, che resta disponibile
    (come «prima del ripristino») per tornare indietro. Restituisce il file con lo stato di prima."""
    adesso = datetime.now()
    salvataggio = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-prima-del-ripristino.db"
    n = 1
    while salvataggio.exists() or salvataggio == percorso:          # mai sovrascrivere una copia esistente
        n += 1
        salvataggio = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-{n}-prima-del-ripristino.db"
    scrivi(salvataggio)
    origine = sqlite3.connect(f"{percorso.resolve().as_uri()}?mode=ro", uri=True)
    destinazione = sqlite3.connect(cfg.percorso_db, timeout=15)
    try:
        origine.backup(destinazione)         # sostituisce il contenuto anche con l'app in funzione
    finally:
        destinazione.close()
        origine.close()
    return salvataggio


# ------------------------------------------------------------ seconda destinazione (fuori dalla cartella dati)

DA_TENERE_ESTERNE = 30
CHIAVE_CARTELLA = "copia_esterna_cartella"
CHIAVE_ULTIMA = "copia_esterna_ultima"
CHIAVE_ERRORE = "copia_esterna_errore"
CHIAVE_PROVA = "copia_esterna_prova"


def _leggi(con: sqlite3.Connection, chiave: str) -> str | None:
    r = con.execute("SELECT valore FROM impostazioni WHERE chiave = ?", (chiave,)).fetchone()
    return r[0] if r else None


def _scrivi_chiave(con: sqlite3.Connection, chiave: str, valore: str | None) -> None:
    if valore is None:
        con.execute("DELETE FROM impostazioni WHERE chiave = ?", (chiave,))
    else:
        con.execute("""INSERT INTO impostazioni (chiave, valore) VALUES (?, ?)
                       ON CONFLICT(chiave) DO UPDATE SET valore = excluded.valore""", (chiave, valore))


def _cartella_valida(testo: str) -> Path:
    """La cartella scelta dall'utente, controllata; solleva ValueError con un messaggio da mostrare."""
    testo = testo.strip().strip('"').strip()
    if not testo:
        raise ValueError("Scrivi il percorso della cartella")
    cartella_scelta = Path(testo)
    if not cartella_scelta.is_absolute():
        raise ValueError("Scrivi il percorso completo, ad esempio D:\\Copie\\Patrimonio")
    dati = cfg.percorso_db.resolve().parent
    risolta = cartella_scelta.resolve()
    if risolta == dati or dati in risolta.parents:
        raise ValueError("Scegli una cartella fuori da quella dei dati dell'app: la copia serve proprio a stare altrove")
    return cartella_scelta


def imposta_esterna(con: sqlite3.Connection, testo: str) -> None:
    """Sceglie la cartella e fa subito una prova: se non si riesce a scrivere non salva nulla."""
    try:
        cartella_scelta = _cartella_valida(testo)
        _copia_in(cartella_scelta)
    except ValueError:
        raise
    except OSError as e:
        raise ValueError(f"Non riesco a scrivere in quella cartella ({e.strerror or e})") from None
    _scrivi_chiave(con, CHIAVE_CARTELLA, str(cartella_scelta))
    _scrivi_chiave(con, CHIAVE_ULTIMA, oggi().isoformat())
    _scrivi_chiave(con, CHIAVE_ERRORE, None)


def togli_esterna(con: sqlite3.Connection) -> None:
    """Smette di copiare fuori; i file già creati restano dove sono."""
    for chiave in (CHIAVE_CARTELLA, CHIAVE_ULTIMA, CHIAVE_ERRORE, CHIAVE_PROVA):
        _scrivi_chiave(con, chiave, None)


def _copia_in(cartella_esterna: Path) -> bool:
    """Scrive la copia di oggi nella cartella (se manca) e tiene solo le ultime. True se l'ha creata."""
    destinazione = cartella_esterna / f"patrimonio-{oggi().isoformat()}.db"
    creata = False
    if not destinazione.exists():
        scrivi(destinazione)
        creata = True
    # Si toccano solo i file con il nome delle copie automatiche: la cartella può contenere altro.
    vecchie = sorted((f for f in cartella_esterna.iterdir() if AUTOMATICA.match(f.name)), reverse=True)
    for vecchia in vecchie[DA_TENERE_ESTERNE:]:
        vecchia.unlink()
    return creata


def copia_esterna(con: sqlite3.Connection) -> bool:
    """Se è stata scelta una cartella esterna, ci mette la copia di oggi. Non solleva errori: li registra,
    così la sezione Dati può avvisare. Restituisce True se ha creato una copia."""
    testo = _leggi(con, CHIAVE_CARTELLA)
    if not testo or not cfg.percorso_db.exists():
        return False
    try:
        creata = _copia_in(Path(testo))
    except OSError as e:
        _scrivi_chiave(con, CHIAVE_ERRORE, f"{e.strerror or e}")
        return False
    if creata or _leggi(con, CHIAVE_ERRORE):
        _scrivi_chiave(con, CHIAVE_ULTIMA, oggi().isoformat())
        _scrivi_chiave(con, CHIAVE_ERRORE, None)
    return creata


def stato_esterna(con: sqlite3.Connection) -> dict:
    """Per la sezione Dati: cartella, data dell'ultima copia riuscita ed eventuale errore."""
    cartella_scelta = _leggi(con, CHIAVE_CARTELLA)
    if not cartella_scelta:
        return {"attiva": False}
    ultima = _leggi(con, CHIAVE_ULTIMA)
    return {"attiva": True, "cartella": cartella_scelta, "ultima": ultima, "errore": _leggi(con, CHIAVE_ERRORE),
            "giorni": (oggi() - date.fromisoformat(ultima)).days if ultima else None, "prova": _ultima_prova(con)}


def _ultima_prova(con: sqlite3.Connection) -> dict | None:
    try:
        valore = json.loads(_leggi(con, CHIAVE_PROVA) or "null")
    except ValueError:
        return None
    return valore if isinstance(valore, dict) else None


CONTEGGI = ("conti", "movimenti", "posizioni", "operazioni")
MINUTI_GEMELLA = 5


def prova_esterna(con: sqlite3.Connection, versione_massima: int) -> dict:
    """Prova di ripristino senza ripristinare: apre in sola lettura l'ultima copia
    nella cartella esterna, controlla che sia integra e che sia un database dell'app che si può ripristinare, e la
    confronta con la copia sul PC dello stesso giorno, se fatta nello stesso momento (allora devono coincidere). Non cambia
    nulla nei dati; salva solo l'esito, in `impostazioni`. Solleva ValueError se la copia esterna non è attiva."""
    testo = _leggi(con, CHIAVE_CARTELLA)
    if not testo:
        raise ValueError("La copia fuori dal PC non è attiva")
    esito = {"giorno": oggi().isoformat(), "riuscita": False, "file": None, "data_copia": None,
             "messaggio": "", "confronto": None}
    try:
        trovate = sorted((f for f in Path(testo).iterdir() if AUTOMATICA.match(f.name)), reverse=True)
    except OSError as e:
        trovate = None
        esito["messaggio"] = f"Non riesco a leggere la cartella ({e.strerror or e})"
    if trovate == []:
        esito["messaggio"] = "Nella cartella non c'è nessuna copia"
    if trovate:
        f = trovate[0]
        esito["file"], esito["data_copia"] = f.name, AUTOMATICA.match(f.name).group(1)
        try:
            copia = controlla(f, versione_massima)
        except ValueError as e:
            esito["messaggio"] = str(e)
        else:
            esito["riuscita"] = True
            esito["contenuto"] = copia
            gemella = cartella() / f.name
            # si confrontano solo se fatte insieme (all'avvio del giorno): una copia esterna accesa a metà giornata
            # contiene giustamente quello che è stato registrato dopo la copia sul PC
            if gemella.exists() and abs(gemella.stat().st_mtime - f.stat().st_mtime) > MINUTI_GEMELLA * 60:
                esito["confronto"] = "momenti_diversi"
            elif gemella.exists():
                try:
                    locale = controlla(gemella, versione_massima)
                except ValueError:
                    locale = None
                if locale:
                    diversi = [k for k in CONTEGGI if copia[k] != locale[k]]
                    esito["confronto"] = "uguale" if not diversi else "diverso"
                    if diversi:
                        esito["messaggio"] = ("La copia si apre, ma non coincide con quella sul PC dello stesso giorno ("
                                              + ", ".join(diversi) + "))")
            if not esito["messaggio"]:
                esito["messaggio"] = "La copia si apre ed è integra" + (
                    ": coincide con quella sul PC dello stesso giorno." if esito["confronto"] == "uguale" else ".")
                if esito["confronto"] == "momenti_diversi":
                    esito["messaggio"] += " Non la confronto con quella sul PC: sono state fatte in momenti diversi."
    _scrivi_chiave(con, CHIAVE_PROVA, json.dumps(esito))
    return esito


def prima_del_frazionamento() -> Path:
    """Copia fatta subito prima di rettificare le operazioni per un frazionamento: non viene mai eliminata
    in automatico e si può usare da «Ripristina» per tornare indietro."""
    adesso = datetime.now()
    destinazione = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-prima-del-frazionamento.db"
    n = 1
    while destinazione.exists():
        n += 1
        destinazione = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-{n}-prima-del-frazionamento.db"
    scrivi(destinazione)
    return destinazione


def prima_dell_importazione() -> Path:
    """Copia fatta subito prima di importare un estratto conto: non viene mai eliminata in automatico."""
    adesso = datetime.now()
    destinazione = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-prima-dell-importazione.db"
    n = 1
    while destinazione.exists():
        n += 1
        destinazione = cartella() / f"patrimonio-{adesso:%Y-%m-%d-%H%M%S}-{n}-prima-dell-importazione.db"
    scrivi(destinazione)
    return destinazione


def stato() -> dict:
    """Per la sezione Dati: quante copie giornaliere ci sono e di che giorno è l'ultima."""
    copie = automatiche()
    return {"ultima": AUTOMATICA.match(copie[0].name).group(1) if copie else None,
            "quante": len(copie), "da_tenere": DA_TENERE}
