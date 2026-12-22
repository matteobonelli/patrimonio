<!-- AnagraficaStrumento: i dati fissi di uno strumento (ISIN, tipo, valuta, mercato, moltiplicatore, fonte, asset class)
     con i pulsanti Scheda e Modifica. Si mostra nella riga aperta delle tabelle di Strumenti e Storico. -->
<script setup>
import { computed } from 'vue'
import { app } from '../../logica/app.js'
import { num } from '../../logica/formati.js'
import Icona from '../base/Icona.vue'

const props = defineProps({ id: { type: Number, required: true } })
const TIPI = { azione: 'Azione', etf: 'ETF', cripto: 'Cripto', obbligazione: 'Obbligazione' }
const FONTI = { finnhub: 'Finnhub', yahoo: 'Yahoo', kraken: 'Kraken', coingecko: 'CoinGecko', manuale: 'Manuale' }
const s = computed(() => app.strumentiV2.find(x => x.id === props.id) || null)
// la scheda della posizione (andamento, fonte dei prezzi, frazionamento, profilo) c'è per i titoli che l'app conosce come posizioni
const haScheda = computed(() => (app.dati.posizioni || []).some((p) => p.id === props.id))
</script>

<template>
  <div v-if="s" class="anagrafica">
    <span>ISIN {{ s.isin || '—' }}</span>
    <span>Ticker {{ s.ticker || s.simbolo || '—' }}</span>
    <span>{{ TIPI[s.classe] || s.classe }} · {{ s.valuta }}<template v-if="s.borsa"> · {{ s.borsa }}</template></span>
    <span v-if="s.fattore !== 1">Moltiplicatore {{ num(s.fattore, 4) }}</span>
    <span>Prezzi da {{ FONTI[s.fonte] || s.fonte }}</span>
    <span class="una-riga"><span v-for="(q, c) in s.classi" :key="c" class="classe-chip"><span class="campione" :style="{ background: 'var(--classe-' + c + ')' }"></span>{{ app.nomeClasse(c) }} {{ num(q, 0) }} %</span></span>
    <span v-if="s.rateo_motivo" class="pastiglia stato-stimato" :title="'Rateo: ' + s.rateo_motivo">dati cedola</span>
    <span class="a-lato">
      <button v-if="haScheda" class="pulsante piccolo" @click.stop="app.apriPosizione(s.id)">Apri la scheda</button>
      <button class="icona-btn" title="Modifica" :aria-label="'Modifica ' + s.nome" @click.stop="app.apriStrumentoV2(s)"><Icona nome="matita" /></button>
    </span>
  </div>
</template>
