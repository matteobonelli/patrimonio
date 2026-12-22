# Guida all'interfaccia di Patrimonio

Documento di consultazione: spiega, schermata per schermata, cosa mostra l'app, da dove vengono i dati e come si usa.
Per installazione, chiavi API, prezzi, copie di sicurezza e problemi frequenti vedi il [manuale](manuale.md); questa guida riguarda solo l'interfaccia (sorgenti in `web-src/`, costruita in `web/vue/app.js`).

> **Riscritta il 29/11/2026**, dopo la pulizia del menu, leggendo i sorgenti di `web-src/src/componenti/`. Le schermate *Home, Investimenti (elenco), Analisi, Allocazione* e le carte di obiettivi di risparmio, dividendi, altri beni, costi, imposte, proiezione, prova di stress, promemoria e avvisi di stop e target **non esistono più**. Se aggiungi o sposti una carta, aggiorna anche questa guida.

## Indice

1. [Struttura generale](#1-struttura-generale)
2. [Elementi sempre presenti](#2-elementi-sempre-presenti)
3. [Dashboard](#3-dashboard)
4. [Movimenti](#4-movimenti)
5. [Ribilanciamento](#5-ribilanciamento)
6. [Strumenti](#6-strumenti)
7. [Conti e impostazioni](#7-conti-e-impostazioni)
8. [Finestre di inserimento](#8-finestre-di-inserimento)
9. [Glossario](#9-glossario)
10. [Percorsi tipici](#10-percorsi-tipici)

---

## 1. Struttura generale

L'app è una pagina unica con **cinque voci** nel menu (a sinistra; su telefono, nella barra in basso, con tutte e cinque le voci; l'occhio per nascondere gli importi sta nella testata) più l'icona **Dati** in alto a destra. Le voci *Strumenti* e *Conti e impostazioni* raggruppano più schermate, scelte con la fila di schede in cima.

| Voce | Schede | A cosa serve |
| --- | --- | --- |
| **Dashboard** | — | Indicatori del perimetro nel periodo: valore, capitale versato, rendimenti, allocazione, posizioni, casse. |
| **Movimenti** | — | Tutte le operazioni e i movimenti di cassa, con filtri; da qui si registra quasi tutto. |
| **Ribilanciamento** | — | Obiettivi per strumento, fasce per asset class, riserva di liquidità e simulazione degli ordini. |
| **Strumenti** (prima «Titoli») | In portafoglio · Storico · Quotazioni · Controllo azioni | Strumenti posseduti con il loro andamento, venduti e candidati, scheda di ogni posizione, prezzi e loro stato, controllo di un'azione sui bilanci. |
| **Conti e impostazioni** | Conti (prima «Casse») · Comparti · Archivio · Dati | Conti e saldi, comparti e aggregazioni, qualità dei dati e strumenti di manutenzione. |
| **Dati** (icona) | — | Aspetto, CSV, estratti conto, pagina da condividere, accesso dal telefono, copie di sicurezza (gli stessi strumenti sono anche in fondo ad *Archivio*). |

Principi da ricordare:

- **L'app non invia mai ordini.** La simulazione del ribilanciamento propone, non esegue.
- **Colori** (dal 30/11): rosso e verde solo su guadagni e perdite degli investimenti (valore complessivo, profitto, plusvalenze, guadagno per titolo). In Movimenti e nei Conti le uscite sono in testo normale con il segno meno e le entrate in verde; TWRR, MWRR, la % per titolo e la riga «Oggi» sono neutri. Un saldo di conto sotto zero resta rosso.
- **Quasi tutto ciò che vedi è un calcolo** sui saldi, sulle operazioni e sui prezzi che l'app ha. Ogni indicatore dice se è *disponibile*, *stimato* o *non disponibile*; le stime (valore equo, rendimenti) lo dicono in una nota.
- **Gli importi sono in euro.** Per i titoli in altra valuta l'app converte con il cambio del giorno (o con quello che scrivi nell'operazione).
- **Acquisti e vendite muovono la cassa del comparto** (dati versione 27): l'acquisto toglie controvalore, rateo, commissioni e imposte; la vendita aggiunge il ricavato netto.
- **Perimetro**: in Dashboard, Movimenti e Ribilanciamento si sceglie in alto cosa guardare (un comparto, un'aggregazione o *Tutto il patrimonio*).

## 2. Elementi sempre presenti

### Testata (in alto)

- **Stato della rete** (pallino + testo): «Aggiornato alle HH:MM» se tutto va bene; se il collegamento si interrompe compare l'ora dei dati che stai vedendo e l'app riprova da sola.
- **Aggiorna adesso** (frecce): chiede subito nuovi prezzi invece di aspettare il ciclo automatico.
- **Nascondi gli importi** (occhio): sostituisce le cifre con «••••»; restano visibili segno, colore e percentuali. La scelta si ricorda in questo browser.
- **Dati** (icona): apre la schermata Dati.
- **Tema** (sole/luna): ciclo tra *Come il dispositivo*, *Chiaro* e *Scuro*. Il chiaro ha fondo grigio chiaro, carte bianche e accento verde petrolio; lo scuro (dal 30/11 più profondo) ha fondo quasi nero, carte antracite e accento verde petrolio intenso.
- Accanto a *Conti e impostazioni* un **contatore** rosso dice quanti problemi gravi aperti ci sono nella qualità dei dati.

### Fascia degli avvisi

Sotto la testata compaiono l'avviso di **pareggio** di un'azione singola (il guadagno in euro, tolta la commissione di vendita, è tornato almeno a zero), con **Visto** che lo chiude, e l'avviso di **collegamento interrotto** quando i dati non sono freschi.

### Altro

- **Schermata di accesso**: compare solo se l'app è usata dal telefono e il server richiede la password (vedi Dati).
- **Finestre e avvisi a comparsa** (conferme, errori, annullamenti).
- **Spiegazioni «i»** (dal 01/12): la spiegazione compare in una nuvoletta sopra il contenuto, senza spostare la pagina. Col mouse si vede già al passaggio; il clic (o il tocco sul telefono) la tiene aperta. Si chiude con un altro clic sulla «i», con un clic fuori o con Esc; se ne vede una sola alla volta.
- **Carte richiudibili sul telefono** (dal 02/12): sotto 820 px di larghezza alcune carte lunghe partono chiuse e si aprono toccando il titolo o la freccia; l'app ricorda se le hai aperte o chiuse. Sono **Interessi dei conti** e **Movimenti** in Conti (che mostra i primi 20 movimenti, con «Mostra tutti») e, nel Resoconto, Acquisti e vendite, Entrate e uscite, Interessi, Strumenti del mese e Asset class. Sul computer sono sempre aperte.
- **Eliminazioni**: conti, comparti e posizioni chiedono sempre conferma perché si portano via movimenti e operazioni; per gli altri elementi compare un messaggio con **Annulla**.
- **Riavvia l'app**: se il server in esecuzione è più vecchio dell'interfaccia, le schermate nuove lo dicono e chiedono di riavviare con `avvia.bat`.

---

## 3. Dashboard

Schermata di apertura. In alto si scelgono **perimetro**, **periodo** (dall'inizio, 1/3/6 mesi, da inizio anno, 1/3/5 anni, personalizzato) e l'interruttore **Ratei inclusi** (obbligazioni tel quel o a corso secco).

- **Da fare** (dal 1/12, in cima): il PAC del mese finché non è registrato tutto (dal 2/12 con **Registra**, che apre la finestra *Registra il PAC*, vedi Ribilanciamento), i promemoria scaduti o dei prossimi 7 giorni (**Fatto**) e, dal 2/12, i **movimenti che si ripetono** arrivati alla scadenza (per esempio il bonifico del PAC): **Registra** apre data e importo già compilati, da correggere se la banca li ha spostati, e **Conferma** crea il trasferimento; **Salta** passa al mese dopo senza movimento. Dal 2/12 (dati versione 34) anche gli **interessi dei conti** arrivati e non registrati («Interessi di novembre · circa X €», per 15 giorni dal giorno dell'accredito): **Registra** apre data e importo stimato, da correggere con la cifra della banca, e crea un'entrata classificata come interessi; e l'avviso **tasso garantito fino al…** (da 14 giorni prima della fine, finché non scrivi un nuovo tasso con una data successiva) con **Aggiorna**, che apre il conto. Dal 2/12 anche gli **estratti nuovi** trovati nella cartella degli estratti (vedi Dati): «Nuovo estratto <conto>», con il nome del file, quando è stato scaricato e cosa porterebbe; **Importa** apre l'anteprima di sempre, **Ignora** non lo ripropone (torna se il file cambia). Se la cartella non si raggiunge, una riga lo dice. Dal 2/12 (dati versione 35) anche le **spese previste** scadute o dei prossimi 30 giorni, con quanto è da parte se non è tutto, e **Fatta** (vedi *Spese previste* in Conti). **Prossimi e nuovo** mostra i prossimi e il modulo per un nuovo promemoria. Senza niente da fare resta una riga sottile.
- Se nel periodo ci sono giorni con valori stimati o quotazioni mancanti, un avviso lo dice, con il pulsante **Qualità dei dati**.
- **Allocazione** (dal 30/11, sotto la testa; pesi **sul patrimonio investito**, con sotto la riga «Liquidità fuori dal calcolo»; la carta «Asset allocation» con la ciambella invece è **sul patrimonio totale, liquidità compresa**, e lo scrive sotto il titolo; compare se il perimetro ha fasce salvate in Ribilanciamento): una barra per asset class con le zone rossa, gialla, verde, gialla, rossa in tinte chiare, la linea scura del **peso di oggi** e quella tratteggiata dell'**obiettivo**; sotto il nome l'obiettivo e la **fascia verde scritta** (es. «verde 65–75 %», così la zona non si legge solo dal colore); a destra il peso e lo scarto in punti. Ogni barra ha la sua scala, ricavata dalle fasce. In alto lo stato («Tutto in verde», «Una classe in gialla», «Una classe in rossa, una in gialla»); sotto una classe fuori dal verde, cosa chiede la regola. In fondo il **PAC di questo mese** (normale o indirizzato, a gennaio anche il ribilanciamento annuale); toccandolo si apre il Ribilanciamento. Sostituisce l'avviso «Ribilanciamento da guardare/da fare» e la riga del PAC.
- **In cima** (dal 30/11): il **valore complessivo** grande, sotto la variazione nel periodo (profitto o perdita e TWRR), la riga **Oggi** (o «Ultimo giorno (gg/mm)»: variazione dell'ultimo giorno tolti versamenti e prelievi, neutra, senza rosso né verde) e la liquidità, accanto il grafico **Patrimonio e capitale apportato**. Se ci sono giorni stimati, una riga lo dice con il collegamento a *Qualità dei dati*.
- **Fila degli indicatori**: capitale netto versato e flussi, profitto o perdita, TWRR e MWRR (cumulati e annualizzati; sotto un anno l'annualizzato non si mostra: «Annualizzato tra N giorni»; una «i» spiega TWRR e MWRR), plus e minusvalenze sul carico, dividendi e realizzato, imposte attribuite e ratei. Un **asterisco** segna le cifre *stimate*; *non disponibile* resta scritto per esteso.
- **Chiusura del mese** (dal 2/12/2026, dentro *Da fare*): per tutto il mese una riga «Chiusura di <mese prima>» con quante voci sono fatte; **Apri** mostra la lista: importa l'estratto di ogni conto (fatto se importato da inizio mese; ogni importazione annota il giorno), controllo col broker (fatto se è di questo mese, dopo l'ultima importazione, e tutto tornava), dai una categoria ai movimenti (dal 2/12/2026: fatto quando nessuna entrata o uscita del mese chiuso è senza categoria; **Apri** porta in Movimenti), leggi il resoconto (**Leggi** apre la scheda Resoconto e la spunta), asset class tutte in zona verde, TER di tutti i fondi, copia esterna di non più di 3 giorni e provata con successo nel mese (dal 2/12/2026: se manca la prova, **Prova** la fa da lì). Le voci si spuntano da sole quando l'app vede la cosa fatta; **Fatto** le segna a mano (con «annulla»). Quando sono tutte fatte la riga sparisce fino al mese dopo.
- **Dichiarazione dei redditi** (dal 2/12/2026, dentro *Da fare*, da aprile a ottobre): riga «Dichiarazione dei redditi <anno prima>» finché le tre voci non sono segnate; **Apri** mostra la lista (scarica il resoconto fiscale dell'anno di Broker Demo; chiedi a il broker o a un commercialista se serve il quadro RW; controlla gli anni prima del 30/1/2025 se il conto è nato prima della sede italiana di il broker), con **Fatto**, «annulla» e **Fonti**, che apre la scheda Tasse. Le stesse voci sono nella carta della scheda Tasse.
- **Dove sono i tuoi soldi** (dal 2/12/2026, sotto la fila): collega i soldi versati (versamenti meno prelievi) a quello che hai oggi: titoli al prezzo pagato (il carico, commissioni comprese) più liquidità; la differenza viene da guadagni o perdite delle vendite, interessi, dividendi e cedole, imposte e, se serve, «altro» (commissioni e spese sui conti, rettifiche). Sotto: quanto valgono oggi i titoli rispetto al prezzo pagato e il risultato complessivo. Conta **sempre dall'inizio**, qualunque periodo sia scelto in alto. Sul telefono parte chiusa.
- **Analisi in sei schede** (dal 30/11; Proiezione e Resoconto dal 2/12; sotto la fila; l'ultima scelta resta in memoria): **Posizioni** (tabella e casse del perimetro; sul telefono un elenco a due righe: nome e valore, poi ticker, quantità, guadagno in euro e %), **Rendimenti** (TWRR e MWRR, allocazione storica), **Composizione** (asset allocation e Paesi e settori). **Tasse** (dal 30/11, stima di controllo: la cifra vera è quella del broker): *Guadagni e perdite realizzati* per anno e per comparto (guadagni di ETF e fondi, di azioni ed ETC, di cripto; perdite; zainetto usato; imposta stimata; imposte registrate nelle vendite); *Zainetto delle minusvalenze* (perdite ancora usabili, con la scadenza al 31/12 del quarto anno; quelle che scadono quest'anno sono segnalate; con **Perdite di partenza** aggiungi o togli le perdite nate prima dei dati dell'app, prese dal resoconto fiscale del broker: anno, tipo, importo ancora da usare); *Bollo stimato* dell'anno (0,2% su titoli, fondi e cripto al valore di oggi; 34,20 € sui conti correnti oltre 5.000 € di giacenza media; 0,2% sui conti deposito); *Costi dell'anno* (dal 2/12: per ogni ETF ed ETC posseduto il valore di oggi × il costo annuo **TER**, che non si paga a parte perché è già tolto dal prezzo; poi il bollo stimato, le commissioni scritte nelle operazioni dell'anno, che sono un dato vero, e il totale, con la cifra al mese e la percentuale dell'investito; un fondo senza TER ha il pulsante **Scrivi il TER**, che apre la sua scheda: il TER si scrive con la matita, prendendolo dalla scheda ufficiale del fondo). *Dichiarazione dei redditi* (dal 2/12: le tre voci della riga in Da fare, con le fonti; l'anno è quello chiuso, da novembre quello in corso; nessun calcolo, perché con IBAN italiano Broker Demo fa da sostituto d'imposta anche sulle cripto). Con il server di prima chiede di riavviare (le carte dei costi e della dichiarazione restano nascoste).
- **Patrimonio e capitale apportato**: grafico del valore contro i soldi messi.
- **Rendimenti cumulati: TWRR e MWRR**: grafico dei due rendimenti nel periodo.
- **Rischio della parte investita** (scheda Rendimenti, dal 2/12/2026; senza le casse): volatilità annua (rendimenti dei giorni di borsa × √252; il fine settimana di Bitcoin conta nel lunedì; servono almeno 20 giorni), calo massimo dal punto più alto (con le date e se è stato recuperato), peggior giorno e peggior mese, grafico del calo dal massimo. Con meno di un anno di storia avvisa che le cifre dicono poco.
- **Confronto con gli obiettivi** (per esempio «Confronto con 60/30/5/5»): gli stessi importi, negli stessi giorni, divisi secondo gli obiettivi del perimetro (o di «Tutto» se il perimetro non ne ha) e poi lasciati correre senza ribilanciare; le vendite tolgono dal riferimento in proporzione. Mostra parte investita, riferimento e differenza, con il grafico dei due valori e del denaro investito. Le casse restano fuori. Con il server di prima le due carte non compaiono.
- **Proiezione** (quinta scheda, dal 2/12/2026; sono ipotesi, non previsioni): il patrimonio del perimetro nei prossimi 30 anni in tre scenari di rendimento annuo costante (predefiniti prudente 2%, medio 4,5%, favorevole 6,5%: netti dei costi, cioè TER dei fondi e bollo, prima delle tasse sulle plusvalenze), con capitalizzazione mensile e versamento a fine mese. Partenza: investimenti e liquidità di oggi; la liquidità cresce al tasso netto di oggi dei conti (ritenuta del 26% tolta) e non riceve versamenti. **Euro di oggi / Euro di allora** sceglie se togliere l'inflazione (predefinita 2%, obiettivo della BCE). *Versamento mensile*: vuoto = il PAC salvato; una cifra scritta vale solo per la prova e non si salva. *Cifra da raggiungere*: per ogni scenario il mese in cui si arriva, in euro di oggi e di allora. Tabella a 5, 10, 20 e 30 anni con il denaro versato. Carta **Quanto pesano i costi** (dal 2/12/2026): i costi di ogni anno in % del valore dei titoli (TER dei fondi più bollo dello 0,2%, sui valori di oggi; commissioni escluse perché quelle dell'anno sono quasi tutte del primo caricamento) e, per ogni scenario a 5, 10, 20 e 30 anni, quanto avrebbero in più gli investimenti se i costi fossero zero; avviso se un fondo non ha il TER (il peso è allora più basso del vero). Sul telefono parte chiusa. Carta **Ipotesi**: i tre tassi e l'inflazione (tra −20 e 30); «Salva le ipotesi» compare solo se li cambi. Con il server di prima chiede di riavviare.
- **Resoconto** (sesta scheda, dal 2/12/2026): com'è andato un mese nel perimetro scelto; si apre sull'ultimo mese chiuso, le frecce ‹ › passano agli altri mesi con dati (il mese in corso è segnato come parziale). Non si salva nulla: si ricalcola ogni volta dai dati. Contiene: patrimonio a inizio e fine mese con la differenza divisa in *soldi versati meno soldi tolti* e *guadagno o perdita del mercato* (di cui prezzi, redditi, imposte); **Rendimento del mese** (TWRR) e differenza con il portafoglio di riferimento dei tuoi obiettivi; **Acquisti e vendite** con il PAC (eseguito o quanto manca, confrontato con il PAC salvato oggi); **Spese e risparmio** (dal 2/12/2026: entrate, spese e **risparmio del mese** con la percentuale sulle entrate; spese per categoria con la loro quota ed entrate per categoria; un rimborso riduce la spesa della sua categoria; interessi, dividendi e cedole sono entrate, imposte e commissioni spese; acquisti e vendite, giroconti e rettifiche non contano; quanti movimenti sono senza categoria, con il collegamento a Movimenti; i trasferimenti con conti fuori dal perimetro a parte); **Mesi di autonomia** (dal 2/12/2026: liquidità dei conti del perimetro a fine mese, o a oggi, divisa per la spesa media degli ultimi 3 mesi chiusi che l'app ha per intero, senza imposte e commissioni; dice su quali mesi è fatta la media e quanto pesano le spese senza categoria; con il server di prima la carta non compare. **Obiettivo del fondo di emergenza** (dal 2/12/2026): con **Scrivi un obiettivo** scegli quanti mesi di spese vuoi avere in liquidità (fino a 60, anche con un decimale; vale per tutti i perimetri); la carta lo traduce in euro con la stessa spesa media, mostra una barra con la percentuale e dice quanto manca o di quanto la liquidità lo supera; **Cambia l'obiettivo** o **Togli l'obiettivo**. È solo una misura, non sposta soldi); **Entrate e uscite dei conti** (senza acquisti, vendite e giroconti interni; le rettifiche di saldo a parte; elenco dei movimenti apribile); **Interessi dei conti** attesi e incassati; **Strumenti del mese** (i tre migliori e i tre peggiori in euro, con il movimento del prezzo); **Asset class** a fine mese con obiettivo e zona delle fasce di oggi; per l'ultimo mese chiuso e quello in corso anche **Spese previste** (quanto era da parte) e **Da fare** (promemoria e movimenti ricorrenti fino a fine mese corrente); in fondo quanti giorni hanno prezzi stimati o mancanti. **Confronto col mese prima** (dal 2/12/2026): nella tabella «Da dove viene la differenza» una seconda colonna con il mese precedente (anche la differenza del patrimonio), e sotto Rendimento, Acquisti e vendite, Entrate e uscite una riga con le cifre del mese prima; se in quel mese i dati partono a metà, è segnato «parziale». Non c'è se nel mese prima l'app non ha dati. **Stampa** stampa solo il resoconto (dalla finestra di stampa si può salvare come PDF). Con il server di prima chiede di riavviare.
- **Resoconto dell'anno** (dal 2/12/2026; nella scheda Resoconto, scelta **Mese / Anno** in alto, ricordata dal browser): com'è andato un anno nel perimetro scelto; si apre sull'anno in corso, le frecce ‹ › passano agli altri anni con dati. Se l'anno è in corso o i dati dell'app partono a metà, un avviso dice il periodo contato e il rendimento è quello del periodo, non annuo. Contiene: patrimonio di partenza e finale con la differenza scomposta come nel mese e il **rendimento (TWRR) del periodo**; **Mese per mese** (patrimonio a fine mese, versati, mercato, rendimento, entrate, spese e risparmio, con i mesi parziali segnati e una riga di totale; sotto, acquisti e vendite dell'anno); **Spese e risparmio dell'anno** per categoria; **Redditi e costi** (interessi, dividendi e cedole; imposte pagate; commissioni su acquisti e vendite); **Strumenti dell'anno** (tre migliori e tre peggiori); **Asset class** a fine periodo con le fasce di oggi; affidabilità dei prezzi. **Stampa** stampa solo il resoconto. Con il server di prima chiede di riavviare.
- **Asset allocation**: ripartizione per asset class, ad **anelli** o a **barre**.
- **Asset allocation storica**: come è cambiata la ripartizione nel tempo.
- **Paesi e settori**: su tutto il patrimonio investito (compare se almeno una posizione ha paese o settore; si scelgono nella scheda con «Profilo e nota»).
- **Posizioni**: tabella ordinabile; **Apri la scheda** porta alla scheda della posizione.
- **Casse del perimetro**: saldi delle casse incluse.

---

## 4. Movimenti

Nella colonna **Cassa**, per acquisti e vendite c'è la cassa del comparto su cui si regolano; un'operazione non regolata ha l'etichetta «non regolata». In alto il perimetro; sotto, nella stessa fila, i filtri a sinistra e i pulsanti a destra: **Operazione** in evidenza, gli altri nel menu **Altro** (dal 30/11; si chiude con Esc o con un clic fuori). Nelle tabelle (Movimenti, Strumenti) ogni voce sta su una riga; Modifica, Elimina e Scheda compaiono al passaggio del mouse (sul telefono restano sempre visibili). Sul telefono (sotto 600 px) i movimenti sono un elenco a due righe: descrizione e importo, poi data, tipo e cassa; comparto, quantità e prezzo stanno nel dettaglio che si apre toccando la riga. Anche le Fasce di Ribilanciamento diventano un blocco per classe con i quattro limiti etichettati. I pulsanti:

- **Operazione**: acquisto o vendita in un comparto (si regola sulla sua cassa).
- **Trasferimento di titoli**: sposta una posizione da un comparto a un altro con il suo costo di carico.
- **Movimento di cassa**: entrata, uscita, rettifica.
- **Trasferimento tra casse**: sposta denaro da un conto a un altro (due movimenti collegati, modificati ed eliminati insieme).
- **Nuovo strumento**: ricerca per ticker (USA) o sigla (Europa, non ISIN) e primo acquisto; «Non lo trovo» passa al prezzo manuale.
- **Importa estratto CSV**: porta ai Dati, all'importazione dell'estratto conto.

Filtri: **Cerca** (strumento, descrizione, ISIN), **Tipo** (operazioni, movimenti di cassa, dividendi fuori cassa) e **Comparto**. La tabella mostra data, tipo, strumento o descrizione, comparto, cassa, quantità, prezzo e importo, con matita e cestino per riga. Ogni movimento di cassa si può **classificare**, direttamente nella sua riga, (versamento, dividendo, cedola, interessi, imposta…) e attribuire a un comparto: così le imposte pagate da un'altra cassa pesano sul comparto giusto.

**Categorie delle spese** (dal 2/12/2026, carta in fondo a Movimenti): le regole «se la descrizione contiene… → categoria» (per esempio «pastofast» → *Cibo a domicilio*). Il confronto non bada a maiuscole e spazi; le regole si provano dall'alto in basso (frecce ↑ ↓) e vince la prima. Valgono solo per entrate e uscite dei conti (non per trasferimenti, acquisti e vendite, interessi, imposte, rettifiche) e riempiono solo una categoria vuota: quella scritta a mano resta. Si applicano da sole ai movimenti nuovi (scritti a mano, ricorrenti, importati dagli estratti BancaDemo e Broker Demo); per quelli già salvati la carta dice quanti riceverebbero una categoria (**Vedi quali**) e **Applica le regole a questi movimenti** la dà. La categoria di un singolo movimento si cambia aprendo la sua riga (campo **Categoria**; vuoto = nessuna); compare accanto alla descrizione e si può cercare con **Cerca**. Le regole stanno nelle impostazioni (nessuna migrazione dei dati). Con il server di prima la carta non compare. **Regole suggerite** (dal 2/12/2026): sotto le regole, le descrizioni dei movimenti senza categoria che nessuna regola prende, raggruppate (senza il prefisso del circuito come «SumUp *», senza città e Paese della carta e senza i codici che cambiano a ogni pagamento), con quanti movimenti, totale e ultimo giorno; prima quelle che si ripetono. Scrivi la categoria e premi **Aggiungi** (o Invio): la regola va in fondo all'elenco, poi **Salva le regole** e **Applica**. Le descrizioni generiche («Bonifico eseguito») non hanno suggerimenti: la categoria si dà dalla riga del movimento.

---

## 5. Ribilanciamento

Per il perimetro scelto in alto. Le spiegazioni fisse di ogni carta (obiettivi, PAC, simulazione, fasce, scenario, tasse stimate, zone, riserva, «Tutto subito o in N mesi») stanno dietro la «i» accanto al titolo (dal 30/11). Quando cambi obiettivi, fasce, PAC o riserva compare in fondo allo schermo la barra **Modifiche non salvate** con **Salva** (salva tutto insieme, come «Salva obiettivi»).

Ordine della pagina (dal 30/11): in alto **PAC di questo mese**, poi **Simulazione** (modalità, nuovi fondi, **Simula**), poi **Regole**, chiuse di solito con una riga di riepilogo (obiettivi per classe, fasce, PAC, riserva) e il pulsante **Modifica regole**; si aprono da sole se il totale degli obiettivi non fa 100 % o se ci sono modifiche non salvate. Dentro le Regole: obiettivi per strumento, fasce per asset class e la carta **PAC e riserva** (PAC mensile, riserva %, riserva fissa) con **Salva regole**.

- **Obiettivi per strumento** (nelle Regole): per ogni strumento il valore e l'obiettivo in %; le asset class si ricavano dagli strumenti. **Salva regole** li memorizza per il perimetro insieme a fasce, PAC e riserva.
- **PAC di questo mese** (sopra la Simulazione): il **PAC mensile** salvato per il perimetro, diviso secondo la regola. Tutto in verde → **PAC normale**, l'importo per strumento secondo gli obiettivi (per esempio 500 € con 60/30/5/5 → 350, 100, 25, 25). Una classe in gialla o in rossa → **PAC indirizzato**, cioè il PAC diviso come «Nuovi fondi / PAC» con i soli soldi del PAC, accanto al normale per confronto; con una rossa ricorda che servono anche PIC o vendita. A gennaio ricorda il ribilanciamento annuale. Sotto, **Liquidità oltre la riserva** (casse meno riserva; il PAC non la usa) e, se qualcosa è fuori dalla verde, **Per tornare in verde**: in quanti mesi di PAC indirizzato, a prezzi fermi, tutte le classi rientrano (fino a 24 mesi). Usa gli obiettivi, le fasce e il PAC **salvati**.
  - **Registra il PAC** (dal 2/12): apre una finestra con gli acquisti del mese già compilati come la carta (normale o indirizzato, quota minima compresa). In alto data (oggi) e comparto (quello dell'ultimo acquisto degli strumenti del PAC); per ogni strumento **importo**, **prezzo** (l'ultimo dell'app, nella valuta dello strumento), **quantità** (importo diviso prezzo, ricalcolata quando cambi importo o prezzo; se cambi la quantità si aggiorna l'importo) e **commissioni** (0). **Togli** leva una riga, **Aggiungi uno strumento** ne aggiunge una. In fondo il totale contro il PAC e la cassa da cui escono i soldi. **Registra** scrive tutti gli acquisti insieme: se una riga è sbagliata non entra niente. Se nel mese c'è già qualche acquisto, propone solo la parte che manca, divisa con le stesse proporzioni; se il PAC è già registrato tutto, lo dice e rimanda a *Operazione*. Le quantità sono stime: l'estratto conto di Broker Demo poi le corregge (vedi *Importa estratto conto*).
- **Simulazione**: modalità **Nuovi fondi / PAC** (solo acquisti, prima le classi più sotto peso) o **Vendite e acquisti**; importo dei nuovi fondi, **PAC mensile (€)** (si salva con gli obiettivi), **Riserva di liquidità (%)** e, dove serve, **Riserva fissa (€)** (si toglie dalla liquidità di tutte le casse del perimetro: è pensata per i conti di sola liquidità, come il fondo d'emergenza). **Simula** calcola spendendo **solo i nuovi fondi** scritti (più, in «Vendite e acquisti», l'incasso delle vendite): la liquidità delle casse non si tocca (scelta del 30/11).
- **Fasce per asset class**: quattro limiti in % del patrimonio investito (*Rossa sotto, Verde da, Verde a, Rossa sopra*; vuoto = non conta), salvati con gli obiettivi.
- **E se il mercato si muove?** (in cima ai risultati): un cursore da −50% a +50% muove il prezzo della parte azionaria (le altre classi restano ferme, gli strumenti misti si muovono per la loro quota di azioni) e rifà la simulazione: zone, ordini e riserva sono quelli dello scenario, segnalato da «Ipotesi: azionario …». La tabella Asset class mostra allora anche il peso di **Oggi**. **Torna a oggi** azzera. Serve a sapere prima cosa farai in un crollo o in un forte rialzo; i prezzi veri non cambiano. Se lo scenario manda una classe fuori dalla verde, sotto il cursore compare **Per tornare in verde** (mesi di PAC indirizzato con il PAC salvato).
- Risultati: riquadri con **Da investire** (i nuovi fondi, con la liquidità in cassa esclusa), **Da vendere** (con **tasse stimate** e netto) e stato della riserva («rispettata» o «scoperta di…»); **Ordini proposti** (strumento, acquisto o vendita, quantità, importo, rispettando il lotto minimo; sulle vendite **Tasse stimate**: plusvalenza a costo medio, 26 %, 33 % cripto, 12,5 % obbligazioni, zero sulle perdite; stima, senza zainetto fiscale); tabella per strumento e tabella **Asset class** (attuale, obiettivo, finale, scostamento e **Zona**: verde → PAC normale, gialla → PAC indirizzato sulla classe sotto peso, rossa sotto → PIC fino all'obiettivo, rossa sopra → vendita fino all'obiettivo o il versamento che servirebbe senza vendere; sotto la zona, **Prezzo se scende / se sale**: di quanto deve muoversi il prezzo della classe, con le altre ferme, per entrare in gialla o in rossa, calcolato dai prezzi di oggi); **Casse e riserva** (saldo, riserva, usabile, carenza di ogni cassa).
- **Tutto subito o in N mesi** (in fondo alla schermata): per un importo extra, come la tredicesima, scrivi **Importo extra**, **PAC mensile normale** e **In quanti mesi** (da 2 a 12), poi **Confronta**. La tabella mette a confronto il versamento unico (PAC più tutto l'extra) e i mesi della rata (PAC più extra diviso N): per ognuno i pesi delle classi dopo gli acquisti, lo **scarto max** dagli obiettivi, l'extra ancora liquido e, sotto, cosa comprare. Ogni mese compra come «Nuovi fondi / PAC» partendo dagli acquisti dei mesi prima; conta solo i soldi nuovi (non la liquidità già in cassa); prezzi fermi a oggi o allo scenario del cursore. Una frase in cima dice da che mese la rata porta i pesi dove li porta il versamento unico. Non dice quale scelta renderà di più.

È una simulazione sulle ultime chiusure, senza commissioni, imposte, spread o slippage. Nessun ordine viene eseguito.

---

## 6. Strumenti

### 6.1 In portafoglio

Dal 2/12/2026 solo gli strumenti che possiedi oggi, una riga per strumento sommando tutti i comparti (non dipende dal perimetro della Dashboard): quantità, ultimo prezzo con la sua data, carico, valore, guadagno in euro e in % (valore − carico, commissioni comprese: gli stessi numeri della tabella Posizioni della Dashboard con «Tutto il patrimonio») e **Ultimi 3 mesi**, un minigrafico del prezzo nella valuta dello strumento con la variazione in % (verde se sale, rosso se scende; «—» se mancano i prezzi, per esempio con i prezzi manuali). In fondo il totale. **Clic sulla riga** (o sulla freccia): data del primo acquisto, comparti, risultato già realizzato con vendite parziali, provenienza del prezzo e l'anagrafica (ISIN, ticker, tipo, valuta, mercato, moltiplicatore, fonte dei prezzi, asset class), con **Apri la scheda** e la matita che modifica l'anagrafica (anche lotto minimo, asset class miste in %, dati delle obbligazioni per il rateo automatico).

Sotto, la carta **Controllo col broker** (dal 2/12/2026): per ogni strumento la quantità secondo l'app (tutti i comparti sommati) e per ogni conto il saldo di oggi. Apri l'app del broker o della banca, scrivi accanto quello che vedi e premi **Confronta**: ogni riga dice «torna» oppure, in rosso, di quanto l'app ha in più (+) o in meno (−). Una differenza più piccola di metà dell'ultima cifra scritta non conta (chi scrive «0,88» perché il broker mostra due decimali non riceve un falso allarme), quindi conviene scrivere tutte le cifre. Le righe vuote non si confrontano. In cima l'esito dell'ultimo controllo con la data. Se una quantità non torna, di solito manca un'operazione (importa l'estratto o aggiungila) o c'è un frazionamento da registrare; se non torna un saldo, importa l'estratto del conto. Sul telefono parte chiusa; con il server di prima non compare.

### 6.2 Storico

Gli strumenti venduti del tutto, dal più recente: date del primo acquisto e dell'ultima vendita, **Investito** (acquisti, commissioni comprese), **Incassato** (vendite, al netto di commissioni e imposte), **Risultato** realizzato in euro e in % sull'investito (somma uguale al «Realizzato» della Dashboard insieme a quello delle vendite parziali). Clic sulla riga per l'anagrafica, come sopra. Sotto, **Mai comprati**: i candidati e gli strumenti registrati senza acquisti, con la matita.

### 6.3 Scheda di una posizione

Si apre da *In portafoglio*, *Storico* o dalla *Dashboard*; «Torna agli strumenti» riporta indietro.

**Testata e azioni**: nome, sigla, ISIN, tipo; **Acquisto** e **Vendita**; sotto «Altre azioni» (su telefono): **Aggiorna prezzo** (solo prezzo manuale), **Frazionamento** (rettifica quantità e prezzi dopo uno split), **Controllo** (azioni aperte: apre il Controllo su questo titolo), **Profilo e nota** (paese, settore, nota libera), matita (nome, sigla, ISIN, tipo, TER, ruolo, quotazione europea alternativa) e cestino (elimina la posizione, con conferma). Se il prezzo non è disponibile compare un avviso con **Passa al prezzo manuale**.

| Riquadro | Cifre |
| --- | --- |
| **Valore** | Valore di adesso (con % del patrimonio), guadagno o perdita, variazione giornaliera con nota sulla seduta |
| **Prezzo** | Prezzo attuale (stato e orario), prezzo medio di carico (commissioni comprese), cambio EUR/valuta se non è in euro |
| **Posizione** | Quantità (o valore nominale per le obbligazioni), costo di carico, già realizzato con le vendite |

**Rendimento e confronto**: guadagno sugli importi messi, **netto se vendessi oggi** (stima con aliquote e commissioni dei parametri) e confronto con l'indice mondiale (MNDO) negli stessi giorni e per gli stessi importi.

**Andamento del prezzo**: chiusure giornaliere con la linea tratteggiata del prezzo medio di carico; il selettore sceglie il periodo.

**Operazioni**: Data · Tipo · Quantità · Prezzo · Commissioni · Cambio (se in valuta) · Controvalore, con matita e cestino.

**Frazionamenti registrati** e **Prezzi inseriti a mano** compaiono solo quando servono.

### 6.4 Quotazioni

Per ogni strumento: fonte, ultimo prezzo, stato (aggiornato, in ritardo, non disponibile, manuale), provenienza, ultima chiusura, storico disponibile e **copertura** dello storico nei periodi in cui l'hai posseduto. **Aggiorna i prezzi adesso** chiede nuovi prezzi; **Prezzo** inserisce un prezzo manuale.

### 6.5 Controllo azioni

Le **sei domande** da farsi su un'azione, una sotto l'altra. Vale per le azioni (per ETF e cripto dice che il controllo non è disponibile). I numeri vengono dai **bilanci depositati alla SEC** o, per le società che non ci depositano (europee, molti ADR), dai **bilanci di Yahoo**, non ufficiali; le **stime degli analisti** vengono da Yahoo, con l'ultima stima salvata come riserva.

- In alto si sceglie il titolo; **Rileggi** rifà il calcolo. La casella «Controlla un'altra azione USA» apre la scheda di una sigla che non possiedi (in sola lettura).
- **Riepilogo**: i numeri principali e lo stato dei dati (anno fiscale o ultimi 12 mesi, voci «da guardare», dati mancanti).
- **Da guardare con attenzione**: le voci gialle dei sei passi, riunite.
- **I sei passi**: 1 *Che azienda è* · 2 *I ricavi crescono* · 3 *L'utile è vero* · 4 *Cassa, debito e azioni* · 5 *Flusso di cassa libero* · 6 *Quanto costa*. Toccando una voce si apre la spiegazione; il colore è sempre accompagnato da un simbolo e da una parola.
- **PEG e valore teorico**: con titoli simili suggeriti da Yahoo e il target price degli analisti.
- **Simulazione a PEG 1** (utile atteso positivo): utile atteso × un P/E uguale alla crescita attesa. Per un titolo in perdita, **Valore equo**: il P/E sugli utili futuri a vari margini netti, con un margine tuo da salvare (l'unica cosa che il Controllo salva).
- In fondo: avvisi sui dati, fonti e la nota che sono calcoli di lettura, **non consigli**.

I numeri sono **calcoli dai prospetti**, non dati dichiarati dalle società; vanno verificati sul comunicato prima di fidarsi.

---

## 7. Conti e impostazioni

### 7.1 Conti

In cima: **Totale sui conti** e i pulsanti **Movimento**, **Trasferimento** (con almeno due conti), **Conto**. Per ogni conto: nome, tipo, ultimo aggiornamento, nota sul tasso (e sul tasso futuro), nota sul **bollo** (giacenza media contro la soglia) e saldo. Azioni: **Aggiorna saldo** (scrivi il saldo reale, l'app registra una rettifica), entrata e uscita, **Modifica**, **Elimina** (con conferma). Sotto, l'elenco dei **Movimenti** con filtro per conto: è qui che si modificano ed eliminano i movimenti di cassa (matita e cestino compaiono al passaggio del mouse). In Ribilanciamento e in Dashboard un conto usato da un comparto si chiama **cassa**: lo spiega la «i».

**Ogni mese** (dal 2/12, dati versione 33): i movimenti che si ripetono (trasferimento tra due conti, entrata o uscita), con importo indicativo, giorno del mese e prossima scadenza; **Aggiungi**, **Modifica**, **Togli** (i movimenti già registrati restano). Non si registrano da soli: dalla scadenza compaiono nella carta *Da fare* della Dashboard. L'importazione degli estratti riconosce un movimento già scritto a mano (stesso conto, stesso importo, data entro 4 giorni) e non lo aggiunge di nuovo: nell'anteprima è nella riga «Già registrati a mano».

**Spese previste** (dal 2/12, dati versione 35): spese che sai in anticipo (vacanze, assicurazione, regali…), con nome, importo, data, conto, **Già da parte** e **Si ripete** (una volta o ogni anno). I soldi restano sul conto: l'app calcola quanto dovrebbe essere **da parte oggi**, in linea retta da quanto c'era già (il giorno in cui la aggiungi) all'importo intero (il giorno della spesa), e quanto mettere da parte **al mese** da qui alla data; in cima i totali. Quella quota non conta come liquidità da investire: si toglie dalla liquidità usabile di ogni perimetro che contiene il conto (*PAC di questo mese*, *Liquidità oltre la riserva*, Simula del Ribilanciamento), insieme alla riserva fissa. Se su un conto c'è meno di quanto dovrebbe essere da parte, un avviso dice quanto manca; l'app non sposta né vende nulla. **Modifica** riparte da oggi con *Già da parte* uguale a quanto è da parte oggi (cambiandolo ricalcola il resto). **Fatta** (compare dai 30 giorni prima, anche in *Da fare*): una spesa di una volta si chiude, una di ogni anno passa alla stessa data dell'anno dopo con l'accantonamento da zero; il movimento vero arriva dall'estratto o si scrive in Movimenti. **Togli** la cancella senza toccare i conti.

**Interessi dei conti** (dal 2/12, dati versione 34): per ogni conto con un tasso, tasso lordo in vigore, fino a quando è garantito, giorno dell'accredito, netti o lordi, gli interessi **maturati questo mese finora** e una tabella degli ultimi mesi con **Attesi**, **Incassati** e **Differenza**. Gli attesi sono una stima: saldo di fine giornata × tasso / 365 per ogni giorno, meno la ritenuta del 26% se il conto accredita al netto; la banca può calcolare in modo diverso. Gli incassati sono i movimenti classificati come interessi (o entrate con «interessi» nella descrizione) da 7 giorni prima a 14 giorni dopo l'accredito. Un mese in cui il conto entra nei dati a metà lo dice («attesi parziali»). **Modifica** apre il conto: lì si scrivono *Tasso garantito fino al*, *Interessi accreditati il giorno* e *al netto della ritenuta*. Importando l'estratto, gli interessi scritti con la stima vengono collegati (importo simile, fino a 1 € o al 25%) e corretti con la cifra della banca.

### 7.2 Comparti

- **Comparti**: nome, cassa di regolamento, altre casse, posizioni, operazioni; pulsante **Comparto**, matita e cestino.
- **Casse**: uso (*esclusiva* di un comparto, *condivisa* da più, *indipendente*), comparti che la usano, saldo; pulsante **Cassa**.
- **Aggregazioni**: perimetri di analisi fatti di comparti e casse, con la loro riserva; pulsante **Aggregazione**. *Tutto il patrimonio* c'è sempre.

### 7.3 Archivio

- **Qualità dei dati**: quotazioni mancanti o vecchie, lacune nelle ultime sedute, storico incompleto, saldi negativi, ratei non determinabili, vendite oltre il posseduto, problemi delle fonti. Filtro *Aperte / Verificate / Archiviate / Tutte*; per ogni segnalazione **Verificata**, **Archivia**, **Riapri**.
- Sotto, le stesse carte della schermata **Dati**:

| Carta | Cosa fa |
| --- | --- |
| **Aspetto** | Tema: *Come il dispositivo / Chiaro / Scuro*. |
| **Esporta e importa (CSV)** | Per ogni insieme di dati esporta in CSV (separatore `;`, virgola decimale, apribile con Excel) o importa con anteprima e scelta tra aggiungere e sostituire. |
| **Importa estratto conto** | Legge il CSV delle transazioni di Broker Demo o l'xlsx «Ultime transazioni» di BancaDemo: registra operazioni, movimenti, interessi e dividendi e allinea i saldi. Dal 2/12 un acquisto scritto a mano in euro (per esempio con *Registra il PAC*) con importo simile (scarto fino a 1 € o al 2%) e data entro 4 giorni non si duplica: l'anteprima lo elenca in **Acquisti scritti a mano, corretti** e l'importazione gli dà data, quantità, prezzo e commissioni dell'estratto; il suo movimento di cassa segue il nuovo importo. Mostra un'anteprima e salva una copia dei dati prima di scrivere. Dal 2/12/2026 un estratto BancaDemo più vecchio dei movimenti del conto non allinea il saldo (l'anteprima lo dice). **Cartella degli estratti** (dal 2/12/2026): **Usa Download**, **Scegli…**/**Cambia** e **Togli** (solo dal computer); gli estratti nuovi scaricati lì negli ultimi 45 giorni compaiono in *Da fare*. |
| **Pagina da condividere** | Scarica una fotografia di sola lettura del patrimonio, con **solo percentuali** o **con gli importi**. Non si aggiorna e non dà accesso all'app. |
| **Accesso dal telefono** | Dice se l'accesso dalla rete locale è attivo e se c'è una password. La password si imposta, cambia o toglie **solo dal computer**; sul telefono si chiede una volta e vale 30 giorni. |
| **Copia di sicurezza** | Copie automatiche, **copia fuori dal PC** in una cartella a scelta (dal 2/12/2026 **Prova la copia** apre in sola lettura l'ultima copia della cartella e controlla che sia integra e ripristinabile, senza cambiare i dati; se la copia sul PC dello stesso giorno è stata fatta nello stesso momento, controlla anche che coincidano; l'esito dell'ultima prova si legge sotto), **Scarica copia** del database, **Ripristina…** da una copia automatica o da un file (prima salva lo stato attuale; solo dal computer). |

---

## 8. Finestre di inserimento

Si aprono sopra la pagina; si chiudono con la X, con Esc o cliccando fuori. I numeri accettano la **virgola decimale**.

| Finestra | Si apre da | Campi principali |
| --- | --- | --- |
| **Operazione** | Movimenti → Operazione · scheda → Acquisto/Vendita | Strumento, comparto, cassa su cui si regola, data, quantità (o valore nominale), prezzo, valuta pagata, rateo, commissioni, imposte |
| **Trasferimento di titoli** | Movimenti | Strumento, dal comparto, al comparto, quantità, data |
| **Movimento** | Movimenti · Conti | Entrata/uscita, conto, importo, data, descrizione, categoria (la classificazione si fa poi nella riga di Movimenti) |
| **Trasferimento** | Movimenti · Conti | Cassa di partenza e di arrivo, importo, data |
| **Conto** | Casse · Comparti → Cassa | Nome, tipo, saldo iniziale, tasso lordo, soglia bollo, nuovo tasso e data |
| **Aggiorna saldo** | Casse | Saldo reale; mostra la differenza |
| **Comparto**, **Aggregazione** | Comparti | Nome, casse; per l'aggregazione i comparti e le casse che comprende |
| **Nuovo strumento** | Movimenti | Ricerca (per le europee la **sigla**, non l'ISIN), poi dati e primo acquisto; «Non lo trovo» passa al prezzo manuale |
| **Strumento** | Strumenti → matita | Nome, ISIN, ticker, mercato, valuta, moltiplicatore, lotto minimo, asset class, dati dell'obbligazione (cedola, scadenza, cedole all'anno, convenzione dei giorni) |
| **Modifica strumento** | Scheda → matita | Nome, sigla, ISIN, tipo, TER, ruolo, quotazione europea |
| **Aggiorna prezzo** | Quotazioni · scheda (prezzo manuale) | Prezzo e data |
| **Frazionamento** | Scheda → Frazionamento | «Per ogni N vecchie ne ricevi M», data di efficacia, **anteprima**; prima di applicare l'app salva una copia |
| **Profilo** | Scheda → Profilo e nota | Paese, settore, nota libera |
| **Importa estratto** | Dati | Anteprima delle righe riconosciute |
| **Ripristina i dati**, **Password**, **Copia fuori dal PC** | Dati | Vedi 7.3 |

---

## 9. Glossario

- **Comparto**: una parte del patrimonio con le sue posizioni e la sua cassa (per strategia, intermediario o obiettivo).
- **Cassa**: un conto; *esclusiva*, *condivisa* o *indipendente* secondo quanti comparti la usano.
- **Aggregazione / perimetro**: l'insieme di comparti e casse che stai guardando. I movimenti interni non sono apporti.
- **Carico / prezzo medio di carico**: prezzo medio pagato, in euro, commissioni comprese.
- **TWRR**: rendimento ponderato nel tempo (non dipende da quando hai versato). **MWRR**: rendimento sui tuoi soldi (XIRR), che tiene conto di date e importi dei versamenti.
- **Rateo**: interesse maturato di un'obbligazione dall'ultima cedola; *tel quel* = prezzo con rateo, *corso secco* = senza.
- **PAC / PIC**: piano di accumulo (versamenti periodici) / investimento in un'unica soluzione.
- **Zona** (fasce): verde, gialla o rossa, secondo dove cade il peso attuale di un'asset class.
- **Riserva**: liquidità che il ribilanciamento non usa: in % del patrimonio investito di ogni cassa, più l'eventuale importo fisso del perimetro.
- **Valore equo / PEG**: P/E diviso la crescita attesa degli utili; «PEG 1» vuol dire P/E uguale alla crescita. È un'ipotesi, non un consiglio.
- **TER**: costo annuo di un fondo (in %), già compreso nel prezzo del fondo.
- **Stato dei prezzi**: *aggiornato*, *in ritardo*, *non disponibile*, *manuale*.

---

## 10. Percorsi tipici

- **Registrare l'acquisto del PAC**: Movimenti → *Operazione* (o scheda dell'ETF → *Acquisto*) → comparto, data, quantità, prezzo, commissioni.
- **Aggiungere un titolo**: Movimenti → *Altro → Nuovo strumento* → cerca per ticker (USA) o sigla (Europa) → primo acquisto. Poi in Strumenti → In portafoglio, aprendo la riga e con la matita, asset class e TER; dalla scheda, «Profilo e nota» per paese e settore.
- **Decidere dove mettere un versamento**: Ribilanciamento → *Nuovi fondi / PAC* → importo → *Simula* → leggi gli ordini proposti e la zona di ogni classe.
- **Controllare un'azione**: Strumenti → Controllo azioni (o scheda → *Controllo*) → leggi i sei passi e «Da guardare».
- **Registrare uno split**: scheda della posizione → *Frazionamento* → rapporto e data → anteprima → applica.
- **Chiudere il mese**: scarica gli estratti nella cartella degli estratti → Dashboard → Da fare → **Importa** su ogni «Nuovo estratto» → *Chiusura di <mese>* → Apri → segui le voci (controllo col broker, categorie, resoconto, verifiche).
- **Preparare la dichiarazione dei redditi**: Dashboard → scheda Tasse → *Dichiarazione dei redditi* (da aprile anche in Da fare) → segna le tre voci.
- **Controllare che i dati tornino col broker**: Strumenti → In portafoglio → carta *Controllo col broker* → scrivi quantità e saldi che vedi nel broker e nella banca → *Confronta*.
- **Allineare un saldo**: Conti e impostazioni → Conti → *Aggiorna saldo*.
- **Registrare un dividendo**: Movimenti → *Movimento di cassa* classificato come dividendo (o importa l'estratto conto).
- **Sistemare i dati**: Conti e impostazioni → Archivio → Qualità dei dati.
- **Fare una copia di sicurezza**: Dati → Copia di sicurezza → *Scarica copia*, e impostare la **copia fuori dal PC**.
- **Usare l'app dal telefono**: abilita la rete locale come spiegato nel README, imposta una password dal computer (Dati → Accesso dal telefono), apri l'indirizzo mostrato nel terminale.
