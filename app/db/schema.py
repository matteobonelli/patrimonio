"""La struttura del database: tutte le tabelle, nella versione più recente."""

SCHEMA = """
CREATE TABLE IF NOT EXISTS conti (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    nome                TEXT NOT NULL UNIQUE COLLATE NOCASE,
    tipo                TEXT NOT NULL,
    creato_il           TEXT NOT NULL,
    saldo_aggiornato_il TEXT,
    tasso               TEXT NOT NULL DEFAULT '',
    tasso_nuovo         TEXT NOT NULL DEFAULT '',
    tasso_dal           TEXT NOT NULL DEFAULT '',
    soglia_bollo_cent   INTEGER,
    tasso_fino_al       TEXT NOT NULL DEFAULT '',   -- (versione 34) fino a quando la banca garantisce il tasso
    interessi_giorno    INTEGER,                    -- (versione 34) giorno del mese dell'accredito; NULL = non indicato
    interessi_netti     INTEGER NOT NULL DEFAULT 1  -- (versione 34) 1 = accreditati al netto della ritenuta del 26%
);

-- Il saldo di un conto non è salvato: è sempre la somma dei suoi movimenti.
-- tipo: entrata, uscita, rettifica, saldo_iniziale, trasferimento (tra due conti propri),
--       investimento (addebito o accredito di un acquisto o di una vendita).
-- gruppo: uguale sui due lati di un trasferimento.
-- operazione_id: l'acquisto o la vendita che ha generato il movimento (se l'operazione sparisce, sparisce anche lui).
-- Le colonne gruppo e operazione_id non hanno indici: i database vecchi le ricevono dalla
-- migrazione 2, che gira dopo questo SCHEMA (un indice qui fallirebbe su quei database).
CREATE TABLE IF NOT EXISTS movimenti (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    conto_id      INTEGER NOT NULL REFERENCES conti(id) ON DELETE CASCADE,
    data          TEXT NOT NULL,
    importo_cent  INTEGER NOT NULL,
    tipo          TEXT NOT NULL,
    descrizione   TEXT NOT NULL DEFAULT '',
    categoria     TEXT NOT NULL DEFAULT '',
    creato_il     TEXT NOT NULL,
    gruppo        TEXT,
    operazione_id INTEGER REFERENCES operazioni(id) ON DELETE CASCADE,
    riferimento   TEXT NOT NULL DEFAULT '',     -- identificativo dell'estratto da cui viene (versione 23): evita i doppioni
    -- Versione 27. natura: che cosa è il movimento per il calcolo dei rendimenti: versamento, prelievo, dividendo, cedola,
    -- interessi, commissione, imposta, rimborso, regolamento (addebito o accredito di un'operazione) o '' (dedotta dal tipo).
    -- comparto_id: il comparto a cui il movimento è attribuito (per esempio le imposte di un comparto pagate da un'altra cassa).
    natura        TEXT NOT NULL DEFAULT '',
    comparto_id   INTEGER REFERENCES comparti(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS movimenti_conto_data ON movimenti(conto_id, data);

CREATE TABLE IF NOT EXISTS strumenti (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    classe     TEXT NOT NULL,
    nome       TEXT NOT NULL,
    sigla      TEXT NOT NULL DEFAULT '',
    isin       TEXT NOT NULL DEFAULT '',
    simbolo    TEXT NOT NULL DEFAULT '',
    fonte      TEXT NOT NULL,
    borsa      TEXT NOT NULL DEFAULT '',
    valuta     TEXT NOT NULL,
    quotazione TEXT NOT NULL DEFAULT 'unita',
    creato_il  TEXT NOT NULL,
    ruolo      TEXT NOT NULL DEFAULT '',
    -- Avvisi di prezzo (versione 4): soglie nella valuta dello strumento ('' = nessuna), nota con la
    -- tesi da rileggere e lato dell'ultimo avviso già visto ('sotto', 'sopra' o '').
    soglia_sotto TEXT NOT NULL DEFAULT '',
    soglia_sopra TEXT NOT NULL DEFAULT '',
    nota_soglia  TEXT NOT NULL DEFAULT '',
    soglia_vista TEXT NOT NULL DEFAULT '',
    -- Costo annuo del fondo (TER) in % (versione 5); '' = non indicato.
    ter          TEXT NOT NULL DEFAULT '',
    -- Quotazione europea di un titolo USA (versione 7): sigla Yahoo di una borsa tedesca o austriaca,
    -- in euro, usata a mercato USA chiuso; '' = nessuna.
    simbolo_eu   TEXT NOT NULL DEFAULT '',
    -- Trailing stop (versione 9): calo in % dal massimo raggiunto dopo l'acquisto, che fa scattare
    -- l'uscita; '' = nessuno.
    trailing_pct TEXT NOT NULL DEFAULT '',
    -- Candidato (versione 15): titolo che si sta valutando e che non si possiede (0 = posizione normale).
    -- Non ha operazioni, non conta nel patrimonio; alla prima operazione di acquisto diventa una posizione.
    candidato    INTEGER NOT NULL DEFAULT 0,
    -- Profilo (versione 22): paese e settore per la ripartizione; '' = non indicato.
    paese        TEXT NOT NULL DEFAULT '',
    settore      TEXT NOT NULL DEFAULT '',
    -- Nota libera sulla posizione (versione 22).
    nota_libera  TEXT NOT NULL DEFAULT '',
    -- Versione 27. moltiplicatore: valore di un'unità per ogni punto di prezzo ('' = 1, o 0,01 se quotato in percentuale).
    -- lotto: quantità minima negoziabile per il ribilanciamento ('' = frazionabile).
    -- Obbligazioni: cedola annua lorda in %, scadenza, cedole all'anno (1, 2, 4, 12) e convenzione dei giorni
    -- (ACT/ACT, ACT/360, ACT/365, 30E/360). Servono a calcolare il rateo.
    moltiplicatore TEXT NOT NULL DEFAULT '',
    lotto          TEXT NOT NULL DEFAULT '',
    cedola_pct     TEXT NOT NULL DEFAULT '',
    scadenza       TEXT NOT NULL DEFAULT '',
    frequenza      INTEGER NOT NULL DEFAULT 0,
    convenzione    TEXT NOT NULL DEFAULT ''
);

-- Ultimo prezzo (in euro) sulla borsa europea di `simbolo_eu`.
CREATE TABLE IF NOT EXISTS prezzi_europei (
    strumento_id     INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    prezzo           TEXT,
    ora_quotazione   TEXT,
    ora_scaricamento TEXT,
    errore           TEXT
);

-- Quantità, prezzi e cambi sono testo in formato decimale esatto.
-- `cambio` = unità della valuta dello strumento per 1 euro nel giorno dell'operazione.
CREATE TABLE IF NOT EXISTS operazioni (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id   INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    tipo           TEXT NOT NULL,
    data           TEXT NOT NULL,
    quantita       TEXT NOT NULL,
    prezzo         TEXT NOT NULL,
    valuta         TEXT NOT NULL,
    commissioni    TEXT NOT NULL DEFAULT '0',
    cambio         TEXT NOT NULL DEFAULT '1',
    cambio_manuale INTEGER NOT NULL DEFAULT 0,
    riferimento    TEXT NOT NULL DEFAULT '',
    creato_il      TEXT NOT NULL,
    -- Versione 27. tipo: acquisto, vendita, rimborso (a scadenza) o trasferimento (di titoli verso `comparto_dest_id`,
    -- con il loro costo di carico). comparto_id: il comparto che detiene la posizione. rateo e imposte nella valuta
    -- dell'operazione; le imposte possono essere negative (un accredito).
    comparto_id      INTEGER REFERENCES comparti(id) ON DELETE SET NULL,
    rateo            TEXT NOT NULL DEFAULT '0',
    imposte          TEXT NOT NULL DEFAULT '0',
    comparto_dest_id INTEGER REFERENCES comparti(id) ON DELETE SET NULL
);
CREATE INDEX IF NOT EXISTS operazioni_strumento ON operazioni(strumento_id, data);

CREATE TABLE IF NOT EXISTS prezzi_attuali (
    strumento_id     INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    prezzo           TEXT,
    chiusura_prec    TEXT,
    ora_quotazione   TEXT,
    ora_scaricamento TEXT,
    mercato_aperto   INTEGER,
    errore           TEXT
);

CREATE TABLE IF NOT EXISTS prezzi_manuali (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data         TEXT NOT NULL,
    prezzo       TEXT NOT NULL,
    inserito_il  TEXT NOT NULL,
    UNIQUE (strumento_id, data)
);

-- Chiusure storiche già scaricate (per ricostruire i giorni mancanti).
CREATE TABLE IF NOT EXISTS chiusure (
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data         TEXT NOT NULL,
    prezzo       TEXT NOT NULL,
    PRIMARY KEY (strumento_id, data)
);

-- Cambi di riferimento BCE: unità di valuta per 1 euro.
CREATE TABLE IF NOT EXISTS cambi (
    valuta TEXT NOT NULL,
    data   TEXT NOT NULL,
    tasso  TEXT NOT NULL,
    PRIMARY KEY (valuta, data)
);

-- Ultimo cambio scaricato durante la giornata.
CREATE TABLE IF NOT EXISTS cambi_attuali (
    valuta           TEXT PRIMARY KEY,
    tasso            TEXT NOT NULL,
    chiusura_prec    TEXT,
    data_quotazione  TEXT,
    ora_quotazione   TEXT,
    ora_scaricamento TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS storico (
    data              TEXT PRIMARY KEY,
    totale_cent       INTEGER NOT NULL,
    liquidita_cent    INTEGER NOT NULL DEFAULT 0,
    azioni_cent       INTEGER NOT NULL DEFAULT 0,
    etf_cent          INTEGER NOT NULL DEFAULT 0,
    cripto_cent       INTEGER NOT NULL DEFAULT 0,
    obbligazioni_cent INTEGER NOT NULL DEFAULT 0,
    completo          INTEGER NOT NULL DEFAULT 1,
    origine           TEXT NOT NULL DEFAULT 'live'
);

-- Limiti e parametri modificabili dall'utente (valori decimali come testo).
CREATE TABLE IF NOT EXISTS impostazioni (
    chiave TEXT PRIMARY KEY,
    valore TEXT NOT NULL
);

-- Promemoria con data: compaiono come avviso dal giorno indicato finché non sono segnati come fatti.
-- `ripeti` = 'mensile', 'trimestrale' o 'annuale': quando è fatto, la data passa alla
-- scadenza successiva (mensile 1, trimestrale 3, annuale 12 mesi); '' = una volta sola.
CREATE TABLE IF NOT EXISTS promemoria (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    data      TEXT NOT NULL,
    titolo    TEXT NOT NULL,
    testo     TEXT NOT NULL DEFAULT '',
    ripeti    TEXT NOT NULL DEFAULT '',
    fatto_il  TEXT,
    creato_il TEXT NOT NULL
);

-- Note di testo libero: profilo, regole operative, fiscalità.
CREATE TABLE IF NOT EXISTS note (
    chiave        TEXT PRIMARY KEY,
    testo         TEXT NOT NULL DEFAULT '',
    aggiornato_il TEXT
);

-- Obiettivi di risparmio (versione 3): un importo da raggiungere, con scadenza facoltativa.
-- Il progresso è la somma dei conti e delle posizioni collegati (obiettivi_fonti); `inizio` e
-- `partenza_cent` (quanto c'era quel giorno) servono a dire se si è in linea con la scadenza.
CREATE TABLE IF NOT EXISTS obiettivi_risparmio (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nome          TEXT NOT NULL,
    importo_cent  INTEGER NOT NULL,
    scadenza      TEXT NOT NULL DEFAULT '',
    inizio        TEXT NOT NULL,
    partenza_cent INTEGER NOT NULL DEFAULT 0,
    creato_il     TEXT NOT NULL
);
-- Frazionamenti (versione 6): split o raggruppamenti già applicati a una posizione. Per ogni `da`
-- azioni vecchie se ne ricevono `a` nuove; le operazioni precedenti a `data` sono state rettificate
-- (quantità × a/da, prezzo × da/a): `operazioni_rettificate` dice quante.
CREATE TABLE IF NOT EXISTS frazionamenti (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id           INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data                   TEXT NOT NULL,
    da                     INTEGER NOT NULL,
    a                      INTEGER NOT NULL,
    operazioni_rettificate INTEGER NOT NULL DEFAULT 0,
    applicato_il           TEXT NOT NULL,
    UNIQUE (strumento_id, data, da, a)
);

CREATE TABLE IF NOT EXISTS obiettivi_fonti (

    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    obiettivo_id  INTEGER NOT NULL REFERENCES obiettivi_risparmio(id) ON DELETE CASCADE,
    conto_id      INTEGER REFERENCES conti(id) ON DELETE CASCADE,
    strumento_id  INTEGER REFERENCES strumenti(id) ON DELETE CASCADE,
    CHECK ((conto_id IS NULL) <> (strumento_id IS NULL))
);

-- Radar: gli ultimi post letti su X per uno strumento (elenco in JSON), così la scheda si apre subito.
CREATE TABLE IF NOT EXISTS radar_post (
    strumento_id     INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    post             TEXT NOT NULL DEFAULT '[]',
    ora_scaricamento TEXT,
    errore           TEXT NOT NULL DEFAULT ''
);

-- Diario delle decisioni: regola e motivo di ogni decisione. Il nome dello strumento è copiato, così la
-- riga resta leggibile anche se la posizione viene eliminata (strumento_id diventa vuoto).
CREATE TABLE IF NOT EXISTS decisioni (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    data           TEXT NOT NULL,
    strumento_id   INTEGER REFERENCES strumenti(id) ON DELETE SET NULL,
    strumento_nome TEXT NOT NULL DEFAULT '',
    tipo           TEXT NOT NULL,
    regola         TEXT NOT NULL DEFAULT '',
    motivo         TEXT NOT NULL,
    creato_il      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS decisioni_data ON decisioni(data);

-- Note di correzione alle decisioni (versione 17): dal giorno dopo la decisione non si modifica più, si aggiungono note datate.
CREATE TABLE IF NOT EXISTS decisioni_note (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    decisione_id INTEGER NOT NULL REFERENCES decisioni(id) ON DELETE CASCADE,
    testo        TEXT NOT NULL,
    creato_il    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS decisioni_note_decisione ON decisioni_note(decisione_id);

-- Soglie dal carico (versione 11): livelli di acquisto, vendita o rilettura della tesi espressi in % dal carico
-- medio in euro (con segno, per esempio 50 = +50%, -30 = -30%). Si ricalcolano da soli quando il carico cambia.
CREATE TABLE IF NOT EXISTS soglie_carico (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    azione       TEXT NOT NULL,
    pct          TEXT NOT NULL,
    quota        TEXT NOT NULL DEFAULT '',
    nota         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS soglie_carico_strumento ON soglie_carico(strumento_id);

-- Forchetta di valore equo (versione 11): utili (o ricavi) attesi per azione, nella valuta dello strumento, per un
-- multiplo basso e uno alto; `data` è il giorno della stima. Una riga per strumento.
CREATE TABLE IF NOT EXISTS valore_equo (
    strumento_id   INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    base           TEXT NOT NULL,
    multiplo_basso TEXT NOT NULL,
    multiplo_alto  TEXT NOT NULL,
    data           TEXT NOT NULL,
    fonte          TEXT NOT NULL DEFAULT '',
    affidabilita   TEXT NOT NULL DEFAULT '',
    utile_futuro   TEXT NOT NULL DEFAULT '',
    -- Versione 19: stima degli analisti (utile per azione) su cui poggia `base`, se `base` è un'altra cosa (una guidance,
    -- o il consenso meno uno sconto di prudenza). Il confronto con le stime di oggi si fa su questa; '' = si usa `base`.
    consenso_rif   TEXT NOT NULL DEFAULT '',
    -- Versione 20: trimestre in corso (secondo Yahoo) quando la forchetta è stata calcolata dall'app; se cambia, è uscita
    -- una trimestrale e la forchetta si ricalcola.
    trimestre_rif  TEXT NOT NULL DEFAULT ''
);

-- Scheda tesi (versione 12): la tesi scritta dall'utente per ogni posizione (perché cresce, cosa dà per scontato il
-- prezzo, cosa la smentisce), pre-mortem, tre scenari (JSON), stato e data della prossima rilettura. Una riga per strumento.
CREATE TABLE IF NOT EXISTS tesi (
    strumento_id       INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    stato              TEXT NOT NULL DEFAULT 'idea',
    perche             TEXT NOT NULL DEFAULT '',
    scontato           TEXT NOT NULL DEFAULT '',
    smentita_se        TEXT NOT NULL DEFAULT '',
    pre_mortem         TEXT NOT NULL DEFAULT '',
    nota               TEXT NOT NULL DEFAULT '',
    scenari            TEXT NOT NULL DEFAULT '{}',
    data_tesi          TEXT NOT NULL,
    prossima_rilettura TEXT NOT NULL DEFAULT ''
);

-- Checklist dei numeri (versione 13): i dati dei bilanci inseriti dall'utente (numeri come testo decimale, vuoto = non
-- inserito; milioni nella valuta del bilancio) e quattro spunte. Una riga per strumento. I controlli si calcolano al volo.
CREATE TABLE IF NOT EXISTS checklist (
    strumento_id         INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    crescita_pct         TEXT NOT NULL DEFAULT '',
    roic_pct             TEXT NOT NULL DEFAULT '',
    fcf_mln              TEXT NOT NULL DEFAULT '',
    sbc_mln              TEXT NOT NULL DEFAULT '',
    ricavi_mln           TEXT NOT NULL DEFAULT '',
    cap_mln              TEXT NOT NULL DEFAULT '',
    debito_netto_mln     TEXT NOT NULL DEFAULT '',
    ebitda_mln           TEXT NOT NULL DEFAULT '',
    diluizione_pct       TEXT NOT NULL DEFAULT '',
    fcf_in_miglioramento INTEGER NOT NULL DEFAULT 0,
    capex_spiegato       INTEGER NOT NULL DEFAULT 0,
    allarme_contabile    INTEGER NOT NULL DEFAULT 0,
    allarme_azioni       INTEGER NOT NULL DEFAULT 0,
    data                 TEXT NOT NULL,
    fonte                TEXT NOT NULL DEFAULT ''
);

-- Brief del giorno (versione 16): una istantanea al giorno (patrimonio, posizioni, voci di «Cosa fare oggi», limiti)
-- per dire «cosa è cambiato dall'ultima volta». `contenuto` è un testo JSON; se ne tengono gli ultimi 60 giorni.
CREATE TABLE IF NOT EXISTS brief_istantanee (
    data       TEXT PRIMARY KEY,
    creato_il  TEXT NOT NULL,
    contenuto  TEXT NOT NULL
);
-- Stime degli analisti (versione 18): ultima stima scaricata da Yahoo per strumento (utile per azione e ricavi attesi
-- dell'anno di riferimento, numero di analisti, giorno dello scarico). Una riga per strumento; si sovrascrive a ogni scarico.
CREATE TABLE IF NOT EXISTS stime_analisti (
    strumento_id INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    giorno       TEXT NOT NULL,
    periodo      TEXT NOT NULL,
    fine         TEXT NOT NULL DEFAULT '',
    utile        TEXT NOT NULL DEFAULT '',
    ricavi       TEXT NOT NULL DEFAULT '',
    analisti     INTEGER NOT NULL DEFAULT 0,
    trimestre    TEXT NOT NULL DEFAULT '',     -- fine del trimestre in corso secondo Yahoo (cambia dopo una trimestrale)
    analisti_ricavi INTEGER NOT NULL DEFAULT 0, -- analisti che hanno stimato i ricavi (versione 21): contano per i titoli in perdita
    azioni       TEXT NOT NULL DEFAULT ''       -- azioni in circolazione secondo Yahoo (versione 21): servono ai ricavi per azione
);
-- Scelte del «valore equo semplice» nella scheda Controllo (versione 24): il P/E e il margine netto futuro scelti
-- dall'utente per un titolo. Una riga per strumento; un campo vuoto vuol dire «nessuna scelta».
CREATE TABLE IF NOT EXISTS controllo_scelte (
    strumento_id INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    pe           TEXT NOT NULL DEFAULT '',
    margine      TEXT NOT NULL DEFAULT '',     -- in %, per i titoli in perdita
    aggiornato   TEXT NOT NULL
);

-- Allarmi di prezzo scelti dall'utente (versione 25): più allarmi per titolo, anche per i titoli «da seguire».
-- `tipo` e `valore` sono spiegati in app/titoli/allarmi.py; `visto` = 1 dopo il tasto «Visto», torna 0 quando l'allarme si riarma.
-- Si aggiungono a stop, target e trailing stop dello strumento (colonne `soglia_*`), che restano come sono.
CREATE TABLE IF NOT EXISTS allarmi (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    tipo         TEXT NOT NULL,
    valore       TEXT NOT NULL DEFAULT '',
    nota         TEXT NOT NULL DEFAULT '',
    visto        INTEGER NOT NULL DEFAULT 0,
    creato_il    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS allarmi_strumento ON allarmi(strumento_id);

-- La mia tesi (versione 26, come le Narratives di Simply Wall St): testo libero per titolo, salvato a versioni datate.
-- `prezzo` e `valore_equo` sono quelli del giorno del salvataggio, nella valuta del titolo ('' = non noto).
-- `origine` = 'scheda_vecchia' per le versioni copiate dalla tabella `tesi` (che resta com'è).
CREATE TABLE IF NOT EXISTS tesi_versioni (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id   INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data           TEXT NOT NULL,
    storia         TEXT NOT NULL DEFAULT '',
    deve_succedere TEXT NOT NULL DEFAULT '',
    cambio_idea    TEXT NOT NULL DEFAULT '',
    prezzo         TEXT NOT NULL DEFAULT '',
    valore_equo    TEXT NOT NULL DEFAULT '',
    origine        TEXT NOT NULL DEFAULT '',
    creato_il      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS tesi_versioni_strumento ON tesi_versioni(strumento_id);

-- Multipli proposti (versione 20): concorrenti scelti per ogni titolo (valgono per il multiplo basso) e ultimo calcolo
-- dei multipli (basso dalla mediana dei concorrenti, alto dalla media del P/E atteso degli ultimi trimestri, con tetto).
-- Una proposta non cambia la forchetta salvata: la confronta e basta.
CREATE TABLE IF NOT EXISTS concorrenti (
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    simbolo      TEXT NOT NULL,
    PRIMARY KEY (strumento_id, simbolo)
);
CREATE TABLE IF NOT EXISTS multipli_proposti (
    strumento_id INTEGER PRIMARY KEY REFERENCES strumenti(id) ON DELETE CASCADE,
    giorno       TEXT NOT NULL,
    basso        TEXT NOT NULL DEFAULT '',
    alto         TEXT NOT NULL DEFAULT '',
    media        TEXT NOT NULL DEFAULT '',
    trimestri    INTEGER NOT NULL DEFAULT 0,
    concorrenti  TEXT NOT NULL DEFAULT '[]',
    nota         TEXT NOT NULL DEFAULT '',
    avvisi       TEXT NOT NULL DEFAULT '[]',     -- problemi dei concorrenti trovati dal controllo di salute (elenco JSON)
    metodo       TEXT NOT NULL DEFAULT 'pe'      -- 'pe' (utili attesi) oppure 'ps' (ricavi attesi, per i titoli in perdita; versione 21)
);

-- Storico delle forchette (versione 20): la forchetta com'era prima di ogni ricalcolo automatico, con il motivo.
CREATE TABLE IF NOT EXISTS valore_equo_storico (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id   INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data           TEXT NOT NULL,
    base           TEXT NOT NULL,
    multiplo_basso TEXT NOT NULL,
    multiplo_alto  TEXT NOT NULL,
    consenso_rif   TEXT NOT NULL DEFAULT '',
    fonte          TEXT NOT NULL DEFAULT '',
    sostituita_il  TEXT NOT NULL,
    motivo         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS valore_equo_storico_strumento ON valore_equo_storico(strumento_id);

-- Dividendi e cedole incassati (versione 22): importo netto in centesimi di euro, su uno strumento.
CREATE TABLE IF NOT EXISTS dividendi (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    data         TEXT NOT NULL,
    importo_cent INTEGER NOT NULL,
    nota         TEXT NOT NULL DEFAULT '',
    creato_il    TEXT NOT NULL,
    riferimento  TEXT NOT NULL DEFAULT '',
    comparto_id  INTEGER REFERENCES comparti(id) ON DELETE SET NULL      -- versione 27
);

-- Altri beni a valore stimato (versione 22): carte, videogiochi, TFR... Fuori dai conti e dagli investimenti.
CREATE TABLE IF NOT EXISTS beni (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         TEXT NOT NULL,
    categoria    TEXT NOT NULL DEFAULT '',
    valore_cent  INTEGER NOT NULL,
    data         TEXT NOT NULL,
    nota         TEXT NOT NULL DEFAULT '',
    creato_il    TEXT NOT NULL
);
-- ===== Versione 27: struttura patrimoniale, asset class multiple, obiettivi e qualità dei dati =====
-- Comparti: suddivisioni per strategia, intermediario o obiettivo. `cassa_id` è la cassa su cui si regolano
-- le sue operazioni (NULL = nessuna: acquisti e vendite non muovono liquidità registrata).
CREATE TABLE IF NOT EXISTS comparti (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    descrizione TEXT NOT NULL DEFAULT '',
    cassa_id    INTEGER REFERENCES conti(id) ON DELETE SET NULL,
    creato_il   TEXT NOT NULL
);
-- Le casse (i conti) usate da ogni comparto: un conto con un solo comparto è esclusivo, con più comparti è
-- condiviso, senza comparti è indipendente.
CREATE TABLE IF NOT EXISTS comparti_casse (
    comparto_id INTEGER NOT NULL REFERENCES comparti(id) ON DELETE CASCADE,
    conto_id    INTEGER NOT NULL REFERENCES conti(id) ON DELETE CASCADE,
    PRIMARY KEY (comparto_id, conto_id)
);
-- Aggregazioni: perimetri di analisi che combinano comparti e casse. `riserva_pct` = riserva di liquidità
-- del ribilanciamento, in % del patrimonio investito associato a ogni cassa.
CREATE TABLE IF NOT EXISTS aggregazioni (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    nome        TEXT NOT NULL UNIQUE COLLATE NOCASE,
    riserva_pct TEXT NOT NULL DEFAULT '1',
    creato_il   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS aggregazioni_membri (
    aggregazione_id INTEGER NOT NULL REFERENCES aggregazioni(id) ON DELETE CASCADE,
    comparto_id     INTEGER REFERENCES comparti(id) ON DELETE CASCADE,
    conto_id        INTEGER REFERENCES conti(id) ON DELETE CASCADE
);
-- Composizione di ogni strumento per asset class (azioni, obbligazioni, materie_prime, cripto, liquidita), in %.
CREATE TABLE IF NOT EXISTS strumenti_classi (
    strumento_id INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    classe       TEXT NOT NULL,
    pct          TEXT NOT NULL,
    PRIMARY KEY (strumento_id, classe)
);
-- Obiettivi del ribilanciamento: % per strumento, memorizzati per aggregazione (0 = tutto il patrimonio).
CREATE TABLE IF NOT EXISTS obiettivi_strumenti (
    aggregazione_id INTEGER NOT NULL,
    strumento_id    INTEGER NOT NULL REFERENCES strumenti(id) ON DELETE CASCADE,
    pct             TEXT NOT NULL,
    PRIMARY KEY (aggregazione_id, strumento_id)
);
-- Fasce del ribilanciamento per asset class (versione 28), memorizzate per aggregazione come gli obiettivi.
-- In % del patrimonio investito: zona verde tra verde_min e verde_max, rossa sotto rossa_min o sopra rossa_max,
-- gialla in mezzo. '' = limite non indicato.
CREATE TABLE IF NOT EXISTS fasce_classi (
    aggregazione_id INTEGER NOT NULL,
    classe          TEXT NOT NULL,
    rossa_min       TEXT NOT NULL DEFAULT '',
    verde_min       TEXT NOT NULL DEFAULT '',
    verde_max       TEXT NOT NULL DEFAULT '',
    rossa_max       TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (aggregazione_id, classe)
);
-- Riserva fissa di liquidità in euro (versione 29), memorizzata per aggregazione come gli obiettivi: nella simulazione
-- del ribilanciamento si toglie dalla liquidità usabile del perimetro, oltre alla riserva in %.
CREATE TABLE IF NOT EXISTS riserve_fisse (
    aggregazione_id INTEGER PRIMARY KEY,
    importo         TEXT NOT NULL
);
-- PAC mensile in euro (versione 30), memorizzato per aggregazione come gli obiettivi: la carta «PAC di questo mese»
-- lo divide secondo gli obiettivi (PAC normale) o come «Nuovi fondi / PAC» (PAC indirizzato).
-- Quota minima (versione 32): almeno quota_minima_pct del PAC va ogni mese allo strumento quota_minima_strumento_id,
-- anche quando il PAC è indirizzato altrove (NULL = nessuna quota minima).
CREATE TABLE IF NOT EXISTS pac_mensili (
    aggregazione_id           INTEGER PRIMARY KEY,
    importo                   TEXT NOT NULL,
    quota_minima_pct          TEXT,
    quota_minima_strumento_id INTEGER REFERENCES strumenti(id) ON DELETE SET NULL
);
-- Movimenti che si ripetono ogni mese (versione 33), per esempio il bonifico del PAC da una banca all'altra.
-- Non si registrano da soli: dalla data `prossima` compaiono nella carta «Da fare» con «Registra» (che crea il
-- trasferimento o il movimento) e «Salta»; tutte e due spostano `prossima` al mese dopo, nel giorno `giorno`
-- (o l'ultimo del mese, se è più corto). tipo: 'trasferimento' (da conto_id ad a_conto_id), 'entrata' o 'uscita'
-- (su conto_id). importo in euro, positivo, indicativo: si può correggere al momento di registrarlo.
CREATE TABLE IF NOT EXISTS ricorrenti (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo        TEXT NOT NULL DEFAULT 'trasferimento',
    conto_id    INTEGER NOT NULL REFERENCES conti(id) ON DELETE CASCADE,
    a_conto_id  INTEGER REFERENCES conti(id) ON DELETE CASCADE,
    importo     TEXT NOT NULL,
    descrizione TEXT NOT NULL DEFAULT '',
    giorno      INTEGER NOT NULL,
    prossima    TEXT NOT NULL,
    creato_il   TEXT NOT NULL
);
-- Perdite di partenza dello zainetto fiscale (versione 31): minusvalenze nate prima dei dati dell'app (per esempio
-- dal resoconto fiscale del broker), per comparto. gruppo: 'diversi' (titoli ed ETF) o 'cripto'. importo in euro, positivo.
CREATE TABLE IF NOT EXISTS perdite_di_partenza (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    comparto_id INTEGER NOT NULL REFERENCES comparti(id) ON DELETE CASCADE,
    anno        INTEGER NOT NULL,
    gruppo      TEXT NOT NULL DEFAULT 'diversi',
    importo     TEXT NOT NULL,
    nota        TEXT NOT NULL DEFAULT '',
    creato_il   TEXT NOT NULL
);
-- Segnalazioni sulla qualità dei dati: lo stato scelto dall'utente (aperta, verificata, archiviata) per ogni problema.
CREATE TABLE IF NOT EXISTS segnalazioni (
    chiave        TEXT PRIMARY KEY,
    stato         TEXT NOT NULL DEFAULT 'aperta',
    nota          TEXT NOT NULL DEFAULT '',
    aggiornata_il TEXT NOT NULL
);
-- Spese previste (versione 35): spese che si sanno in anticipo (vacanze, assicurazione, regali...). I soldi restano
-- sul conto `conto_id`; l'app calcola quanto dovrebbe essere già da parte oggi (da `gia_da_parte` all'importo, in modo
-- lineare dal giorno `dal` al giorno `data`) e lo toglie dalla liquidità usabile del perimetro che contiene il conto.
-- ripeti: '' (una volta) o 'annuale': con «Fatta» la spesa passa all'anno dopo (dal = vecchia data, già da parte = 0);
-- senza ripetizione si chiude (chiusa_il) e resta nell'archivio. importo e gia_da_parte in euro, testo decimale.
CREATE TABLE IF NOT EXISTS spese_previste (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    nome         TEXT NOT NULL,
    importo      TEXT NOT NULL,
    data         TEXT NOT NULL,
    dal          TEXT NOT NULL,
    gia_da_parte TEXT NOT NULL DEFAULT '0',
    conto_id     INTEGER NOT NULL REFERENCES conti(id) ON DELETE CASCADE,
    ripeti       TEXT NOT NULL DEFAULT '',
    chiusa_il    TEXT,
    creato_il    TEXT NOT NULL
);
"""
