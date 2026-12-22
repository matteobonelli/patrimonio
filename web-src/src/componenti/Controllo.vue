<!-- Schermata «Controllo»: i sei passi del video per capire se un titolo vale, uno sotto l'altro.
     1 Che azienda è · 2 I ricavi crescono · 3 L'utile è vero · 4 Cassa, debito e azioni · 5 Flusso di cassa libero · 6 Quanto costa.
     Qui c'è solo il «cosa mostrare»: i calcoli sono sul server (app/titoli/controllo.py), la scrittura dei numeri in
     logica/controllo.js, e ogni pezzo della pagina è un componente nella cartella controllo/. L'unica cosa che salva è il margine
     netto futuro del «Valore equo» (titoli in perdita), in ControlloValoreEquo.vue, e solo per le azioni che possiedi: una sigla
     controllata dalla casella (azione non in portafoglio) si legge e basta, il margine si può provare ma non si salva. -->
<script setup>
import Aiuto from './base/Aiuto.vue'
import Carta from './base/Carta.vue'
import Pulsante from './base/Pulsante.vue'
import { ref, computed, watch } from 'vue'
import { app } from '../logica/app.js'
import { leggiControllo, leggiControlloSigla, messaggioErrore, valutaScheda } from '../logica/controllo.js'
import ControlloScelta from './controllo/ControlloScelta.vue'
import ControlloRiepilogo from './controllo/ControlloRiepilogo.vue'
import ControlloAttenzioni from './controllo/ControlloAttenzioni.vue'
import ControlloPasso from './controllo/ControlloPasso.vue'
import ControlloValoreEquo from './controllo/ControlloValoreEquo.vue'
import ControlloPegValore from './controllo/ControlloPegValore.vue'

// Le azioni che si possono controllare: quelle che possiedi.
// Aperto dalla scheda di una posizione («Controllo»): apre subito quell'azione.
watch(() => app.controlloRichiesto, (id) => {
  if (!id) return
  app.controlloRichiesto = null
  apri(id)
}, { immediate: true })

const titoli = computed(() => (app.dati.posizioni || [])
  .filter((p) => p.classe === 'azione' && !p.chiusa))

const sceltoId = ref(null)       // il titolo aperto
const libera = ref('')           // la sigla aperta dalla casella (azione non in portafoglio)
let prova = { margine: '' }   // il margine provato sulla sigla libera (non si salvano)
const scheda = ref(null)         // la sua scheda, come l'ha calcolata il server
const errore = ref('')
const inCorso = ref(false)       // sto aspettando il server
const lenta = ref(false)         // la lettura dura da più di 12 secondi: si offre «Riprova»
const cercando = ref(false)      // la scheda è già visibile e sto aspettando i titoli simili (molte chiamate a Yahoo: arrivano dopo)
const lette = {}                 // le schede già lette in questa sessione: tornare a un titolo non richiede un'altra lettura

// Attesa lunga: dopo 12 secondi compare «Riprova», dopo 40 la lettura si interrompe con un errore. Ogni nuova lettura
// annulla la precedente; `corrente` serve a ignorare la risposta di una lettura già sostituita.
const SECONDI_LENTA = 12
const SECONDI_MASSIMI = 40
let controllore = null
let corrente = null
let timerLenta = null
let timerMassimo = null
function ferma() {
  clearTimeout(timerLenta); clearTimeout(timerMassimo)
  lenta.value = false
}
function avvia() {
  ferma()
  if (controllore) controllore.abort()
  controllore = new AbortController()
  const c = controllore
  corrente = c.signal
  timerLenta = setTimeout(() => { lenta.value = true }, SECONDI_LENTA * 1000)
  timerMassimo = setTimeout(() => c.abort(), SECONDI_MASSIMI * 1000)
  return c.signal
}

// Se il server dice che i titoli simili non sono ancora stati cercati, li chiede ora: la scheda è già a schermo e viene sostituita
// da quella completa. `rilettura` serve a non applicare una risposta arrivata dopo che hai cambiato titolo.
async function completa(rilettura, leggi, applica) {
  if (!scheda.value || !scheda.value.comparabili_in_arrivo) return
  cercando.value = true
  try {
    const piena = await leggi()
    if (rilettura()) applica(piena)
  } catch (e) {
    // i titoli simili sono un di più: se non arrivano la scheda resta com'è
  } finally {
    if (rilettura()) cercando.value = false
  }
}

async function apri(id, rileggi = false) {
  sceltoId.value = id
  libera.value = ''
  errore.value = ''
  if (lette[id] && !rileggi) {
    if (controllore) controllore.abort()   // una lettura ancora in corso di un altro titolo non serve più
    corrente = null; ferma(); inCorso.value = false; cercando.value = false
    scheda.value = lette[id]
    return
  }
  scheda.value = null
  cercando.value = false
  inCorso.value = true
  const segnale = avvia()
  try {
    const letta = await leggiControllo(id, false, segnale)
    lette[id] = letta
    if (segnale === corrente) scheda.value = letta
  } catch (e) {
    if (segnale === corrente) errore.value = messaggioErrore(e)
  } finally {
    if (segnale === corrente) { inCorso.value = false; ferma() }
  }
  if (segnale !== corrente) return
  await completa(() => sceltoId.value === id, () => leggiControllo(id, true), (s) => { lette[id] = scheda.value = s })
}

// La sigla scritta nella casella: se è una delle tue azioni si apre quella, altrimenti si controlla come titolo libero.
function cerca(testo) {
  const sigla = testo.trim().toUpperCase()
  const mio = titoli.value.find((t) => [t.sigla, t.simbolo].some((x) => x && String(x).toUpperCase() === sigla))
  if (mio) return apri(mio.id)
  sceltoId.value = null
  libera.value = sigla
  prova = { margine: '' }
  return leggiLibera()
}

async function leggiLibera() {
  const sigla = libera.value
  errore.value = ''
  scheda.value = null
  cercando.value = false
  inCorso.value = true
  const segnale = avvia()
  try {
    const letta = await leggiControlloSigla(sigla, prova, false, segnale)
    if (segnale === corrente && libera.value === sigla) scheda.value = letta
  } catch (e) {
    if (segnale === corrente && libera.value === sigla) errore.value = messaggioErrore(e)
  } finally {
    if (segnale === corrente) { inCorso.value = false; ferma() }
  }
  if (segnale !== corrente) return
  await completa(() => libera.value === sigla, () => leggiControlloSigla(sigla, prova, true), (s) => { scheda.value = s })
}

// «Prova» sul valore equo di una sigla libera: si rilegge la scheda col nuovo margine, senza salvare. Se il server
// rifiuta il valore (per esempio un margine oltre il 100%) si torna ai valori di prima e l'errore lo scrive il valore equo.
async function provaScelte(scelte) {
  const prima = prova
  prova = { ...prova, ...scelte }
  try {
    const letta = await leggiControlloSigla(libera.value, prova)
    scheda.value = letta
  } catch (e) {
    prova = prima
    throw e
  }
}

// Dopo aver salvato il margine si rilegge la scheda senza il «Leggo i bilanci…» (il server ha già i bilanci in memoria).
async function dopoSalvataggio() {
  const id = sceltoId.value
  try {
    lette[id] = await leggiControllo(id)
    if (sceltoId.value === id) scheda.value = lette[id]
  } catch (e) {
    errore.value = messaggioErrore(e)
  }
}

// La valuta con cui si scrivono gli importi segue la scheda aperta (dollari per la SEC, la valuta della società per Yahoo).
watch(scheda, (s) => { valutaScheda.codice = (s && s.titolo && s.titolo.valuta) || 'USD' })

const aperto = computed(() => sceltoId.value !== null || libera.value !== '')
const rileggi = () => (libera.value ? leggiLibera() : apri(sceltoId.value, true))

// Si legge solo quando apri la schermata (e non a ogni apertura dell'app), poi il primo titolo parte da solo.
watch([() => app.vista, titoli], () => {
  if (app.vista === 'controllo' && !aperto.value && titoli.value.length) apri(titoli.value[0].id)
}, { immediate: true })
</script>

<template>
  <div class="intestazione">
    <h1>Controllo</h1>
    <Pulsante piccolo v-if="aperto" :disabled="inCorso" @click="rileggi" icona="aggiorna">Rileggi
    </Pulsante>
  </div>
  <p class="tenue ct-intro">Sei domande da farsi prima di comprare un'azione.
    <Aiuto>Puoi controllare le azioni che hai o cercarne un'altra per nome, sigla o ISIN.</Aiuto></p>

  <ControlloScelta :titoli="titoli" :scelto="sceltoId" :libera="libera" @scegli="apri" @cerca="cerca" />

  <Carta v-if="!aperto" class="vuoto">
    <p>Non hai ancora azioni da controllare. Scrivi qui sopra il nome o la sigla di un'azione (per esempio OMGX o SAP.DE) per vederne la scheda.</p>
  </Carta>

  <template v-else>
    <Carta v-if="inCorso" class="vuoto">
      <p role="status"><span class="rotella" aria-hidden="true"></span> Leggo i bilanci…</p>
      <p v-if="lenta" class="tenue">Ci sta mettendo più del solito. <Pulsante piccolo icona="aggiorna" @click="rileggi">Riprova</Pulsante></p>
    </Carta>
    <Carta v-else-if="errore"   role="alert" class="vuoto">
      <p>{{ errore }}</p>
      <p><Pulsante piccolo icona="aggiorna" @click="rileggi">Riprova</Pulsante></p>
    </Carta>

    <!-- Il titolo non ha il controllo (ETF, cripto, azioni non USA, sigla sconosciuta) -->
    <Carta v-else-if="scheda && !scheda.disponibile" class="vuoto">
      <h2>{{ scheda.titolo.nome }}</h2>
      <p>{{ scheda.motivo }}</p>
    </Carta>

    <template v-else-if="scheda">
      <p v-if="libera" class="tenue ct-libera"><strong>{{ scheda.titolo.nome }}</strong> · non è nel tuo portafoglio: la scheda si legge e basta, non salva niente.</p>
      <ControlloRiepilogo :scheda="scheda" />
      <ControlloAttenzioni :attenzioni="scheda.attenzioni" />
      <div class="ct-passi">
        <ControlloPasso v-for="passo in scheda.passi" :key="passo.id" :passo="passo" />
      </div>
      <!-- Un server avviato prima di questa funzione non manda i blocchi: allora non si mostrano -->
      <ControlloPegValore v-if="scheda.peg_valore_teorico" :b="scheda.peg_valore_teorico" :cercando="cercando" />
      <!-- Solo per i titoli in perdita (margine futuro): la «Simulazione a PEG 1» dei titoli in utile è sostituita dal blocco PEG qui sopra -->
      <ControlloValoreEquo v-if="scheda.valore_equo && scheda.valore_equo.tipo === 'perdita'":ve="scheda.valore_equo" :strumento-id="scheda.titolo.id" :prova-fn="provaScelte" @salvato="dopoSalvataggio" />
      <footer class="ct-fonti tenue piccolo">
        <p v-for="a in scheda.avvisi_dati" :key="a" class="ct-avviso-dati">{{ a }}</p>
        <p v-for="f in scheda.fonti" :key="f">{{ f }}</p>
        <p>Sono calcoli e segnali di lettura, non consigli. I numeri vengono dai bilanci depositati alla SEC (azioni USA) o da Yahoo Finance (meno completi e non ufficiali) e dalle stime degli analisti. Le soglie dei colori sono quelle del video o ipotesi, e si possono cambiare in app/titoli/controllo.py.</p>
      </footer>
    </template>
  </template>
</template>
