<!-- «Registra il PAC» (2/12/2026): gli acquisti del PAC del mese in una sola finestra, già compilati come la carta
     «PAC di questo mese» (normale o indirizzato). Ogni riga: importo e prezzo → quantità (ricalcolata), commissioni.
     Si può togliere una riga o aggiungerne una. «Registra» manda tutto insieme: o entrano tutti gli acquisti o nessuno.
     Stato in app.modale (tipo «v2pac»), aperto da app.apriRegistraPac(). -->
<script setup>
import { computed } from 'vue'
import { app } from '../../logica/app.js'
import { campo, euro, leggiNumero } from '../../logica/formati.js'
import { quantitaPer } from '../../logica/contabilita.js'
import FinestraModulo from './FinestraModulo.vue'
import Pulsante from '../base/Pulsante.vue'

const m = computed(() => app.modale)
const f = computed(() => app.modale.f)
const n = (v) => Number(leggiNumero(v)) || 0

/** Euro di una riga: quantità × prezzo × fattore / cambio + commissioni. */
const euroRiga = (r) => n(r.quantita) * n(r.prezzo) * (r.fattore || 1) / (r.cambio || 1) + n(r.commissioni)
const totale = computed(() => f.value.righe.reduce((s, r) => s + euroRiga(r), 0))
const cassa = computed(() => {
  const c = (m.value.comparti || []).find(x => String(x.id) === f.value.comparto_id)
  return c && c.cassa_id ? app.casseV2.find(k => k.id === c.cassa_id) : null
})
const scarto = computed(() => totale.value - m.value.pac.mancante)
/** Strumenti che si possono aggiungere: quelli con un obiettivo non ancora nelle righe, poi tutti gli altri. */
const liberi = computed(() => app.strumentiV2.filter(s => !f.value.righe.some(r => r.strumento_id === String(s.id))))

function daImporto(r) {
  const q = quantitaPer(n(r.importo), n(r.prezzo), r.cambio, r.fattore)
  r.quantita = q === null ? '' : campo(q)
}
function daQuantita(r) {
  const e = n(r.quantita) * n(r.prezzo) * (r.fattore || 1) / (r.cambio || 1)
  r.importo = e > 0 ? campo(e.toFixed(2)) : ''
}
function scegli(r) {
  const p = (m.value.strumenti || []).find(s => String(s.strumento_id) === r.strumento_id)
  const s = app.strumentiV2.find(x => String(x.id) === r.strumento_id) || {}
  Object.assign(r, { nome: s.nome || '', valuta: p ? p.valuta : (s.valuta || 'EUR'), cambio: p ? (p.cambio || 1) : 1,
                     fattore: p ? p.fattore : (s.fattore || 1), prezzo: p ? campo(p.prezzo) : '', provenienza: p ? p.provenienza : '' })
  daImporto(r)
}
function aggiungi() {
  f.value.righe.push({ strumento_id: '', nome: '', valuta: 'EUR', cambio: 1, fattore: 1, provenienza: '', stato: '',
                       importo: '', prezzo: '', quantita: '', commissioni: '0' })
}
function togli(i) { f.value.righe.splice(i, 1) }
</script>

<template>
  <FinestraModulo titolo="Registra il PAC" :sottotitolo="'PAC di ' + m.pac.mese + ' · ' + (m.stato === 'verde' ? 'normale' : 'indirizzato')"
                  :testo-salva="'Registra ' + (f.righe.length === 1 ? '1 acquisto' : f.righe.length + ' acquisti')"
                  :disattiva-salva="!f.righe.length" @invia="app.salvaRegistraPac()">
    <div v-if="m.pac.registrato > 0" class="nota-modulo">
      Questo mese hai già registrato {{ euro(m.pac.registrato) }} di {{ euro(m.pac.importo) }}: qui c'è solo la parte che manca ({{ euro(m.pac.mancante) }}), divisa con le stesse proporzioni.
    </div>
    <div class="due">
      <label class="campo"><span>Data</span><input type="date" v-model="f.data" :max="app.dati.oggi" required></label>
      <label class="campo"><span>Comparto</span>
        <select v-model="f.comparto_id" required><option value="">Scegli…</option>
          <template v-for="c in m.comparti" :key="c.id"><option :value="String(c.id)">{{ c.nome }}</option></template></select></label>
    </div>

    <fieldset v-for="(r, i) in f.righe" :key="i" class="v2-pac-riga">
      <legend>
        <template v-if="r.nome">{{ r.nome }}</template>
        <select v-else v-model="r.strumento_id" @change="scegli(r)" aria-label="Strumento" required>
          <option value="">Scegli lo strumento…</option>
          <template v-for="s in liberi" :key="s.id"><option :value="String(s.id)">{{ s.nome }}</option></template>
        </select>
        <button type="button" class="collegamento" @click="togli(i)" :aria-label="'Togli ' + (r.nome || 'la riga')">Togli</button>
      </legend>
      <div class="v2-pac-campi">
        <label class="campo"><span>Importo (€)</span><input type="text" inputmode="decimal" v-model="r.importo" @input="daImporto(r)"></label>
        <label class="campo"><span>Prezzo in {{ r.valuta }}</span><input type="text" inputmode="decimal" v-model="r.prezzo" required @input="daImporto(r)"></label>
        <label class="campo"><span>Quantità</span><input type="text" inputmode="decimal" v-model="r.quantita" required @input="daQuantita(r)"></label>
        <label class="campo"><span>Commissioni</span><input type="text" inputmode="decimal" v-model="r.commissioni" placeholder="0,00"></label>
      </div>
      <div v-if="r.provenienza" class="tenue piccolo">Prezzo: {{ r.provenienza }}<template v-if="r.stato === 'stimato'"> (stimato)</template>. Correggilo con quello eseguito, se lo hai.</div>
    </fieldset>
    <Pulsante piccolo @click="aggiungi()" :disabled="!liberi.length">Aggiungi uno strumento</Pulsante>

    <div class="nota-modulo">
      Totale {{ euro(totale) }} su {{ euro(m.pac.mancante) }} del PAC<template v-if="Math.abs(scarto) >= 0.5"> ({{ scarto > 0 ? 'oltre di ' : 'mancano ' }}{{ euro(Math.abs(scarto)) }})</template>.
      <template v-if="cassa"> Esce dalla cassa {{ cassa.nome }} (oggi {{ euro(cassa.saldo) }}).</template>
      <template v-else-if="f.comparto_id"> Il comparto non ha una cassa: gli acquisti non muovono liquidità.</template>
      Le quantità sono calcolate con l'ultimo prezzo dell'app: se importi l'estratto conto, l'app le collega e le corregge con quelle vere.
    </div>
  </FinestraModulo>
</template>
