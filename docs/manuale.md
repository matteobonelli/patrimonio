# Patrimonio

Applicazione web **locale** per tenere sotto controllo il proprio patrimonio: liquidità
(conti, contanti, conti deposito, carte prepagate) e investimenti (azioni, ETF,
criptovalute, obbligazioni). Gira solo sul tuo computer, per un unico utente, senza login.
Gli unici servizi online usati sono le API dei prezzi di mercato.

- Valuta base: euro. Formati italiani: `1.234,56 €` e `gg/mm/aaaa`.
- Dati salvati in un unico file: `dati/patrimonio.db`.
- Chiavi API nel file `.env`, che resta sul computer e non viene mai inviato al browser.
- **Se è la prima volta:** [docs/GUIDA-PER-PRINCIPIANTI.md](GUIDA-PER-PRINCIPIANTI.md) spiega a cosa serve ogni cartella e ogni file.
- Guida a tutte le schermate e alle loro funzioni: [docs/guida-interfaccia.md](guida-interfaccia.md).

---

## 1. Installazione passo passo

Serve **Python 3.10 o successivo**.
Se devi installarlo: <https://www.python.org/downloads/>, spuntando *Add python.exe to PATH*.

1. Apri la cartella del progetto (`Portafoglio`).
2. Avvia l'app con **un solo comando** dal terminale aperto nella cartella:

   ```bash
   python avvia.py
   ```

   In alternativa, su Windows, fai doppio clic su `avvia.bat`.

Alla **prima** esecuzione lo script:

- crea l'ambiente Python nella cartella `.venv` e installa le librerie (serve Internet, circa un minuto);
- crea il file `.env` copiando `.env.example`;
- avvia l'app e apre il browser su <http://localhost:8000>.

Le volte successive parte in un paio di secondi.

## 2. Chiavi API (gratuite)

L'app funziona anche senza chiavi (conti, criptovalute, strumenti con prezzo manuale), ma
per azioni, ETF e cambi aggiornati servono due chiavi gratuite.

| Chiave | A cosa serve | Dove si ottiene |
|---|---|---|
| `FINNHUB_API_KEY` | Prezzi in tempo reale di azioni ed ETF quotati negli **USA**, ricerca per ticker o ISIN | <https://finnhub.io> → *Get free API key* → la chiave è nella *Dashboard* |
| `TWELVEDATA_API_KEY` | Cambio EUR/USD durante la giornata e prezzi storici di chiusura (per ricostruire lo storico) | <https://twelvedata.com> → *Sign up* → menu *API Keys* |
| `COINGECKO_API_KEY` (facoltativa) | Criptovalute non presenti su Kraken | <https://www.coingecko.com/en/api> → piano *Demo* → *Developer Dashboard* |

I titoli quotati sulle **borse europee** (ETF UCITS, azioni di Milano, Xetra, Parigi...)
prendono il prezzo da **Yahoo Finance**, che non richiede chiavi. È attivo di base; per
spegnerlo scrivi `YAHOO_ATTIVO=0` nel file `.env` e riavvia (vedi i limiti nella sezione 10).

Per inserirle:

1. Apri il file `.env` con il Blocco note.
2. Incolla ogni chiave dopo il segno `=`, senza spazi né virgolette. Esempio:

   ```
   FINNHUB_API_KEY=abc123def456
   TWELVEDATA_API_KEY=0123456789abcdef
   ```

3. Salva, chiudi l'app (Ctrl+C nel terminale) e riavviala.

Nella sezione **Dati → Prezzi e cambi** vedi quali fonti sono attive.

> Il file `.env` è escluso da git tramite `.gitignore`: non condividerlo.

## 3. Avviare e chiudere l'app

- **Avviare:** `python avvia.py` (oppure doppio clic su `avvia.bat`).
- **Chiudere:** premi `Ctrl+C` nella finestra del terminale, oppure chiudi la finestra.
- Finché il terminale resta aperto, l'app aggiorna i prezzi e salva un valore al giorno nello storico.

Opzioni utili: `python avvia.py --no-browser` (non apre il browser),
`python avvia.py --porta 8080` (cambia porta; in alternativa `PORTA=` nel file `.env`).

**Avvio automatico con Windows (facoltativo).** Se vuoi che l'app sia già accesa quando accendi il
computer (utile per far registrare lo storico e per il telefono):

```bash
python avvio_windows.py installa
```

Mette un file nella cartella «Esecuzione automatica» del tuo utente: all'accesso l'app parte in una
finestra ridotta a icona, senza aprire il browser (usa `http://localhost:8000` o un segnalibro).
Chiudere quella finestra ferma l'app. Per toglierlo: `python avvio_windows.py togli`
(`python avvio_windows.py stato` dice se è attivo). Non serve essere amministratore.

## 4. Come si usa

### Comparti, casse e aggregazioni (versione 27, dal 29/11/2026)

Il menu ha cinque voci: **Dashboard**, **Movimenti**, **Ribilanciamento**, **Strumenti** (schede *Strumenti*, *Quotazioni*,
*Controllo azioni*) e **Conti e impostazioni** (schede *Conti*, *Comparti*, *Archivio*); *Dati* è l'icona in alto.
Le schermate di prima (Home, Investimenti, Analisi, Allocazione) sono state tolte il 29/11/2026 perché ripetevano la
Dashboard: la scheda di una posizione si apre da *Strumenti* (pulsante **Scheda**) o dalla Dashboard (**Apri la scheda**).
Guida schermata per schermata: [docs/guida-interfaccia.md](guida-interfaccia.md).

- **Comparti**: suddivisioni per strategia, intermediario o obiettivo. Ogni operazione appartiene a un comparto e si
  regola sulla sua *cassa*: da questa versione **acquisti e vendite muovono il saldo della cassa** (acquisto: controvalore
  + rateo + commissioni + imposte; vendita: controvalore + rateo − commissioni − imposte). Lo stesso strumento può stare
  in più comparti con posizioni e costi separati; un *trasferimento di titoli* li sposta con il loro costo di carico.
- **Casse**: i conti. Usata da un comparto è *esclusiva*, da più comparti *condivisa*, da nessuno *indipendente*.
- **Aggregazioni**: perimetri di analisi (comparti + casse). I movimenti interni al perimetro non sono apporti; quelli
  che ne attraversano il confine sono flussi in entrata o uscita. In *Movimenti* ogni movimento di cassa si può
  classificare (versamento, dividendo, cedola, interessi, imposta...) e attribuire a un comparto: così le imposte di un
  comparto pagate da un'altra cassa pesano sul comparto giusto.
- **Strumenti**: anagrafica, moltiplicatore del prezzo, lotto minimo, composizione per **asset class** (azioni,
  obbligazioni, materie prime, criptovalute, liquidità; anche miste, con percentuali) e dati delle obbligazioni
  (cedola, scadenza, cedole all'anno, convenzione ACT/ACT, ACT/360, ACT/365, 30E/360) per il **rateo automatico**
  (obbligazioni in euro a tasso fisso con periodi regolari; negli altri casi si scrive a mano).
- **Dashboard**: per perimetro e periodo (dall'inizio, 1/3/6 mesi, da inizio anno, 1/3/5 anni, personalizzato):
  valore, capitale netto versato, flussi, profitto/perdita, liquidità, TWRR e MWRR cumulati e annualizzati, imposte
  attribuite, carico, plus/minusvalenze, allocazione (anelli o barre), allocazione storica, posizioni ordinabili e
  casse. Interruttore *Ratei inclusi* (tel quel / corso secco). Ogni indicatore dice se è disponibile, stimato o non
  disponibile.
  - TWRR: valori giornalieri concatenati, con il metodo Dietz modificato per il giorno dei flussi.
  - MWRR: tasso interno (XIRR) con verifica che la soluzione sia unica.
  - Annualizzazione composta su 365 giorni: sotto un anno è segnata come «periodo breve».
- **Ribilanciamento**: obiettivi in % per strumento, memorizzati per perimetro; le asset class si ricavano dagli
  strumenti. Due modalità: *Nuovi fondi / PAC* (solo acquisti, prima le asset class più sottopesate) e *Vendite e
  acquisti*. Rispetta il lotto minimo e una riserva di liquidità (predefinita 1% del patrimonio investito associato a
  ogni cassa, contando tutti i comparti che la usano). **Riserva fissa** (dati versione 29): un importo in euro per
  perimetro, tolto dalla liquidità di tutte le casse del perimetro; serve per i conti di sola liquidità, come il fondo
  d'emergenza, che la riserva in % non vede. Simulazione sulle ultime chiusure, obbligazioni tel quel, senza
  commissioni, imposte, spread o slippage. Nessun ordine viene eseguito.
  **Fasce per asset class** (dati versione 28, dal 29/11/2026): per ogni classe quattro limiti in % del patrimonio
  investito (rossa sotto, verde da, verde a, rossa sopra; vuoto = non conta), salvati per perimetro con gli obiettivi.
  Nella tabella *Asset class* della simulazione la colonna **Zona** dice dove sono i pesi attuali e cosa fare:
  verde → PAC normale; gialla → PAC indirizzato sulla classe sotto peso, acquisti sospesi su quella sopra;
  rossa sotto → PIC fino all'obiettivo (con l'importo); rossa sopra → vendita fino all'obiettivo, con il versamento
  che servirebbe in alternativa senza vendere. Si possono provare fasce non ancora salvate con *Simula*.
  **PAC mensile** (dati versione 30): un importo in euro per perimetro, salvato con gli obiettivi. La carta *PAC di
  questo mese* (in Ribilanciamento e, in una riga, nella Dashboard) lo divide secondo gli obiettivi se tutto è in
  verde (PAC normale), oppure come *Nuovi fondi / PAC* con i soli soldi del PAC se una classe è fuori (PAC indirizzato).
  In Ribilanciamento ci sono anche lo scenario *E se il mercato si muove?* (cursore sull'azionario e soglie di prezzo
  per zona) e il confronto *Tutto subito o in N mesi* per un importo extra.
- **Quotazioni**: ultimo prezzo con provenienza e stato, ultima chiusura, copertura dello storico nei periodi di
  detenzione.
- **Archivio**: *Qualità dei dati* (quotazioni mancanti o vecchie, lacune nelle ultime sedute, storico incompleto,
  saldi negativi, ratei non determinabili, vendite oltre il posseduto, problemi delle fonti), con «Verificata»,
  «Archivia» e «Riapri»; sotto, importazioni, copie di sicurezza e impostazioni di sempre.
- **App installabile**: manifest e service worker (senza copie dei dati). L'installazione vera funziona su `localhost`;
  dal telefono via Wi-Fi, senza HTTPS, il browser permette solo il collegamento sulla schermata Home.

Il primo avvio dopo l'aggiornamento porta i dati alla versione 27 (con copia di sicurezza automatica): crea il
comparto «Broker Demo» con la sua cassa, vi assegna tutte le operazioni, crea i movimenti di regolamento per le
operazioni successive al saldo iniziale del conto e **una sola rettifica di compensazione**, così posizioni e saldi di
oggi restano identici.

**Casse** (*Conti e impostazioni → Conti*). Aggiungi i conti e tieni aggiornati i saldi:

- *Aggiorna saldo*: scrivi il saldo reale; la differenza viene registrata come movimento
  di tipo «rettifica» e vengono salvate data e ora dell'aggiornamento.
- *Entrata* / *Uscita*: data, importo, descrizione e categoria facoltativa. Modificano il saldo.
- *Trasferimento* (serve più di un conto): sposta denaro da un tuo conto a un altro. Crea due
  movimenti legati, «Trasferimento → conto» sul conto di partenza e «Trasferimento ← conto» su
  quello di arrivo; la liquidità totale non cambia. Si modifica o si elimina come un unico
  movimento: tocchi uno dei due lati e cambiano entrambi (con **Annulla** tornano entrambi).
- Ogni movimento si può modificare o eliminare: il saldo è sempre la somma dei movimenti,
  quindi si ricalcola da solo.

**Eliminare e annullare.** Movimenti, operazioni e prezzi manuali si eliminano
con un tocco sul cestino, senza domanda di conferma: compare un messaggio con **Annulla**
(resta 8 secondi) che rimette la riga com'era. Per qualche minuto dopo l'eliminazione il
ripristino resta possibile; se nel frattempo chiudi l'app, l'eliminazione diventa definitiva.
L'annullamento viene rifiutato, con un messaggio, se non è più coerente (per esempio una
vendita le cui quote sono state usate da un'altra vendita, o un movimento di un conto
eliminato). Conti e posizioni invece chiedono sempre conferma, perché si portano via
movimenti e operazioni: per quelli resta la copia di sicurezza (sezione 7).
Il cestino è sempre un po' staccato dalla matita; sul telefono (e sugli schermi touch) ogni
pulsante e campo è alto almeno 44 px, e nei movimenti le icone stanno sotto l'importo così
la descrizione si legge intera.

**Modalità riservata.** L'occhio in alto nasconde importi e quantità (diventano «••••»), per
esempio per guardare l'app in pubblico o condividere lo schermo. Restano visibili il segno e il
colore (entrata o uscita, guadagno o perdita), le percentuali, i prezzi di mercato e le date;
anche i grafici mostrano «••••» al posto delle cifre. La scelta vale per quel browser e resta
anche dopo aver chiuso l'app. Nei moduli di modifica i campi mostrano comunque il valore vero,
perché serve per correggerlo. Copie, esportazioni CSV e dati salvati non cambiano.

**Tastiera.** Nei moduli e nelle domande di conferma *Esc* chiude la finestra in primo piano,
*Tab* gira solo tra i campi della finestra e, alla chiusura, il cursore torna al pulsante da
cui eri partito. Nelle conferme il cursore parte da *Annulla*, così un *Invio* di troppo non
elimina nulla. Durante un salvataggio il pulsante mostra una piccola rotella; le animazioni
(comparsa dei moduli e dei messaggi) sono brevi e si spengono se nel sistema è attiva
l'opzione «riduci movimento».

**Nuovo strumento.** In *Movimenti → Nuovo strumento* scegli il tipo e cerca per ticker, ISIN o nome:

- **Azioni ed ETF**: prezzi automatici per i titoli quotati negli USA (Finnhub) e sulle
  principali borse europee (Yahoo Finance). Se lo strumento è su una borsa non coperta,
  l'app lo dice e propone l'inserimento con prezzo manuale.
  La ricerca è più precisa con il ticker (`AAPL`, `MNDO`) che con il nome. Per i titoli
  europei cerca la sigla, non l'ISIN: con l'ISIN si trova spesso un'altra quotazione (per
  `IE0000000001` esce VWRA a Londra, in dollari). Ogni titolo europeo compare una volta per
  borsa: scegli quella su cui compri o, se il tuo intermediario usa una piazza propria (per
  esempio Broker Demo con LS Exchange), Xetra. Al momento della scelta l'app chiede a Yahoo
  la valuta della quotazione.
- **Cripto**: prezzo in euro da Kraken (ogni minuto) o, se la moneta non è su Kraken, da CoinGecko (ogni 5 minuti).
- **Obbligazioni e altro**: prezzo inserito a mano, mostrato come «prezzo manuale del gg/mm/aaaa».
  Le obbligazioni si inseriscono con il **valore nominale** come quantità e il prezzo in **percentuale** del nominale.

Ogni posizione è fatta di operazioni di acquisto e vendita (data, quantità, prezzo, valuta,
commissioni). Quantità e prezzo medio di carico (costo medio ponderato, commissioni comprese)
li calcola l'app. L'app non salva mai una posizione senza prezzo senza chiedertelo.

**Addebita su un conto.** Da *Movimenti → Operazione* l'operazione si regola sempre sulla cassa del suo comparto (vedi sopra). Nel modulo di un acquisto aperto dalla scheda della posizione (o di una vendita: *Accredita su*) puoi
scegliere il conto che paga: l'app registra in Liquidità un movimento «Acquisto …» di tipo
investimento, con l'importo in euro (commissioni comprese), e sotto il modulo mostra come
cambierà il saldo. Il conto proposto è l'ultimo che hai usato; «Nessun conto» lascia la
liquidità com'è, come prima. Il movimento resta legato all'operazione: se la modifichi o la
elimini cambia o sparisce anche lui (con *Annulla* tornano insieme), e da solo non si tocca.
Le operazioni già registrate restano senza conto finché non ne scegli uno. Se elimini una
posizione intera o sostituisci `operazioni.csv`, i movimenti restano e diventano liberi,
così i saldi non cambiano da soli.

**Posizioni.** Nella Dashboard la tabella *Posizioni* elenca quelle del perimetro e si ordina toccando le colonne;
**Apri la scheda** porta alla scheda della posizione.

**Importi.** Nelle *Casse* e nella scheda di una posizione
gli importi principali stanno in evidenza (totale, valore, guadagno o perdita, già realizzato).
Ogni importo con segno ha la freccia ▲ o ▼ oltre al colore e al +/−, così entrate e uscite,
guadagni e perdite si distinguono anche senza vedere i colori. Nella scheda di una posizione,
sul telefono, ogni operazione è una scheda di due righe (data, tipo e controvalore; poi
«quantità × prezzo», commissioni e cambio) invece di una tabella da scorrere di lato.

**Avviso di pareggio.** Quando un'azione singola torna in pari (guadagno in euro, cambio compreso, tolta la commissione
di vendita) compare in cima all'app un avviso; resta finché non tocchi **Visto** e si riarma solo se il titolo torna
sotto il pari. Compare solo nell'app aperta, senza notifiche di Windows o del telefono. Gli avvisi «se scende a / se
sale a» (stop e target) sono stati tolti il 29/11/2026: le colonne restano nel database ma non si leggono più.

**Ruolo delle posizioni.** Con la matita nella scheda di una posizione scegli il ruolo:
Nucleo, Emergenza, Lungo termine, Satellite, Obbligazioni o Cripto. Compare sotto il nome ed è solo un'etichetta
(l'allocazione per ruolo è stata tolta: oggi l'allocazione si guida dal *Ribilanciamento*, per strumento e asset class).

**Tassi dei conti.** Nel modulo del conto (matita) puoi indicare il tasso annuo lordo, un
nuovo tasso con la data da cui vale (per esempio 3% fino al 26/11 e 2,5% dal 27/11) e una
soglia di giacenza media per il bollo. Sotto il conto compaiono l'interesse annuo stimato sul
saldo attuale e la giacenza media dell'anno, calcolata dai movimenti: un pallino giallo
avvisa quando supera il 90% della soglia, rosso quando la supera. Se i movimenti del conto
cominciano a metà anno, la media parte dal primo movimento.

**Tolti il 29/11/2026.** Allocazione obiettivo per ruolo, «Dove va il prossimo versamento», obiettivi di risparmio,
promemoria, note, dividendi registrati a parte e altri beni non hanno più una schermata. Le loro tabelle restano nel
database (non si perde nulla), ma l'app non le mostra e non le usa nei calcoli. Al loro posto: *Ribilanciamento* per
obiettivi e versamenti, *Movimenti* per dividendi e cedole (movimenti di cassa classificati).

**Numeri.** Usa la virgola per i decimali (`1234,56` oppure `1.234,56`). Senza virgola, un
punto singolo è letto come decimale (`12.5` = 12,5): dopo aver scritto, il campo viene
riscritto in formato italiano così vedi come è stato interpretato.

## 5. Prezzi, cambi e affidabilità dei dati

| Cosa | Fonte | Frequenza |
|---|---|---|
| Azioni ed ETF USA | Finnhub (60 chiamate/minuto) | ogni 60 secondi a mercato aperto, fino a 45 titoli; oltre, l'intervallo si allunga da solo |
| Azioni ed ETF europei | Yahoo Finance (non ufficiale) | ogni 5 minuti a borsa aperta (9:00–17:30; borse regionali tedesche 8:00–22:00), poi la chiusura una volta |
| Criptovalute | Kraken | ogni 60 secondi, sempre |
| Criptovalute non su Kraken | CoinGecko (10.000 chiamate/mese) | ogni 5 minuti |
| Cambio EUR → valuta estera | Twelve Data (800 richieste/giorno) | ogni 5 minuti |
| Cambio nel giorno di ogni acquisto, e riserva | BCE (tramite Frankfurter) | un cambio al giorno |

Accanto a ogni prezzo c'è sempre l'orario e, quando serve, un'etichetta:

- **mercato chiuso**: è l'ultima chiusura (la borsa USA è aperta circa dalle 15:30 alle 22:00
  ora italiana, le borse europee dalle 9:00 alle 17:30);
- **in ritardo · orario**: il dato è più vecchio di 5 minuti a mercato aperto (per esempio per un problema di rete);
- **non disponibile**: manca il prezzo; la posizione resta fuori dal totale, che viene indicato come **parziale**;
- **prezzo manuale del gg/mm/aaaa**: prezzo inserito da te.

Se manca la rete l'app resta utilizzabile: mostra l'ultimo dato con il suo orario, riprova da
sola e avvisa con una fascia discreta in alto.

**Variazione di oggi.** Considera solo mercati e cambi rispetto alla chiusura precedente:
entrate, uscite, acquisti e vendite non contano. Gli acquisti di oggi sono misurati dal
prezzo di acquisto. Per le cripto, che non chiudono mai, il riferimento è il prezzo delle
00:00 UTC (l'01:00 o le 02:00 in Italia).

**Guadagno o perdita.** Nella scheda di una posizione, il valore attuale degli
investimenti meno il loro costo di carico, per le posizioni che hanno un prezzo. Le vendite già
fatte non sono comprese: compaiono a parte come «già realizzato».

**Problemi delle fonti.** In *Conti e impostazioni → Archivio → Qualità dei dati* compaiono quotazioni mancanti o
vecchie, lacune nelle ultime sedute, storico incompleto e problemi delle fonti; *Strumenti → Quotazioni* mostra per ogni
strumento fonte, stato e ultimo prezzo.

**Rendimento.** Nella *Dashboard*: TWRR (ponderato per il tempo, non cambia se versi di più o di meno) e MWRR (XIRR,
tiene conto di quando hai messo i soldi), per perimetro e periodo (vedi sopra).

**Rendimento per posizione.** Nella scheda di una posizione, *Rendimento e confronto*: il guadagno sugli
importi messi (le vendite già fatte sono contate), il rendimento annuo (XIRR, dopo un anno dal primo acquisto), il
confronto con gli stessi importi nell'ETF globale e il **netto se vendessi oggi**: valore meno imposta (aliquote di
calcolo, costo medio, senza compensare minusvalenze), spread e commissione per ordine. Lo spread è un parametro di calcolo (0,8% sulle cripto, 0% su azioni ed ETF: scrivi quello che paghi). Se gli acquisti sono registrati al
prezzo medio (caricamento iniziale) il confronto con l'ETF non è equo; per l'ETF globale stesso dovrebbe dare circa zero.

**Bilanci dalla SEC (EDGAR).** Fonte dei numeri della scheda Controllo: i moduli 10-K e 10-Q che le società USA depositano alla SEC
(dati «company facts»). È gratuita, **senza chiave** e senza librerie nuove; l'app si dichiara con il nome generico
`patrimonio-locale/1.0` (si può cambiare con `SEC_USER_AGENT` nel file `.env`, per esempio per aggiungere un contatto: non è
obbligatorio) e fa al massimo 8 richieste al secondo. Gli **ultimi 12 mesi** si ricostruiscono come ultimo anno fiscale + periodo
dell'anno in corso − lo stesso periodo dell'anno prima (nei 10-Q i flussi sono solo da inizio anno); se l'ultimo documento è un 10-K
valgono i dodici mesi dell'anno fiscale. Formule: flusso di cassa libero = flusso operativo − investimenti in immobilizzazioni; EBITDA =
utile operativo + ammortamenti; debito netto = debiti finanziari − sola cassa (senza investimenti a breve: per chi ha molta liquidità
investita il debito netto vero è più basso); azioni nuove emesse = azioni diluite medie dell'ultimo periodo contro lo stesso periodo un
anno prima; capitalizzazione = prezzo × azioni in circolazione della copertina dell'ultimo modulo. Sono **calcoli dai prospetti**,
non i numeri «rettificati» delle società (EBITDA e flusso di cassa possono differire dai comunicati), e dove un dato non si trova resta
vuoto e viene elencato. Funziona solo con società che usano gli US-GAAP; le estere (20-F, IFRS) restano fuori. La scheda Controllo usa questi calcoli e non salva nulla.

**Controllo e valore equo (dal 20/11/2026).** Dopo la riforma dell'app le vecchie regole di investimento (semaforo, forchette di valore equo, soglie dal carico, checklist dei numeri, scheda tesi, diario delle decisioni, timing, rischio per posizione, correlazione e scenari) non esistono più nell'app: sono state tolte, con i loro test e le loro rotte. Al loro posto c'è il Controllo, in sola lettura:
- **Controllo** (*Strumenti → Controllo azioni*, o il pulsante *Controllo* nella scheda di un'azione): i sei passi del video «The 10-Minute Check» (ricavi, utile vero, cassa, debito e azioni, flusso di cassa libero, P/E e PEG). Calcola solo i numeri dai bilanci (SEC per i titoli USA) e dalle stime di Yahoo, senza dare voti. In fondo, il blocco **Valore equo**: utile atteso × un P/E uguale alla crescita attesa (PEG 1); il P/E non si sceglie più, perché il numero è già una stima. Oltre alle azioni che possiedi, la casella «Controlla un'altra azione USA» apre la scheda di una sigla qualsiasi (rotta `GET /api/controllo/sigla/{sigla}`): prezzo da Finnhub, stime e profilo da Yahoo, bilanci dalla SEC. È in sola lettura: il margine dei titoli in perdita si può provare ma non si salva, perché il titolo non è negli investimenti.
Le tabelle delle vecchie regole (`tesi`, `tesi_versioni` — «La mia tesi», tolta il 20/11/2026 —, `decisioni`, `decisioni_note`, `checklist`, `soglie_carico`, `valore_equo`, `valore_equo_storico`) restano nel database senza essere lette: non si perde nulla di quello che avevi scritto.

**Tolte il 29/11/2026: costi, imposte, proiezione, prova di stress, liquidità ferma, ribilanciare vendendo.** Erano
carte della vecchia Home, dell'Analisi e della Liquidità. Restano i dati: il TER si scrive ancora nella modifica dello
strumento, e le aliquote, la commissione per ordine e lo spread servono al «netto se vendessi oggi» della scheda. Le
imposte attribuite ai comparti si vedono nella Dashboard.

**Frazionamenti (split e raggruppamenti).** Quando un titolo si fraziona, il prezzo che l'app riceve è
già quello nuovo ma le tue operazioni sono ancora quelle di prima. In *Strumenti → Scheda della posizione →
Frazionamento* scrivi «per ogni 1 azione vecchia ne ricevi 8» e la data in cui è efficace: l'app mostra
cosa cambia (quantità × 8, prezzo ÷ 8, costo di carico invariato) e, se confermi, rettifica le
operazioni e i prezzi manuali **precedenti a quella data** (le
operazioni del giorno stesso e successive no) e
svuota le chiusure storiche scaricate, che si riscaricano già rettificate. **Applicalo quando il prezzo
che vedi è già quello dopo il frazionamento**, altrimenti guadagno e valore risultano falsati. Prima di
modificare, l'app salva una copia («prima del frazionamento»): per tornare indietro usa *Dati →
Ripristina*. Il frazionamento resta elencato nella posizione e non si può registrare due volte.
Non si applicano alle obbligazioni quotate in percentuale. L'app non scopre da sola i frazionamenti
annunciati: li registri tu.

**Titoli in valuta estera.** Il valore è convertito in euro al cambio corrente; il costo di
carico è convertito al cambio del giorno di ogni acquisto (BCE, oppure quello che inserisci
tu), quindi guadagno e perdita comprendono l'effetto cambio.

## 6. Storico del patrimonio

- Quando è in esecuzione, l'app salva **un valore al giorno** (l'ultimo della giornata).
- All'avvio ricostruisce i giorni mancanti, dal primo movimento di un conto (o dal primo valore
  salvato, se viene prima) fino a ieri, quindi anche quelli prima che l'app cominciasse a
  salvare i valori. Usa i prezzi di chiusura, i cambi BCE e i saldi dei conti a quella data.
  I giorni ricostruiti si aggiungono allo storico, nessun valore già salvato viene toccato.
- I giorni che non riesce a ricostruire (per esempio un'obbligazione senza prezzo manuale a
  quella data, o una moneta oltre i 365 giorni forniti da CoinGecko) **restano vuoti**: nel
  grafico si vede un'interruzione, non un valore inventato.
- I grafici della *Dashboard* ricostruiscono i valori giorno per giorno da operazioni, movimenti e chiusure
  (`app/contabilita/motore.py`); questo storico resta come registro del valore di ogni giorno e si esporta in CSV
  (*Storico del patrimonio*).

## 7. Copia di sicurezza

Tutti i dati stanno nel file `dati/patrimonio.db`.

**Copie automatiche.** A ogni avvio, e una volta al giorno se l'app resta accesa, viene salvata
una copia in `dati/copie/patrimonio-AAAA-MM-GG.db`: sono i dati com'erano all'inizio di quella
giornata. Restano le ultime 14, le più vecchie vengono eliminate. In *Dati → Copia di sicurezza*
vedi quante sono e di che giorno è l'ultima.

Queste copie stanno sullo stesso disco dei dati: rimediano a un errore (un conto eliminato per
sbaglio, un'importazione sbagliata), non alla rottura o al furto del computer. Per quello c'è la
**copia fuori dal PC**: in *Dati → Copia di sicurezza → Scegli cartella* (solo dal computer) scrivi
il percorso completo di una cartella su un altro disco, una chiavetta o una cartella sincronizzata
(OneDrive, ad esempio). L'app ci scrive subito una copia di prova (se non riesce, non salva nulla) e
poi una al giorno, tenendo le ultime 30; gli altri file della cartella non vengono toccati. Se la
cartella non è raggiungibile (chiavetta tolta) lo vedi in *Dati* e l'app riprova a ogni aggiornamento.
Per ripristinare da lì usa *Ripristina… → scegli un file .db*. Non può stare dentro `dati`.

In alternativa, o in aggiunta, puoi conservare una copia altrove a mano:

1. **Dall'app** (anche mentre è in funzione): *Dati → Copia di sicurezza → Scarica copia*.
   Ottieni un file `patrimonio-AAAA-MM-GG.db` da conservare dove preferisci.
2. **A mano**: chiudi l'app e copia il file `dati/patrimonio.db` (o l'intera cartella `dati`).
3. **In CSV**: *Dati → Esporta* per ciascun insieme di dati.

**Ripristino dall'app** (solo dal computer su cui gira, non dal telefono): *Dati → Copia di
sicurezza → Ripristina…*. Scegli una copia dell'elenco (inizio giornata, prima di un
aggiornamento, prima di un ripristino) oppure carica un file `.db` scaricato con *Scarica copia*.
L'app controlla il file (che sia un database di questa app e non di una versione più recente),
ti mostra cosa contiene accanto a ciò che c'è adesso e chiede conferma. **Prima di sostituire i
dati salva lo stato di adesso** in `dati/copie/patrimonio-AAAA-MM-GG-HHMMSS-prima-del-ripristino.db`:
se il ripristino non era quello giusto, ripristini quella copia e torni com'eri. Se la copia è
di uno schema più vecchio viene aggiornata (con la sua copia di sicurezza). Gli «Annulla» in
sospeso dopo le eliminazioni non valgono più. Le copie «prima del ripristino» non vengono mai
eliminate in automatico.

**Ripristino a mano:** chiudi l'app, sostituisci `dati/patrimonio.db` con la copia (rinominandola
`patrimonio.db`) e riavvia. Per tornare a una copia automatica prendi da `dati/copie` il file
del giorno che ti serve.

**Aggiornamenti dell'app.** Quando una nuova versione deve cambiare la struttura dei dati, prima
salva una copia in `dati/copie/patrimonio-AAAA-MM-GG-prima-della-versione-N.db`. Queste copie
non vengono mai eliminate in automatico.

## 8. Esportazione e importazione CSV

Un file per ciascun insieme di dati, con **punto e virgola** come separatore, **virgola
decimale** e date `gg/mm/aaaa`. I file si aprono direttamente con Excel.

| File | Colonne |
|---|---|
| `conti.csv` | nome; tipo; saldo; ultimo_aggiornamento; tasso; tasso_nuovo; tasso_dal; soglia_bollo |
| `movimenti.csv` | conto; data; tipo; importo; descrizione; categoria |
| `operazioni.csv` | strumento; sigla; isin; classe; fonte; simbolo; borsa; valuta_strumento; quotazione; tipo; data; quantita; prezzo; valuta; commissioni; cambio; ruolo |
| `storico.csv` | data; totale; liquidita; azioni; etf; cripto; obbligazioni; completo; origine |
| `prezzi_manuali.csv` | strumento; valuta; data; prezzo |

L'importazione mostra un'**anteprima**, elenca le **righe non valide** (che non bloccano le
altre) e chiede se **aggiungere** ai dati esistenti o **sostituirli**.

Da sapere:

- Il saldo di `conti.csv` non viene importato: il saldo è la somma dei movimenti.
- Profili (paese, settore, nota) e impostazioni non hanno un CSV: sono compresi nella copia di sicurezza (sezione 7).
- Le colonne aggiunte dopo (tasso dei conti, ruolo) sono facoltative: i file esportati
  con la versione precedente si importano ancora.
- Per ricaricare tutto da zero importa in quest'ordine, scegliendo «Sostituisci»:
  conti → movimenti → operazioni → prezzi manuali → storico.
- Con «Aggiungi», importare due volte lo stesso file di movimenti li raddoppia.
- Nei CSV il punto è sempre separatore delle migliaia: i decimali vanno scritti con la virgola.

### 8.1 Estratti conto, profili e pagina da condividere

- **Importa estratto conto** (*Dati*, icona in alto a destra): scegli il CSV delle transazioni di Broker Demo o l'xlsx «Ultime transazioni» di BancaDemo. L'app mostra prima un'**anteprima** (operazioni nuove, operazioni manuali sostituite, saldo prima e dopo) e, solo con la tua conferma, salva una copia dei dati («prima dell'importazione») e scrive. Si possono ripetere gli stessi file: ogni riga ha un riferimento e i doppioni non si scrivono. Se le quantità di una posizione manuale non tornano con il file, l'importazione si rifiuta. Dalla versione 27 le operazioni importate dopo il saldo iniziale del conto hanno il loro movimento di regolamento sulla cassa; con il saldo della banca, la differenza residua si allinea con una rettifica. Dal 2/12/2026, se dopo l'ultima riga di un estratto BancaDemo sul conto ci sono movimenti più recenti che il file non ha, il saldo **non** si allinea (un estratto vecchio ha un saldo vecchio) e l'anteprima lo dice. Nessuna libreria in più: l'xlsx si legge con `zipfile` e `ElementTree`.
- **Cartella degli estratti** (dal 2/12/2026, nella stessa carta): con **Usa Download** (o **Scegli…**) l'app guarda la cartella dove scarichi gli estratti. Ogni file .csv o .xlsx modificato negli ultimi 45 giorni che è un estratto di Broker Demo o BancaDemo e porterebbe qualcosa di nuovo compare in *Da fare* con **Importa** (l'anteprima di sempre) e **Ignora**. Un estratto già importato sparisce da solo; gli altri file della cartella non si toccano e non si leggono oltre il riconoscimento. La cartella si sceglie solo dal computer.
- **Paese e settore** di ogni posizione: «Profilo e nota» nella scheda della posizione; i campi vuoti si completano da soli (Yahoo per i titoli USA, il nome per gli altri) senza sovrascrivere ciò che scrivi tu. La ripartizione è nella Dashboard («Paesi e settori», su tutto il patrimonio).
- **Pagina da condividere** (*Dati*): un file HTML di sola lettura, con o senza importi.
- Rotte: `/api/estratti/anteprima` e `/api/estratti/importa` (con `conferma: true`), `PUT /api/strumenti/{id}/profilo`, `POST /api/profili/automatici`. Lo schema passa alla versione 23 (con copia automatica prima).

## 9. Usare l'app dal telefono (stessa rete Wi-Fi)

È **disattivato** di default: l'app risponde solo al computer su cui gira.

Per attivarlo:

1. Nel file `.env` imposta `CONSENTI_RETE_LOCALE=true` e riavvia l'app.
2. Nel terminale compare l'indirizzo da aprire sul telefono, per esempio `http://192.168.1.23:8000`.
3. Alla prima esecuzione Windows può chiedere se consentire a Python l'accesso alla rete:
   consenti solo per le **reti private**. Se la finestra non compare e il telefono non si
   collega, apri PowerShell **come amministratore** ed esegui:

   ```bash
   netsh advfirewall firewall add rule name="Patrimonio" dir=in action=allow protocol=TCP localport=8000 profile=private
   ```

   La rete Wi-Fi di casa deve essere impostata come «Privata» nelle impostazioni di Windows.
4. Sul telefono, collegato alla stessa rete Wi-Fi, apri l'indirizzo indicato.

Attenzione:

- **Password.** Senza password chiunque sia collegato alla stessa rete può vedere e modificare
  i dati, quindi impostane una: *Dati → Accesso dal telefono → Imposta password* (almeno 8
  caratteri; si imposta solo dal computer dell'app). Sul computer su cui gira l'app non viene
  mai chiesta; dal telefono sì, una volta, e resta valida 30 giorni su quel telefono. Non è
  salvata in chiaro (nel file dei dati c'è solo la sua impronta, con sale). Dopo 5 tentativi
  sbagliati da uno stesso indirizzo si aspetta un minuto. Se la cambi o la togli, i telefoni
  già collegati devono rientrare; se la dimentichi, la cambi dal computer. Nota: aprendo l'app
  dal computer con il suo indirizzo di rete (192.168…) invece di `localhost`, la password viene
  chiesta anche lì. Anche con la password il collegamento non è cifrato (http): usalo solo
  sulla rete di casa, mai su reti pubbliche o condivise.
- Funziona solo quando il computer è acceso e l'app è in esecuzione.
- Per disattivarlo: `CONSENTI_RETE_LOCALE=false`, riavvia. Per rimuovere la regola del firewall:

  ```bash
  netsh advfirewall firewall delete rule name="Patrimonio"
  ```

## 10. Limiti da conoscere

- Hanno il prezzo automatico i titoli quotati **negli USA** (Finnhub) e **sulle borse europee**
  (Yahoo Finance). Le altre borse (Tokyo, Hong Kong, Toronto...) richiedono il prezzo manuale.
  Non usare un titolo americano «simile» al posto di quello che possiedi: prezzo e valuta
  sarebbero diversi.
- **Yahoo Finance non è un servizio ufficiale**: può cambiare formato o bloccare le richieste
  senza preavviso. In quel caso compare un avviso in alto, la posizione mostra l'ultimo prezzo
  con il suo orario e l'etichetta «in ritardo»; se il problema dura, apri la posizione e usa
  *Passa al prezzo manuale*. Le quotazioni di alcune borse (per esempio Milano) arrivano con
  circa 15 minuti di ritardo: l'orario mostrato è quello della quotazione.
- I prezzi di Yahoo sono quelli della borsa scelta: il tuo intermediario può usare quotazioni
  proprie, leggermente diverse (per Broker Demo circa l'1%).
- Le festività delle borse europee non sono note: in quei giorni il prezzo resta quello della
  seduta precedente, indicato con la sua data.
- Valute gestite: EUR, USD, GBP, CHF, JPY, CAD, AUD, SEK, NOK, DKK, PLN. I titoli di Londra
  quotati in pence vanno inseriti in sterline (con Yahoo la conversione è automatica).
- Le festività della borsa USA sono note solo con la chiave Finnhub; senza, vale l'orario normale.
- Lo storico dei titoli europei arriva da Yahoo Finance, già rettificato per gli split come
  quello di Twelve Data.
- Lo storico dei titoli USA richiede la chiave Twelve Data. Se il piano gratuito non fornisce
  un titolo, quei giorni restano vuoti e il motivo è indicato in *Dati → Storico*.
- Dividendi, cedole e imposte si registrano come movimenti di cassa classificati (*Movimenti*); il rateo è
  automatico solo per le obbligazioni in euro a tasso fisso con periodi regolari. Gli interessi maturati sui conti
  non sono calcolati (l'interesse mostrato nelle Casse è solo una stima).
- **Frazionamenti azionari (split)** non si scoprono da soli: si registrano in *Strumenti → Scheda della posizione →
  Frazionamento* (sezione 5), che rettifica operazioni e prezzi manuali.
- Finnhub consente il piano gratuito per **uso personale**.

## 11. Problemi frequenti

| Problema | Cosa fare |
|---|---|
| «La porta 8000 è già occupata» | L'app è già aperta in un'altra finestra, oppure cambia `PORTA` nel file `.env` |
| «Chiave API non valida» | Controlla di aver incollato la chiave intera nel file `.env`, senza spazi, e riavvia |
| «Limite di richieste raggiunto» | È il limite del piano gratuito: l'app riprova da sola più tardi |
| Una posizione è «non disponibile» | Apri la posizione: c'è il motivo e, se serve, il pulsante *Passa al prezzo manuale* |
| Il telefono non si collega | Stessa rete Wi-Fi? Rete impostata come «Privata»? Regola del firewall (sezione 9) |

## 12. Per chi vuole mettere mano al codice

```
avvia.py              avvio con un solo comando (prepara .venv, poi lancia l'app)
prova.py              esegue tutti i test (anche delle schermate)
avvio_windows.py      avvio automatico all'accesso a Windows (facoltativo)
app/main.py           crea il server locale (FastAPI), collega protezione, API e file dell'interfaccia
app/sicurezza/protezione.py     indirizzi consentiti, origine delle richieste, password dalla rete locale
app/api/              le API, divise per argomento (un file per tema, ognuno con il suo router):
                        contabilita.py (rotte /api/v2/: comparti, casse, aggregazioni, Dashboard, movimenti,
                        ribilanciamento, qualità dei dati); portafoglio/ (panoramica, conti, movimenti, posizioni,
                        profili, estratti, dati: annulla, CSV, copia completa); titoli/controllo.py;
                        rischio_e_timing/timing.py (grafico); aggiornamenti/ricerca.py; sicurezza/copie_e_accesso.py;
                        comuni.py ha le funzioni condivise (lettura dei campi, aggiornamento browser)
app/contabilita/      comparti, casse e perimetri (struttura), ricostruzione giornaliera (motore), TWRR e MWRR
                        (indicatori), rateo (obbligazioni), ribilanciamento e fasce (ribilancia), qualità dei dati
app/aggiornamenti/mercato/        aggiornamento periodico di prezzi e cambi, ricerca degli strumenti
app/portafoglio/calcoli.py        prezzo medio di carico, guadagni, variazione di oggi, stato dei prezzi
app/portafoglio/storico.py        valore giornaliero e ricostruzione dei giorni mancanti
app/portafoglio/regole.py         ruoli, parametri di calcolo e avviso di pareggio
app/portafoglio/csv_io.py         esportazione e importazione CSV
app/fornitori/        un modulo per ogni fonte: finnhub, twelvedata, kraken, coingecko, bce
app/db/               database SQLite: schema.py (tabelle), migrazioni.py (aggiornamenti), connessione.py (apertura)
app/sicurezza/copie.py          copie di sicurezza automatiche, copia fuori dal PC, ripristino
app/portafoglio/rendimento.py     rendimento di una posizione e confronto con l'ETF All-World
app/titoli/controllo.py      scheda Controllo: i sei passi del video (api/titoli/controllo.py)
app/titoli/valore_equo_semplice.py   blocco «Simulazione a PEG 1» / «Valore equo» del Controllo
app/sicurezza/cestino.py        righe eliminate tenute in memoria per «Annulla»
web/index.html        la pagina che carica l'interfaccia (web/vue/app.js, costruita da web-src/)
web/stile.css         stile (variabili e componenti
web-src/src/          sorgenti Vue: App.vue (pagina e menu), componenti/ (una schermata per file; quelle del menu
                        in componenti/v2/), logica/ (lo stato app.js e un file per argomento): si ricostruisce con
                        `npm run build` in web-src
web/vendor/           Chart.js
tests/                test automatici
```

Per eseguire i test (non usano Internet né i tuoi dati):

```bash
python prova.py
```

(oppure doppio clic su `prova.bat`). Dice «Tutto a posto: N test passati» oppure mostra l'errore.
Tra i test c'è la **prova delle schermate**: avvia l'app su dati finti e apre Edge o Chrome senza
finestra (circa 20 secondi), percorre le cinque sezioni e quasi tutti i moduli e fallisce se compare
anche un solo errore di JavaScript. Usa la pagina `web/prova-schermate.html`, che serve solo a questo.
Se non trova Edge o Chrome si salta da sola; `python prova.py --veloce` la salta apposta.
Gli zip del codice non si fanno più (dal 20/11/2026): il passo indietro è git, con un commit a ogni passo verificato.
Il comando completo, se serve: `.venv\Scripts\python -m unittest discover -s tests -t .`

**Versioni delle librerie.** `requirements.txt` contiene le versioni esatte con cui l'app è stata
provata, anche delle librerie «indirette»: su un altro computer o dopo una reinstallazione si ottiene
lo stesso ambiente. Per aggiornarle, in un momento scelto da te: `.venv\Scripts\python -m pip install
-U fastapi uvicorn httpx python-dotenv tzdata`, poi `python prova.py`; se passa, sostituisci le versioni
in `requirements.txt` con quelle di `.venv\Scripts\python -m pip freeze`; se non passa, rimetti il file
com'era e reinstalla (`.venv\Scripts\python -m pip install -r requirements.txt`).

Ogni fonte di prezzi è un modulo indipendente in `app/fornitori/`: per cambiare fornitore
basta sostituire quel modulo mantenendo le stesse funzioni.

Per cambiare la struttura dei dati: aggiorna `SCHEMA` in `app/db/` (schema.py, migrazioni.py) e aggiungi in fondo a
`MIGRAZIONI` una funzione che porta i database esistenti alla versione successiva. All'avvio
l'app copia il file dei dati, applica gli aggiornamenti mancanti uno alla volta e, se uno
fallisce, lo annulla per intero. Attenzione: `SCHEMA` viene eseguito *prima* delle migrazioni,
quindi non può contenere indici su colonne che i database vecchi ricevono da una migrazione.

Versioni dello schema: **1** ruoli delle posizioni e tassi dei conti; **2** collegamenti dei
movimenti (`gruppo` lega i due lati di un trasferimento tra conti, `operazione_id` lega
l'addebito o l'accredito all'acquisto o alla vendita che lo ha generato). I movimenti collegati
non si modificano da soli: un trasferimento si cambia con `PUT /api/trasferimenti/{gruppo}`,
un addebito dall'operazione. Eliminando un lato di un trasferimento si eliminano entrambi, e
«Annulla» li rimette entrambi. **3** obiettivi di risparmio (tabelle `obiettivi_risparmio` e
`obiettivi_fonti`, oggi non più lette); **4** avvisi di prezzo (oggi non più letti) (colonne
`soglia_sotto`, `soglia_sopra`, `nota_soglia`, `soglia_vista` su `strumenti`, vuote per le posizioni
esistenti); **5** costo annuo dei fondi (colonna `ter` su `strumenti`, vuota); **6** tabella
`frazionamenti` e un promemoria annuale «Rivedi le regole che cambiano» (15 gennaio), creato una
sola volta all'aggiornamento; **10** tabella `decisioni` del diario e **11** tabelle `soglie_carico` e `valore_equo` (oggi non più lette); **24** `controllo_scelte`; **25** `allarmi` (oggi serve solo all'avviso di pareggio); **26** `tesi_versioni` (copia le vecchie tesi come prima versione).

**Stile (design system).** In cima a `web/stile.css` ci sono le scale da usare per ogni misura:
testo (`--t-nota` 12 … `--t-grande` 34 px), peso (`--p-normale`, `--p-medio`, `--p-forte`),
spazi (`--s-05` 2 … `--s-8` 32 px, multipli di 4) e raggi (`--r-piccolo`, `--r-controllo`,
`--r-carta`, `--r-tondo`), oltre ai colori per il tema chiaro e scuro. Nelle regole non si
scrivono misure a mano, e nell'HTML non si usa `style="…"` (solo `:style` per i valori
calcolati, come la larghezza di una barra): per i piccoli aggiustamenti ci sono le classi di
servizio (`sopra`, `sotto-spazio`, `pila`, `maiuscolo`…). Unica eccezione voluta: i campi dei
moduli restano a 16 px, perché sotto quella misura il telefono ingrandisce la pagina.

**Aspetto «fluo» (novembre 2026).** Il tema scuro è quello predefinito (chi ha già scelto un tema
nel browser lo mantiene). Sfondo inchiostro-viola, accento viola elettrico, rialzi verde fluo,
ribassi rosa fluo; nel tema chiaro gli stessi colori hanno una versione più scura, per restare
leggibili. I colori dei grafici sono `--serie-1…5` (viola, ciano, verde, giallo, rosa) e
i componenti `Grafico*.vue` li leggono dalle variabili, quindi non vanno scritti a mano. La luce attorno agli
elementi in evidenza (totale, pulsante principale) viene da `--alone` e `--alone-testo`: spenta
nel tema chiaro. Gli importi restano del colore del testo; il fluo è solo per variazioni, stati
e grafici.

I colori di stato si danno con i toni `tono-ok`, `tono-avviso`, `tono-errore`, `tono-info`
(stessa coppia sfondo/testo in tutta l'app); le righe di un elenco ricevono da sole il filo di
separazione.
