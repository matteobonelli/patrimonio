<!-- Carta «Interessi dei conti» nella schermata Conti (dati versione 34, GET /api/v2/interessi): per ogni conto con un
     tasso, il tasso in vigore e fino a quando è garantito, gli interessi maturati nel mese e, per gli ultimi mesi,
     attesi contro incassati. Gli attesi sono una stima (saldo di ogni giorno × tasso / 365, meno la ritenuta se il conto
     accredita il netto). Con un server di prima la carta non compare. -->
<script setup>
import { ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, euroSegno, dataIt, num } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
async function carica() {
  try { dati.value = await api('GET', '/v2/interessi') } catch (e) { dati.value = null }
}
watch(() => app.dati.revisione, carica, { immediate: true })

const contoDi = (id) => (app.conti || []).find(c => c.id === id)
function stato(r) {
  if (!r.accredito) return { testo: '—', classe: 'tenue' }
  if (r.incassati === null) return { testo: 'atteso il ' + dataIt(r.accredito), classe: 'tenue' }
  if (!r.incassati) return { testo: 'non registrati', classe: 'tenue' }
  return { testo: euro(r.incassati), classe: '' }
}
</script>

<template>
  <Carta v-if="dati && dati.conti.length" titolo="Interessi dei conti" piegabile chiave="conti-interessi">
    <template #azioni><Aiuto>Gli interessi attesi sono una stima: per ogni giorno, saldo di fine giornata × tasso annuo lordo in vigore / 365; se il conto accredita al netto si toglie la ritenuta del {{ num(dati.ritenuta_pct, 0) }}%. La banca può usare un calcolo diverso (giorni, arrotondamenti, tetti di saldo): una piccola differenza è normale. Gli incassati sono i movimenti classificati come interessi vicino al giorno dell'accredito.</Aiuto></template>
    <div v-for="c in dati.conti" :key="c.conto_id" class="v2-interessi-conto">
      <div class="v2-interessi-testa">
        <strong>{{ c.nome }}</strong>
        <span class="tenue">
          {{ c.tasso != null ? 'tasso ' + num(c.tasso, 2) + '% lordo' : 'nessun tasso' }}<template v-if="c.tasso_fino_al"> · garantito fino al {{ dataIt(c.tasso_fino_al) }}</template>
          · {{ c.interessi_giorno ? 'accredito il ' + c.interessi_giorno + ' di ogni mese' : "giorno dell'accredito non indicato" }}
          · {{ c.interessi_netti ? 'netti' : 'lordi' }}
        </span>
        <Pulsante v-if="contoDi(c.conto_id)" piccolo icona="matita" @click="app.apriConto(contoDi(c.conto_id))">Modifica</Pulsante>
      </div>
      <p class="piccolo">Maturati questo mese finora: <strong>{{ euro(c.maturati_mese) }}</strong></p>
      <table v-if="c.mesi.length" class="v2-tabella">
        <thead><tr><th>Mese</th><th class="num">Attesi</th><th class="num">Incassati</th><th class="num">Differenza</th></tr></thead>
        <tbody>
          <tr v-for="r in c.mesi" :key="r.nome">
            <td>{{ r.nome }}<span v-if="r.dati_dal" class="tenue piccolo"> · conto nei dati dal {{ dataIt(r.dati_dal) }}: attesi parziali</span></td>
            <td class="num">{{ euro(r.attesi) }}</td>
            <td class="num" :class="stato(r).classe">{{ stato(r).testo }}</td>
            <td class="num">{{ r.differenza == null ? '—' : euroSegno(r.differenza) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </Carta>
</template>
