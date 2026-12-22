# Guida per principianti: dove sta cosa

Questa guida serve a chi apre la cartella per la prima volta e vuole capire dove guardare.
Non serve sapere programmare per leggerla.

## 1. Come funziona, in breve

```
Tu (browser)  →  web/   →  app/api/   →  app/<argomento>/   →  dati/patrimonio.db
 schermate        pagina     le "porte"      i calcoli e le          il database
                  e script   del server      regole                  (i tuoi dati)
```

1. Nel browser vedi le schermate: sono i file di `web/`.
2. Quando premi un tasto, la pagina chiede qualcosa al server tramite `app/api/`.
3. L'API chiama i moduli di calcolo nelle cartelle di `app/` (portafoglio, titoli, ecc.).
4. I moduli leggono e scrivono il database in `dati/`.
5. I prezzi arrivano da fuori (Yahoo, Finnhub, ecc.) tramite `app/fornitori/`.

## 2. Le cartelle in cima

| Cartella o file | Cosa contiene | Si può toccare? |
| --- | --- | --- |
| `app/` | Il programma (Python). Vedi sezione 3. | Sì, con cautela |
| `web/` | L'interfaccia pronta all'uso: pagina, stile, font e lo script generato. `web/vue/` è generata: non si modifica a mano | Sì: le modifiche si vedono subito |
| `web-src/` | I sorgenti Vue: un componente per schermata, i componenti di base riutilizzabili e una finestra per file (mappa nella sezione «L'interfaccia in Vue» qui sotto). Si modificano qui e poi si lancia `npm run build` | Sì |
| `tests/` | I controlli automatici, in cartelle con gli stessi nomi di `app/` (più `generali/`) | Sì |
| `docs/` | Documentazione (questa guida, la guida alle schermate) | Sì |
| `dati/` | **Il tuo portafoglio vero** (database) | **No**, mai senza copia |
| `copie-codice/` | Vecchi zip di sicurezza del codice (non se ne fanno più: il passo indietro è git) | Non serve aprirlo |
| `.env` | Chiavi delle API | **No**, è privato |
| `avvia.bat` / `avvia.py` | Avvio dell'app con un clic | Basta usarlo |
| `prova.bat` / `prova.py` | Lancia tutti i test | Basta usarlo |
| `docs/manuale.md` | Manuale completo (lungo) | Da consultare |

## 3. Dentro `app/`

Ogni cartella raccoglie i file di un solo argomento.

### File sciolti (le fondamenta)
| File | A cosa serve |
| --- | --- |
| `main.py` | Crea il server e collega API e interfaccia |
| `__main__.py` | Avvio con `python -m app` |
| `config.py` | Legge le impostazioni dal file `.env` |
| `db/` | Il database, in tre file: `schema.py` (le tabelle), `migrazioni.py` (gli aggiornamenti dei dati vecchi), `connessione.py` (apertura e letture) |
| `util.py` | Piccole funzioni comuni: numeri, date, orari dei mercati |

### `api/`: le «porte» del server
Le «porte» sono raggruppate come il resto di `app/`: `portafoglio/` (panoramica, conti, movimenti, posizioni, profili, estratti, dati), `titoli/` (controllo), `rischio_e_timing/` (chiusure e grafico), `aggiornamenti/` (ricerca degli strumenti) e `sicurezza/` (copie e accesso); a parte `contabilita.py`, con le rotte `/api/v2/` di comparti, casse, Dashboard, movimenti e ribilanciamento. `promemoria.py` (carta «Da fare»: promemoria e PAC del mese) `ricorrenti.py` (movimenti che si ripetono ogni mese, con «Registra» e «Salta») e `pac.py` («Registra il PAC»: proposta per la finestra e acquisti del mese tutti insieme) `interessi.py` (interessi dei conti: attesi, incassati, registrazione) e `spese.py` (spese previste: aggiungi, modifica, «Fatta») hanno anch'esse rotte `/api/v2/`. `comuni.py` ha le funzioni usate da più porte. Qui non ci sono i calcoli: l'API riceve la richiesta, chiama i moduli giusti e risponde.

### `fornitori/`: da dove arrivano i prezzi
`yahoo`, `finnhub`, `twelvedata`, `kraken`, `coingecko`, `bce` (cambi), `sec` (bilanci USA).

### `sicurezza/`: protezione e copie
| File | A cosa serve |
| --- | --- |
| `accesso.py` | Password per entrare dal telefono (dal PC non serve) |
| `protezione.py` | Accetta solo richieste dal tuo computer e dall'app |
| `copie.py` | Copie di sicurezza del database e ripristino; copia fuori dal PC e sua prova in sola lettura (`prova_esterna`, rotta `/api/copia-esterna/prova`) |
| `cestino.py` | Tiene per qualche minuto ciò che elimini, per il tasto «Annulla» |

### `contabilita/`: comparti, casse e indicatori (versione 27)
| File | A cosa serve |
|---|---|
| `struttura.py` | Comparti, casse, aggregazioni e perimetri di analisi |
| `motore.py` | Ricostruzione giorno per giorno di posizioni (per strumento e comparto), casse e flussi; valorizzazione |
| `indicatori.py` | TWRR, MWRR, profitto/perdita, carico, plusvalenze, allocazione, periodi |
| `obbligazioni.py` | Date delle cedole, convenzioni dei giorni e rateo |
| `ribilancia.py` | Ribilanciamento sugli obiettivi per strumento (nuovi fondi o vendite e acquisti) e fasce per asset class con la zona verde, gialla o rossa |
| `qualita.py` | Problemi nei dati e stato delle segnalazioni |
| `fisco.py` | Tasse stimate: plusvalenze e minusvalenze per anno e per comparto, zainetto con le scadenze, bollo dell'anno, costi dell'anno: TER dei fondi in euro, bollo e commissioni (rotta `/api/v2/fisco`) |
| `classi.py` | Asset class e composizione predefinita degli strumenti |
| `interessi.py` | Interessi dei conti: attesi mese per mese (saldo giornaliero × tasso / 365, netti o lordi), incassati, da registrare in «Da fare», avviso sul tasso garantito; rotta `/api/v2/interessi` |
| `rischio.py` | Rischio e confronto della parte investita: volatilità (giorni di borsa × √252), calo massimo, peggior giorno e mese, riferimento con gli stessi importi negli obiettivi del perimetro senza ribilanciare; rotta `/api/v2/rischio` |
| `chiusura.py` | Chiusura del mese chiuso: lista di controllo (estratti per conto, controllo col broker, resoconto, fasce, TER, copia esterna) che si spunta da sola; giorno di importazione degli estratti e voci segnate a mano in `impostazioni`; rotte `/api/v2/chiusura` e `/chiusura/segna`, riga in `v2/DaFare.vue` |
| `dichiarazione.py` | Promemoria per la dichiarazione dei redditi dell'anno chiuso: tre voci da segnare a mano (resoconto fiscale il broker, quadro RW, anni prima del 30/1/2025), salvate in `impostazioni`; rotte `/api/v2/dichiarazione` e `/dichiarazione/segna`, carta in `v2/Tasse.vue` e riga in `v2/DaFare.vue` da aprile a ottobre |
| `quadratura.py` | Controllo col broker: quantità di ogni strumento (comparti sommati) e saldo di ogni conto secondo l'app contro quelli scritti dall'utente, tolleranza di mezza ultima cifra, ultimo controllo in `impostazioni`; rotte `/api/v2/quadratura`, carta `v2/ControlloBroker.vue` in Strumenti |
| `proiezione.py` | Proiezione a 30 anni in tre scenari (rendimento costante, PAC mensile, liquidità al tasso netto dei conti, euro di oggi, mese in cui si raggiunge una cifra, peso dei costi correnti TER + bollo per orizzonte in `costi_correnti`); tassi e inflazione in `impostazioni`; rotte `/api/v2/proiezione` e `/proiezione/impostazioni` |
| `categorie.py` | Categorie dei movimenti: regole «se la descrizione contiene… → categoria» salvate in `impostazioni` (`categorie_regole`), usate all'importazione degli estratti e sui movimenti nuovi (`comuni.inserisci_movimento`), applicabili a quelli salvati; riepilogo «spese e risparmio» per il resoconto; movimenti senza categoria (anche per la chiusura del mese) e regole suggerite dalle loro descrizioni (`suggerimenti`); rotte `/api/v2/categorie` e `/api/v2/movimenti/{id}/categoria`, carta `v2/CategorieRegole.vue` in Movimenti |
| `resoconto.py` | Resoconto di un mese (variazione del patrimonio scomposta, TWRR e riferimento, operazioni e PAC, entrate e uscite dei conti con spese per categoria e risparmio, mesi di autonomia della liquidità con l'obiettivo del fondo di emergenza (`autonomia_obiettivo_mesi` in `impostazioni`, rotta `POST /api/v2/autonomia/obiettivo`), interessi, strumenti migliori e peggiori, asset class a fine mese, spese previste e Da fare per i mesi recenti, giorni stimati) con le cifre principali del mese prima (`mese_prima`); non salva nulla; rotta `/api/v2/resoconto`, scheda `v2/Resoconto.vue` |
| `resoconto_anno.py` | Resoconto di un anno, fatto con le parti di `resoconto.py`: variazione e TWRR del periodo, una riga per mese, spese per categoria, redditi e costi (commissioni delle operazioni), strumenti migliori e peggiori, asset class a fine anno; anno parziale indicato; rotta `/api/v2/resoconto-anno`, scheda `v2/ResocontoAnno.vue` (scelta Mese / Anno nella scheda Resoconto) |
| `spese.py` | Spese previste (dati v35): quanto dovrebbe essere già da parte oggi (lineare fino alla data) e quanto al mese, totale per le casse di un perimetro (tolto dalla liquidità usabile in `struttura.perimetro` e `ribilancia.simula`), conti scoperti, spese vicine per «Da fare» |
| `andamento.py` | Andamento per strumento su tutto il patrimonio: posseduti (valore, guadagno, prezzi di 3 mesi) e venduti (risultato realizzato); rotta `/api/v2/andamento-strumenti` |

### `portafoglio/`: i tuoi soldi
| File | A cosa serve |
| --- | --- |
| `calcoli.py` | Carico medio, valori in euro, variazione di oggi, totale |
| `storico.py` | Valore del patrimonio giorno per giorno |
| `regole.py` | Ruoli delle posizioni, parametri di calcolo (aliquote, commissioni, spread) e avviso di pareggio delle azioni singole |
| `extra.py` | Paese, settore e nota di ogni posizione e ripartizione per paese e settore (Dashboard → «Paesi e settori») |
| `profili.py` | Paese e settore compilati da soli |
| `frazionamenti.py` | Registrare uno split e correggere le operazioni passate |
| `costi.py` | Lettura del TER scritto nella modifica dello strumento |
| `fisco.py` | Stima dell'imposta se vendessi oggi (serve al «netto se vendessi oggi» della scheda) |
| `rendimento.py` | Rendimento della singola posizione e confronto con l'ETF All-World (scheda → «Rendimento e confronto») |
| `csv_io.py` | Esportazione e importazione CSV |
| `estratti.py` | Importazione degli estratti conto (Broker Demo, BancaDemo); con un estratto BancaDemo vecchio (movimenti più recenti sul conto) il saldo non si allinea |
| `cartella_estratti.py` | Cartella degli estratti (dal 2/12/2026): cerca nella cartella scelta (`impostazioni`, `estratti_cartella`) gli estratti degli ultimi 45 giorni che porterebbero qualcosa di nuovo; «Ignora» in `estratti_ignorati`; rotte `/api/estratti/cartella` in `api/portafoglio/estratti.py`, righe in `v2/DaFare.vue`, scelta in `Dati.vue` |

### `titoli/`: analisi di una singola azione
| File | A cosa serve |
| --- | --- |
| `bilanci_sec.py` | Bilanci degli ultimi 12 mesi dai documenti SEC |
| `controllo.py` | Schermata «Controllo»: i sei passi del video (ricavi, utile vero, bilancio, flusso di cassa, P/E e PEG). Solo calcolo, senza regole; vale anche per una sigla non in portafoglio (`/api/controllo/sigla/{sigla}`, sola lettura); la rotta è `api/titoli/controllo.py`, le pagine sono `web-src/src/componenti/Controllo.vue` e la cartella `controllo/` |
| `valore_equo_semplice.py` | Blocco «Simulazione a PEG 1» / «Valore equo» in fondo al Controllo: utile atteso × P/E del PEG 1 (uguale alla crescita attesa); per i titoli in perdita, il P/E sugli utili futuri a un certo margine. Salva il margine di ogni titolo nella tabella `controllo_scelte` (la colonna `pe` non si usa più) (rotta `PUT /api/controllo/{id}/scelte`); la pagina è `controllo/ControlloValoreEquo.vue` |
| `peg_valore_teorico.py` | Blocco «PEG e valore teorico» del Controllo (titoli simili e target price degli analisti) |
| `bilanci_yahoo.py` | Bilanci da Yahoo (non ufficiali) per le società che non depositano alla SEC: europee e molti ADR |
| `aggiornamento_giornaliero.py` | Aggiornamento di ogni giorno delle stime degli analisti |
| `stime.py` | Stime degli analisti (da Yahoo), usate dal Controllo come riserva quando Yahoo non risponde |

### `rischio_e_timing/`: rischio e andamento dei prezzi
| File | A cosa serve |
| --- | --- |
| `timing.py` | Archivio delle chiusure giornaliere (serve ai grafici e alla serie giornaliera della Dashboard) |
| `grafico.py` | Grafico del prezzo con medie a 50 e 200 giorni |
| `rischio.py` | Inizio del possesso e avviso se lo storico delle chiusure è vecchio, usati dal grafico (il trailing stop non si usa più) |

### `aggiornamenti/`: informazioni dal mondo esterno
| File | A cosa serve |
| --- | --- |
| `mercato/` | Aggiornamento di prezzi e cambi, ricerca strumenti: una cartella con un file per compito (`costanti`, `funzioni`, `stato`, `diffusione`, `ciclo`, `prezzi`, `cambi`, `ricerca`) e `centrale.py` che li unisce. Si legge in quest'ordine |

## 4. «Se voglio cambiare X, guardo in Y»

| Voglio cambiare… | Guardo in… |
| --- | --- |
| L'aspetto (colori, spazi) | `web/stile.css` |
| Il testo o l'ordine di una schermata | `web-src/src/componenti/` (un file per schermata; l'intestazione e il menu sono in `App.vue`) |
| Una finestra di modifica (campi, titolo, pulsanti) | `web-src/src/componenti/finestre/` (un file per finestra: `FinestraConto.vue`, `FinestraMovimento.vue`…) |
| Un pezzo che si ripete (pulsante, carta, icona, campo) | `web-src/src/componenti/base/` (si cambia in un posto e vale ovunque) |
| Cosa succede quando premo un tasto (salvare, eliminare, aprire una scheda) | `web-src/src/logica/` (un file per argomento: contabilita per le schermate nuove, conti, operazioni, posizioni, csv…) |
| Come si scrivono euro, percentuali e date; come si parla con il server | `web-src/src/logica/` (formati.js, server.js, collegamento.js: lettura dei dati e ascolto del server) |
| Un calcolo (indicatori, ribilanciamento, rendimento di una posizione) | il file giusto in `app/contabilita/` o `app/<argomento>/` |
| Una risposta del server | `app/api/` |
| La fonte dei prezzi | `app/fornitori/` |
| Un campo del database | `app/db/` (schema.py, migrazioni.py) (serve una migrazione) |

## L'interfaccia in Vue (mappa di `web-src/src/`)

| Dove | Cosa c'è |
| --- | --- |
| `App.vue`, `main.js` | La pagina (intestazione, menu) e l'avvio |
| `componenti/v2/` | Le schermate del menu: `Cruscotto` (Dashboard, con `PaesiSettori` e `GraficoV2`), `Movimenti`, `Ribilanciamento` (con `PacDelMese`, la carta «PAC di questo mese», usata anche dalla Dashboard), `Strumenti` (scheda «In portafoglio») e `Storico` (venduti e mai comprati), con `AnagraficaStrumento` nella riga aperta, `Quotazioni`, `Comparti`, `Archivio`; `SceltaPerimetro` (scelta di perimetro e periodo) e `Riavvia` (avviso se il server è vecchio) |
| `componenti/` | `Liquidita` (Casse), `Investimenti` (la scheda di una posizione), `Controllo`, `Dati`; il grafico `GraficoPrezzo`; `CampiOperazione` (i campi dell'operazione); `Finestre.vue` |
| `componenti/controllo/` | I pezzi della schermata Controllo, uno per file |
| `componenti/base/` | I mattoni riutilizzabili, ognuno con un esempio d'uso in testa al file: `Icona`, `Pulsante`, `Carta`, `RigaDati`, `Segmenti`, `Campo`, `CampoScelta`, `ErroreModulo`, `Aiuto`, `NumeroAnimato`, `Minigrafico` (linea di prezzi senza assi). Usano le stesse classi di `web/stile.css` |
| `componenti/finestre/` | Una finestra di modifica per file (`FinestraConto`, `FinestraSaldo`, `FinestraMovimento`, `FinestraTrasferimento`, `FinestraNuova`, `FinestraOperazione`, `FinestraPrezzo`, `FinestraFrazionamento`, `FinestraStrumento`, `FinestraProfilo`, `FinestraEstratto`, `FinestraRipristino`, `FinestraPassword`, `FinestraCopiaEsterna`, `FinestraImporta`, e `FinestraV2` per operazioni, trasferimenti di titoli, strumenti, comparti e aggregazioni, che apre anche `FinestraPac`, la finestra «Registra il PAC»). `FinestraModulo.vue` è lo scheletro comune (titolo, errore, «Annulla/Salva»); `direttive.js` mette il cursore nel primo campo |
| `componenti/Finestre.vue` | Solo l'elenco delle finestre (se ne mostra una in base a `app.modale.tipo`), più la conferma e gli avvisi (toast) |
| `logica/` | Lo stato (`app.js`) e un file per argomento: conti, operazioni, moduli, formati, collegamento col server… |
| `grafici/` | Colori e adattamento dei grafici Chart.js |

Regola pratica: se una cosa compare in più schermate, va in `componenti/base/`; se riguarda una sola finestra, nel suo file in `componenti/finestre/`.

`Carta` con `piegabile` e una `chiave` (per esempio `<Carta titolo="Movimenti" piegabile chiave="conti-movimenti">`) sul telefono parte chiusa e ricorda la scelta in `localStorage` (`piega:<chiave>`); sul computer resta aperta.

## 5. Comandi utili

Per l'interfaccia in Vue (serve Node.js, già installato): `cd web-src`, poi `npm run build`. Il risultato finisce in `web/vue/`, che resta nel repository: per usare l'app Node non serve.


| Cosa | Come |
| --- | --- |
| Avviare l'app | doppio clic su `avvia.bat` |
| Provare tutto | doppio clic su `prova.bat` (dice «Tutto a posto: N test passati») |
| Provare senza toccare i dati veri | `python -m app --db <copia> --porta 8011` |

## 6. Regole d'oro

- Non modificare `dati/` e `.env` senza una copia.
- Dopo una modifica al codice Python riavvia l'app; le modifiche a `web/` si vedono subito.
- Prima di cambiare molte cose lo stato di partenza deve essere già committato in git; poi si committa a ogni passo con i test passati.
