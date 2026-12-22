<!-- Carta «Da fare» in cima alla Dashboard (GET /api/v2/promemoria): il PAC del mese non ancora registrato e i
     promemoria scaduti o in arrivo nei prossimi giorni, con «Fatto». Senza niente da fare resta una riga sottile
     da cui si aprono i prossimi promemoria e il modulo per aggiungerne. Con un server di prima (senza la rotta) non compare.
     Dal 2/12/2026 anche la «Chiusura di <mese>» (GET /api/v2/chiusura): una riga finché la lista non è tutta fatta, che si
     apre sulle voci; «Leggi il resoconto» chiede alla Dashboard di aprire la scheda Resoconto (evento `scheda`).
     Dal 2/12/2026 anche la «Dichiarazione dei redditi» (GET /api/v2/dichiarazione): da aprile a ottobre, finché le tre
     voci non sono segnate; con un server di prima non compare. Nella chiusura, «Prova» apre in sola lettura l'ultima
     copia esterna (POST /api/copia-esterna/prova).
     Dal 2/12/2026 anche gli estratti conto nuovi trovati nella cartella scelta in Dati (GET /api/estratti/cartella):
     «Importa» apre l'anteprima di sempre, «Ignora» non lo ripropone; con un server di prima non compaiono. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, dataIt } from '../../logica/formati.js'
import Pulsante from '../base/Pulsante.vue'

const emit = defineEmits(['scheda'])
const dati = ref(null)
const chiusura = ref(null)
const chiusuraAperta = ref(false)
const dichiarazione = ref(null)
const dichiarazioneAperta = ref(false)
const aperto = ref(false)
const cartella = ref(null)             // estratti trovati nella cartella scelta (server dal 2/12/2026)
const salvando = ref(false)
const RIPETI = [['', 'Una volta sola'], ['mensile', 'Ogni mese'], ['trimestrale', 'Ogni trimestre'], ['annuale', 'Ogni anno']]
const NOMI_RIPETI = Object.fromEntries(RIPETI)
const vuoto = () => ({ data: '', titolo: '', ripeti: '', testo: '' })
const nuovo = ref(vuoto())

async function carica() {
  const perimetro = app.v2.perimetro
  try {
    const r = await api('GET', '/v2/promemoria?perimetro=' + encodeURIComponent(perimetro))
    if (app.v2.perimetro === perimetro) dati.value = r
  } catch (e) {
    dati.value = null                       // server di prima o errore: la carta non compare
  }
  try { chiusura.value = await api('GET', '/v2/chiusura') } catch (e) { chiusura.value = null }
  try { dichiarazione.value = await api('GET', '/v2/dichiarazione') } catch (e) { dichiarazione.value = null }
  try { cartella.value = await api('GET', '/estratti/cartella') } catch (e) { cartella.value = null }
}
// si ricarica cambiando perimetro e a ogni modifica dei dati (per esempio un acquisto registrato)
watch(() => [app.v2.perimetro, app.dati.revisione], carica, { immediate: true })

const pac = computed(() => dati.value && dati.value.pac && !dati.value.pac.fatto ? dati.value.pac : null)
const urgenti = computed(() => dati.value ? dati.value.promemoria.filter(p => p.stato !== 'futuro') : [])
const prossimi = computed(() => dati.value ? dati.value.promemoria.filter(p => p.stato === 'futuro') : [])
// movimenti che si ripetono (server dalla versione 33): da registrare solo dal giorno della scadenza, poi nei «Prossimi»
const ricorrenti = computed(() => dati.value && dati.value.ricorrenti ? dati.value.ricorrenti : [])
const daRegistrare = computed(() => ricorrenti.value.filter(r => r.stato === 'scaduto'))
const ricorrentiProssimi = computed(() => ricorrenti.value.filter(r => r.stato !== 'scaduto'))
// il primo in arrivo, fra promemoria e movimenti che si ripetono (per la riga «niente per ora»)
const prossimo = computed(() => [...prossimi.value, ...ricorrentiProssimi.value.map(r => ({ data: r.prossima, titolo: r.descrizione }))]
  .sort((x, y) => x.data.localeCompare(y.data))[0] || null)
const quantiProssimi = computed(() => prossimi.value.length + ricorrentiProssimi.value.length)
// interessi dei conti (server dalla versione 34): arrivati e non registrati, tassi garantiti che stanno per finire
const interessi = computed(() => (dati.value && dati.value.interessi && dati.value.interessi.da_registrare) || [])
const avvisiTasso = computed(() => (dati.value && dati.value.interessi && dati.value.interessi.avvisi_tasso) || [])
// spese previste (server dalla versione 35): scadute o entro 30 giorni
const spese = computed(() => (dati.value && dati.value.spese_previste) || [])
// chiusura del mese chiuso: conta come una voce finché non è tutta fatta
const chiusuraDaFare = computed(() => chiusura.value && chiusura.value.fatte < chiusura.value.totale ? chiusura.value : null)
const dichiarazioneDaFare = computed(() => dichiarazione.value && dichiarazione.value.da_fare ? dichiarazione.value : null)
// estratti scaricati nella cartella scelta che porterebbero qualcosa di nuovo; un errore della cartella conta come voce
const estrattiTrovati = computed(() => (cartella.value && cartella.value.file) || [])
const erroreCartella = computed(() => (cartella.value && cartella.value.errore) || '')
const daFare = computed(() => estrattiTrovati.value.length + (erroreCartella.value ? 1 : 0) + (chiusuraDaFare.value ? 1 : 0) + (dichiarazioneDaFare.value ? 1 : 0) + urgenti.value.length + daRegistrare.value.length + (pac.value ? 1 : 0)
  + interessi.value.length + avvisiTasso.value.length + spese.value.length)

function giorniA(iso) {
  const [a, m, g] = iso.split('-').map(Number), [oa, om, og] = dati.value.oggi.split('-').map(Number)
  return Math.round((Date.UTC(a, m - 1, g) - Date.UTC(oa, om - 1, og)) / 86400000)
}
function quando(p) {
  const n = giorniA(p.data)
  if (n < 0) return { classe: 'stato-mancante', testo: n === -1 ? 'Da ieri' : 'Da ' + -n + ' giorni' }
  if (n === 0) return { classe: 'stato-stimato', testo: 'Oggi' }
  return { classe: 'stato-disponibile', testo: n === 1 ? 'Domani' : 'Tra ' + n + ' giorni' }
}

async function segnaFatto(p) {
  try {
    const r = await api('POST', '/v2/promemoria/' + p.id + '/fatto', {})
    app.avvisa(r.prossima ? `Fatto. Prossima volta: ${dataIt(r.prossima)}.` : 'Fatto.')
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  }
}
function togli(p) {
  app.chiedi('Togliere il promemoria?', `${p.titolo} · ${dataIt(p.data)}. Non si può annullare.`, async () => {
    await api('DELETE', '/v2/promemoria/' + p.id)
    app.avvisa('Promemoria tolto.')
    await carica()
  })
}
function contiDi(r) {
  return r.tipo === 'trasferimento' ? `${r.conto} → ${r.a_conto}` : (r.tipo === 'entrata' ? 'entrata su ' : 'uscita da ') + r.conto
}
const registrando = ref(null)          // { id, data, importo } del movimento che si sta confermando
function apriRegistra(r) {
  registrando.value = { id: r.id, data: r.prossima, importo: String(r.importo) }
}
async function registra(r) {
  if (salvando.value) return
  salvando.value = true
  try {
    const esito = await api('POST', '/v2/ricorrenti/' + r.id + '/registra',
                            { data: registrando.value.data, importo: registrando.value.importo })
    app.avvisa(`Registrato. Prossima volta: ${dataIt(esito.prossima)}.`)
    registrando.value = null
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
function spesaFatta(s) {
  const dopo = s.ripeti === 'annuale' ? "Passa alla stessa data dell'anno prossimo." : 'Si chiude e non conta più.'
  app.chiedi('Spesa fatta?', `${s.nome}, ${euro(s.importo)}. ${dopo} Il movimento sul conto arriva dall'estratto o lo scrivi in Movimenti.`, async () => {
    await api('POST', '/v2/spese-previste/' + s.id + '/fatta', {})
    app.avvisa('Segnata come fatta.')
    await carica()
  })
}
function salta(r) {
  app.chiedi('Saltare questo mese?', `${r.descrizione} del ${dataIt(r.prossima)}: nessun movimento, si passa al mese dopo.`, async () => {
    const esito = await api('POST', '/v2/ricorrenti/' + r.id + '/salta', {})
    app.avvisa(`Saltato. Prossima volta: ${dataIt(esito.prossima)}.`)
    await carica()
  })
}

const interesse = ref(null)            // { conto_id, data, importo, periodo } degli interessi che si stanno confermando
function apriInteresse(i) {
  interesse.value = { conto_id: i.conto_id, data: i.accredito > dati.value.oggi ? dati.value.oggi : i.accredito,
                      importo: String(i.stimati).replace('.', ','), periodo: i.periodo }
}
async function registraInteresse() {
  if (salvando.value) return
  salvando.value = true
  try {
    const x = interesse.value
    await api('POST', '/v2/interessi/registra', { conto_id: x.conto_id, data: x.data, importo: x.importo,
                                                  descrizione: 'Interessi di ' + x.periodo })
    app.avvisa('Interessi registrati.')
    interesse.value = null
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
function aggiornaTasso(a) {
  const c = (app.conti || []).find(x => x.id === a.conto_id)
  if (c) app.apriConto(c); else app.vai('liquidita')
}

const VAI = { estratti: 'dati', strumenti: 'strumenti', ribilanciamento: 'ribilanciamento', dati: 'dati', movimenti: 'movimenti' }
const ETICHETTE = { prova: 'Prova', estratti: 'Importa', strumenti: 'Apri', ribilanciamento: 'Apri', dati: 'Apri', resoconto: 'Leggi' }
async function segnaVoce(v, fatto = true) {
  try {
    chiusura.value = await api('POST', '/v2/chiusura/segna', { voce: v.id, fatto })
    if (chiusura.value.fatte === chiusura.value.totale) app.avvisa('Chiusura di ' + chiusura.value.nome + ' completata.')
  } catch (e) {
    app.avvisa(e.message, 'errore')
  }
}
async function segnaDichiarazione(v, fatto = true) {
  try {
    dichiarazione.value = await api('POST', '/v2/dichiarazione/segna', { voce: v.id, fatto })
    if (fatto && dichiarazione.value.fatte === dichiarazione.value.totale) app.avvisa('Dichiarazione dei redditi ' + dichiarazione.value.anno + ': tutto fatto.')
  } catch (e) {
    app.avvisa(e.message, 'errore')
  }
}
async function vaiVoce(v) {
  if (v.azione === 'prova') {          // prova della copia esterna: si fa da qui, senza cambiare schermata
    if (await app.provaCopiaEsterna()) {
      try { chiusura.value = await api('GET', '/v2/chiusura') } catch (e) { /* resta la lista di prima */ }
    }
    return
  }
  if (v.azione === 'resoconto') { segnaVoce(v); emit('scheda', 'resoconto'); return }
  app.vai(VAI[v.azione] || 'cruscotto')
}

function cosaPorta(f) {
  const n = f.novita, parti = []
  if (n.operazioni) parti.push(n.operazioni + (n.operazioni === 1 ? ' operazione' : ' operazioni'))
  if (n.movimenti) parti.push(n.movimenti + (n.movimenti === 1 ? ' movimento' : ' movimenti'))
  if (n.dividendi) parti.push(n.dividendi + (n.dividendi === 1 ? ' dividendo' : ' dividendi'))
  return parti.join(', ') + (parti.length ? ' da importare' : '')
}
function scaricato(f) {
  const [giorno, ora] = f.modificato.split('T')
  return 'scaricato il ' + dataIt(giorno) + ' alle ' + ora
}
async function ignoraEstratto(f) {
  try {
    cartella.value = await api('POST', '/estratti/cartella/ignora', { nome: f.nome })
    app.avvisa('Non lo propongo più. Puoi sempre importarlo da Dati.')
  } catch (e) {
    app.avvisa(e.message, 'errore')
  }
}

async function aggiungi() {
  if (salvando.value) return
  salvando.value = true
  try {
    await api('POST', '/v2/promemoria', nuovo.value)
    app.avvisa('Promemoria aggiunto.')
    nuovo.value = vuoto()
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
</script>

<template>
  <section v-if="dati" class="carta v2-dafare" :class="{ calma: !daFare }" aria-labelledby="titolo-dafare">
    <div class="carta-testa">
      <h2 id="titolo-dafare">Da fare <span v-if="daFare" class="pastiglia stato-stimato">{{ daFare }}</span>
        <span v-else class="tenue v2-dafare-niente">niente per ora<template v-if="prossimo"> · prossimo {{ dataIt(prossimo.data) }}, {{ prossimo.titolo }}</template></span></h2>
      <button type="button" class="collegamento" :aria-expanded="aperto" @click="aperto = !aperto">
        {{ aperto ? 'Chiudi' : 'Prossimi e nuovo' + (quantiProssimi ? ' (' + quantiProssimi + ')' : '') }}</button>
    </div>

    <ul v-if="daFare" class="v2-dafare-elenco">
      <li v-for="f in estrattiTrovati" :key="'e' + f.impronta">
        <span class="pastiglia stato-stimato">Estratto</span>
        <div class="v2-dafare-testo"><strong>Nuovo estratto {{ f.conto || f.banca }}</strong>
          <div class="tenue">{{ f.nome }} · {{ scaricato(f) }} · {{ cosaPorta(f) }}</div></div>
        <Pulsante piccolo @click="ignoraEstratto(f)" :aria-label="'Non proporre più ' + f.nome">Ignora</Pulsante>
        <Pulsante piccolo primario @click="app.apriEstrattoTrovato(f.nome)" :aria-label="'Importa ' + f.nome">Importa</Pulsante>
      </li>
      <li v-if="erroreCartella">
        <span class="pastiglia stato-mancante">Estratti</span>
        <div class="v2-dafare-testo"><strong>{{ erroreCartella }}</strong>
          <div class="tenue">{{ cartella.cartella }}</div></div>
        <Pulsante piccolo primario @click="app.vai('dati')">Dati</Pulsante>
      </li>
      <li v-if="chiusuraDaFare" class="v2-dafare-chiusura">
        <span class="pastiglia stato-stimato">Mese</span>
        <div class="v2-dafare-testo"><strong>Chiusura di {{ chiusuraDaFare.nome }}</strong>
          <div class="tenue">{{ chiusuraDaFare.fatte }} di {{ chiusuraDaFare.totale }} fatte: estratti, controllo col broker, resoconto e qualche verifica</div></div>
        <Pulsante piccolo primario :aria-expanded="chiusuraAperta" @click="chiusuraAperta = !chiusuraAperta">{{ chiusuraAperta ? 'Chiudi' : 'Apri' }}</Pulsante>
        <ol v-if="chiusuraAperta" class="v2-chiusura-voci">
          <li v-for="v in chiusuraDaFare.voci" :key="v.id" :class="{ fatta: v.fatto }">
            <span class="v2-chiusura-segno" :class="v.fatto ? 'su' : 'tenue'" aria-hidden="true">{{ v.fatto ? '✓' : '○' }}</span>
            <div class="v2-dafare-testo"><span :class="{ tenue: v.fatto }">{{ v.titolo }}</span><span class="solo-lettori">{{ v.fatto ? ' (fatto)' : ' (da fare)' }}</span>
              <div class="tenue piccolo">{{ v.testo }}<template v-if="v.a_mano"> · segnata a mano</template></div></div>
            <template v-if="!v.fatto">
              <Pulsante piccolo @click="vaiVoce(v)">{{ ETICHETTE[v.azione] || 'Apri' }}</Pulsante>
              <Pulsante v-if="v.azione !== 'resoconto'" piccolo @click="segnaVoce(v)" :aria-label="'Segna come fatta: ' + v.titolo">Fatto</Pulsante>
            </template>
            <button v-else-if="v.a_mano" type="button" class="collegamento piccolo" @click="segnaVoce(v, false)">annulla</button>
          </li>
        </ol>
      </li>
      <li v-if="dichiarazioneDaFare" class="v2-dafare-chiusura">
        <span class="pastiglia stato-stimato">Anno</span>
        <div class="v2-dafare-testo"><strong>Dichiarazione dei redditi {{ dichiarazioneDaFare.anno }}</strong>
          <div class="tenue">{{ dichiarazioneDaFare.fatte }} di {{ dichiarazioneDaFare.totale }} fatte: resoconto fiscale del broker e due verifiche</div></div>
        <Pulsante piccolo primario :aria-expanded="dichiarazioneAperta" @click="dichiarazioneAperta = !dichiarazioneAperta">{{ dichiarazioneAperta ? 'Chiudi' : 'Apri' }}</Pulsante>
        <ol v-if="dichiarazioneAperta" class="v2-chiusura-voci">
          <li v-for="v in dichiarazioneDaFare.voci" :key="v.id" :class="{ fatta: v.fatto }">
            <span class="v2-chiusura-segno" :class="v.fatto ? 'su' : 'tenue'" aria-hidden="true">{{ v.fatto ? '✓' : '○' }}</span>
            <div class="v2-dafare-testo"><span :class="{ tenue: v.fatto }">{{ v.titolo }}</span><span class="solo-lettori">{{ v.fatto ? ' (fatto)' : ' (da fare)' }}</span>
              <div class="tenue piccolo">{{ v.testo }}</div></div>
            <template v-if="!v.fatto">
              <Pulsante piccolo @click="emit('scheda', 'tasse')">Fonti</Pulsante>
              <Pulsante piccolo @click="segnaDichiarazione(v)" :aria-label="'Segna come fatta: ' + v.titolo">Fatto</Pulsante>
            </template>
            <button v-else type="button" class="collegamento piccolo" @click="segnaDichiarazione(v, false)">annulla</button>
          </li>
        </ol>
      </li>
      <li v-if="pac">
        <span class="pastiglia stato-stimato">PAC</span>
        <div class="v2-dafare-testo"><strong>PAC di {{ pac.mese }}</strong>
          <div class="tenue">registrati {{ euro(pac.registrato, 0) }} su {{ euro(pac.importo, 0) }}: mancano {{ euro(pac.mancante, 0) }}</div></div>
        <Pulsante piccolo primario @click="app.apriRegistraPac()" :aria-label="'Registra il PAC di ' + pac.mese">Registra</Pulsante>
      </li>
      <li v-for="r in daRegistrare" :key="'r' + r.id" class="v2-dafare-ricorrente">
        <span class="pastiglia" :class="quando({ data: r.prossima }).classe">{{ quando({ data: r.prossima }).testo }}</span>
        <div class="v2-dafare-testo"><strong>{{ r.descrizione }} · {{ euro(r.importo) }}</strong>
          <div class="tenue">{{ contiDi(r) }} · {{ dataIt(r.prossima) }}</div></div>
        <template v-if="!registrando || registrando.id !== r.id">
          <Pulsante piccolo @click="salta(r)" :aria-label="'Salta questo mese: ' + r.descrizione">Salta</Pulsante>
          <Pulsante piccolo primario @click="apriRegistra(r)" :aria-label="'Registra ' + r.descrizione">Registra</Pulsante>
        </template>
        <form v-else class="v2-dafare-registra" @submit.prevent="registra(r)">
          <label class="campo"><span>Data</span><input type="date" v-model="registrando.data" :max="dati.oggi" required></label>
          <label class="campo"><span>Importo (€)</span><input type="text" inputmode="decimal" v-model="registrando.importo" required></label>
          <div class="piede">
            <Pulsante piccolo @click="registrando = null">Annulla</Pulsante>
            <Pulsante piccolo primario type="submit" :disabled="salvando">Conferma</Pulsante>
          </div>
        </form>
      </li>
      <li v-for="i in interessi" :key="'i' + i.conto_id" class="v2-dafare-ricorrente">
        <span class="pastiglia" :class="quando({ data: i.accredito }).classe">{{ quando({ data: i.accredito }).testo }}</span>
        <div class="v2-dafare-testo"><strong>Interessi di {{ i.periodo }} · circa {{ euro(i.stimati) }}</strong>
          <div class="tenue">entrata su {{ i.conto }} · stima: scrivi la cifra che vedi nella banca</div></div>
        <Pulsante v-if="!interesse || interesse.conto_id !== i.conto_id" piccolo primario @click="apriInteresse(i)" :aria-label="'Registra gli interessi di ' + i.periodo + ' su ' + i.conto">Registra</Pulsante>
        <form v-else class="v2-dafare-registra" @submit.prevent="registraInteresse">
          <label class="campo"><span>Data</span><input type="date" v-model="interesse.data" :max="dati.oggi" required></label>
          <label class="campo"><span>Importo (€)</span><input type="text" inputmode="decimal" v-model="interesse.importo" required></label>
          <div class="piede">
            <Pulsante piccolo @click="interesse = null">Annulla</Pulsante>
            <Pulsante piccolo primario type="submit" :disabled="salvando">Conferma</Pulsante>
          </div>
        </form>
      </li>
      <li v-for="s in spese" :key="'s' + s.id">
        <span class="pastiglia" :class="quando({ data: s.data }).classe">{{ quando({ data: s.data }).testo }}</span>
        <div class="v2-dafare-testo"><strong>{{ s.nome }} · {{ euro(s.importo) }}</strong>
          <div class="tenue">spesa prevista su {{ s.conto }} · {{ dataIt(s.data) }}<template v-if="s.da_parte < s.importo - 0.5"> · da parte {{ euro(s.da_parte, 0) }}</template></div></div>
        <Pulsante piccolo primario @click="spesaFatta(s)" :aria-label="'Fatta: ' + s.nome">Fatta</Pulsante>
      </li>
      <li v-for="a in avvisiTasso" :key="'t' + a.conto_id">
        <span class="pastiglia" :class="a.scaduto ? 'stato-mancante' : 'stato-stimato'">Tasso</span>
        <div class="v2-dafare-testo"><strong>{{ a.conto }}: tasso garantito {{ a.scaduto ? 'finito il' : 'fino al' }} {{ dataIt(a.fino_al) }}</strong>
          <div class="tenue">Controlla il nuovo tasso nella banca e scrivilo nel conto (Nuovo tasso e data).</div></div>
        <Pulsante piccolo primario @click="aggiornaTasso(a)" :aria-label="'Aggiorna il tasso di ' + a.conto">Aggiorna</Pulsante>
      </li>
      <li v-for="p in urgenti" :key="p.id">
        <span class="pastiglia" :class="quando(p).classe">{{ quando(p).testo }}</span>
        <div class="v2-dafare-testo"><strong>{{ p.titolo }}</strong>
          <div class="tenue">{{ dataIt(p.data) }}<template v-if="p.ripeti"> · {{ NOMI_RIPETI[p.ripeti].toLowerCase() }}</template><template v-if="p.testo"> · {{ p.testo }}</template></div></div>
        <Pulsante piccolo primario @click="segnaFatto(p)" :aria-label="'Segna come fatto: ' + p.titolo">Fatto</Pulsante>
      </li>
    </ul>

    <div v-if="aperto" class="v2-dafare-altro">
      <h3 class="titoletto">Prossimi</h3>
      <p v-if="!prossimi.length && !ricorrentiProssimi.length" class="tenue piccolo">Nessun altro promemoria.</p>
      <ul v-if="ricorrentiProssimi.length" class="v2-dafare-elenco">
        <li v-for="r in ricorrentiProssimi" :key="'r' + r.id">
          <span class="pastiglia" :class="quando({ data: r.prossima }).classe">{{ dataIt(r.prossima) }}</span>
          <div class="v2-dafare-testo"><strong>{{ r.descrizione }} · {{ euro(r.importo) }}</strong>
            <div class="tenue">Ogni mese · {{ contiDi(r) }}</div></div>
          <Pulsante piccolo @click="app.vai('liquidita')">Conti</Pulsante>
        </li>
      </ul>
      <ul v-if="prossimi.length" class="v2-dafare-elenco">
        <li v-for="p in prossimi" :key="p.id">
          <span class="pastiglia" :class="quando(p).classe">{{ dataIt(p.data) }}</span>
          <div class="v2-dafare-testo"><strong>{{ p.titolo }}</strong>
            <div class="tenue"><template v-if="p.ripeti">{{ NOMI_RIPETI[p.ripeti] }}</template><template v-else>Una volta sola</template><template v-if="p.testo"> · {{ p.testo }}</template></div></div>
          <Pulsante piccolo pericolo @click="togli(p)" :aria-label="'Togli il promemoria ' + p.titolo">Togli</Pulsante>
        </li>
      </ul>
      <h3 class="titoletto">Nuovo promemoria</h3>
      <form @submit.prevent="aggiungi">
        <div class="due">
          <label class="campo"><span>Titolo</span><input type="text" v-model="nuovo.titolo" maxlength="120" required></label>
          <label class="campo"><span>Data</span><input type="date" v-model="nuovo.data" required></label>
          <label class="campo"><span>Ripeti</span><select v-model="nuovo.ripeti">
            <option v-for="r in RIPETI" :key="r[0]" :value="r[0]">{{ r[1] }}</option></select></label>
          <label class="campo"><span>Nota (facoltativa)</span><input type="text" v-model="nuovo.testo" maxlength="500"></label>
        </div>
        <div class="piede"><Pulsante primario type="submit" :disabled="salvando">Aggiungi</Pulsante></div>
      </form>
    </div>
  </section>
</template>
