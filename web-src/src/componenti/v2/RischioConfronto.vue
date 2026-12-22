<!-- Scheda Rendimenti della Dashboard: carte «Rischio» e «Confronto con gli obiettivi» (GET /api/v2/rischio, 2/12/2026).
     Riguardano la sola parte investita (senza casse). Volatilità sui giorni di borsa × √252; calo massimo sull'indice
     TWRR; riferimento = stessi importi, stessi giorni, divisi secondo gli obiettivi del perimetro, senza ribilanciare.
     Si ricarica quando cambia la serie della Dashboard (perimetro, periodo, aggiornamenti). Con un server di prima
     le carte non compaiono. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, euroSegno, dataIt, num } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import GraficoV2 from './GraficoV2.vue'

const dati = ref(null)
async function carica() {
  if (!app.v2.serie) return
  try { dati.value = await api('GET', '/v2/rischio?' + app.parametriV2()) } catch (e) { dati.value = null }
}
watch(() => app.v2.serie, carica, { immediate: true })

const pctS = (v) => v == null ? '—' : (v > 0 ? '+' : v < 0 ? '−' : '') + num(Math.abs(v), 2) + ' %'
const MESI = ['gennaio', 'febbraio', 'marzo', 'aprile', 'maggio', 'giugno', 'luglio', 'agosto', 'settembre', 'ottobre', 'novembre', 'dicembre']
const meseIt = (m) => { const [a, n] = m.split('-'); return MESI[Number(n) - 1] + ' ' + a }

const r = computed(() => dati.value && dati.value.rischio)
const c = computed(() => dati.value && dati.value.confronto)
const punti = computed(() => (dati.value && dati.value.punti) || [])
const giorni = computed(() => punti.value.map(p => p.data))

const cifre = computed(() => {
  const x = r.value
  if (!x) return []
  const calo = x.calo_massimo
  return [
    { nome: 'Volatilità annua', cifra: x.volatilita == null ? '—' : num(x.volatilita, 1) + ' %',
      sotto: x.volatilita == null ? 'servono almeno ' + x.min_rendimenti + ' giorni di borsa (ora ' + x.rendimenti_di_borsa + ')' : 'su ' + x.rendimenti_di_borsa + ' giorni di borsa' },
    { nome: 'Calo massimo', cifra: calo ? pctS(calo.valore) : '—',
      sotto: calo ? 'dal ' + dataIt(calo.dal) + ' al ' + dataIt(calo.al) + (calo.recuperato_il ? ', recuperato il ' + dataIt(calo.recuperato_il) : ', non ancora recuperato') : 'nessun calo nel periodo' },
    { nome: 'Peggior giorno', cifra: x.peggior_giorno ? pctS(x.peggior_giorno.valore) : '—', sotto: x.peggior_giorno ? dataIt(x.peggior_giorno.data) : '' },
    { nome: 'Peggior mese', cifra: x.peggior_mese ? pctS(x.peggior_mese.valore) : '—', sotto: x.peggior_mese ? meseIt(x.peggior_mese.mese) : '' },
  ]
})
const lineeCalo = computed(() => [{ nome: 'Calo dal massimo', valori: punti.value.map(p => p.calo), colore: '--giu' }])

const nomeRiferimento = computed(() => c.value ? c.value.composizione.map(x => num(x.peso, 0)).join('/') : '')
const lineeConfronto = computed(() => [
  { nome: 'Parte investita', valori: punti.value.map(p => p.investito), colore: '--accento' },
  { nome: 'Riferimento ' + nomeRiferimento.value, valori: punti.value.map(p => p.riferimento), colore: '--classe-materie_prime' },
  { nome: 'Denaro investito', valori: punti.value.map(p => p.apportato), colore: '--testo-2', tratteggio: true },
])
const tono = (v) => v == null || v === 0 ? '' : v > 0 ? 'su' : 'giu'
</script>

<template>
  <template v-if="r">
    <Carta titolo="Rischio della parte investita">
      <template #azioni><Aiuto>Calcoli sulla sola parte investita, senza le casse, con il rendimento che toglie l'effetto di versamenti e vendite. Volatilità: quanto oscillano i rendimenti dei giorni di borsa (il fine settimana di Bitcoin conta nel lunedì), portata all'anno con √252; è la convenzione più usata, non una previsione. Calo massimo: la discesa più ampia da un punto più alto a uno più basso.</Aiuto></template>
      <div class="v2-rischio-cifre">
        <div v-for="x in cifre" :key="x.nome">
          <div class="tenue piccolo">{{ x.nome }}</div>
          <div class="v2-rischio-cifra">{{ x.cifra }}</div>
          <div class="tenue piccolo">{{ x.sotto }}</div>
        </div>
      </div>
      <p v-if="r.storia_breve" class="avviso calmo piccolo">Solo {{ r.giorni_di_storia }} giorni di storia: con meno di un anno queste cifre dicono poco e possono cambiare molto.</p>
      <div class="v2-grafico"><GraficoV2 tipo="linee" formato="pct" :etichette="giorni" :serie="lineeCalo" descrizione="Calo dal massimo precedente, in percentuale" /></div>
    </Carta>
    <Carta v-if="c" :titolo="'Confronto con ' + nomeRiferimento">
      <template #azioni><Aiuto>Il riferimento riceve gli stessi importi, negli stessi giorni, divisi secondo gli obiettivi del perimetro ({{ c.composizione.map(x => x.nome + ' ' + num(x.peso, 0) + '%').join(', ') }}), e poi non si ribilancia; le vendite tolgono dal riferimento in proporzione. Le casse restano fuori, perché il riferimento è tutto investito.</Aiuto></template>
      <p>
        Parte investita <strong>{{ euro(c.valore) }}</strong>, riferimento <strong>{{ euro(c.riferimento) }}</strong>:
        <strong :class="tono(c.differenza)">{{ c.differenza == null ? '—' : euroSegno(c.differenza) }}</strong>
        <span class="tenue"> ({{ pctS(c.differenza_pct) }})</span>
      </p>
      <p v-if="c.senza_prezzo.length" class="avviso calmo piccolo">Mancano prezzi per {{ c.senza_prezzo.join(', ') }}: in quei giorni il riferimento non si calcola.</p>
      <div class="v2-grafico"><GraficoV2 tipo="linee" :etichette="giorni" :serie="lineeConfronto" descrizione="Parte investita, riferimento e denaro investito nel tempo" :riservato="app.riservato" /></div>
    </Carta>
  </template>
</template>
