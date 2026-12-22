<!-- «PEG e valore teorico»: P/E forward, PEG annuale e pluriennale, crescita usata, PEG dei comparabili, valore teorico e target degli analisti.
     Il calcolo è sul server (app/titoli/peg_valore_teorico.py): qui si mostra soltanto. Dato mancante = «—», mai un numero inventato. -->
<script setup>
import Aiuto from '../base/Aiuto.vue'
import { computed } from 'vue'
import { num } from '../../logica/formati.js'
import { scriviDistanza, simboloValuta } from '../../logica/controllo.js'

const props = defineProps({
  b: { type: Object, required: true },     // il blocco «peg_valore_teorico» della scheda
  cercando: { type: Boolean, default: false },   // i titoli simili stanno ancora arrivando
})

const dollari = (v) => (v == null ? '—' : num(v, 2, 2) + ' ' + simboloValuta())
const volte = (v, d = 1) => (v == null ? '—' : num(v, d, d) + '×')
const peg = (v) => (v == null ? 'non significativo' : num(v, 3, 3))
const pct = (v) => (v == null ? '—' : num(v, 2, 2) + '%')
const potenziale = (v) => (v == null ? '' : (v >= 0 ? '+' : '−') + num(Math.abs(v), 0) + '%')

const ORIGINI = { analisti_5_anni: 'crescita a 5 anni stimata dagli analisti', cagr_eps: 'CAGR delle stime EPS' }
const crescitaUsata = computed(() => {
  const c = props.b.crescita_usata
  return c ? `${pct(c.pct)} l'anno su ${c.anni} anni (${ORIGINI[c.origine] || c.origine})` : null
})
const affidabilita = computed(() => ({ alta: 'alta', media: 'media', bassa: 'bassa' })[props.b.affidabilita] || '—')
const target = computed(() => props.b.target_analisti)
const voceTarget = [['media', 'Medio'], ['mediana', 'Mediano'], ['minimo', 'Minimo'], ['massimo', 'Massimo']]
</script>

<template>
  <section class="carta piatta ct-ve" aria-labelledby="ct-peg-titolo">
    <header class="ct-passo-testa">
      <div>
        <h2 id="ct-peg-titolo">PEG e valore teorico</h2>
      </div>
      <Aiuto>Il valore teorico non parte da un PEG scelto a caso: usa la crescita su più anni e il PEG tipico delle società comparabili. I titoli simili sono proposti da Yahoo e non sono concorrenti certi: il loro PEG annuale è solo informativo e non entra nel PEG mediano. Si usano utili «adjusted» degli analisti, senza mescolarli con quelli dei bilanci (GAAP).</Aiuto>
    </header>

    <p v-if="b.metodo === 'non_disponibile'" class="tenue">{{ b.motivo }}</p>

    <template v-else>
      <div class="ct-ve-numeri">
        <div class="ct-numero">
          <span class="ct-numero-nome">P/E forward</span>
          <strong>{{ volte(b.pe_forward) }}</strong>
          <span class="tenue piccolo">Prezzo ÷ utile atteso ({{ dollari(b.eps_prossimo) }}).</span>
        </div>
        <div class="ct-numero">
          <span class="ct-numero-nome">PEG annuale</span>
          <strong>{{ peg(b.peg_annuale) }}</strong>
          <span class="tenue piccolo">Crescita dell'utile in un anno: {{ pct(b.crescita_annuale_pct) }}.</span>
        </div>
        <div class="ct-numero">
          <span class="ct-numero-nome">PEG pluriennale</span>
          <strong>{{ peg(b.peg_pluriennale) }}</strong>
          <span class="tenue piccolo">
            <template v-if="crescitaUsata">Crescita usata: {{ crescitaUsata }}.</template>
            <template v-else>Manca la crescita su più anni: Yahoo non l'ha per questo titolo.</template>
          </span>
        </div>
        <div class="ct-numero">
          <span class="ct-numero-nome">PEG mediano dei comparabili</span>
          <strong>{{ b.peg_mediano_comparabili == null ? '—' : num(b.peg_mediano_comparabili, 3, 3) }}</strong>
          <span class="tenue piccolo">
            <template v-if="b.n_peg_comparabili">Mediana su {{ b.n_peg_comparabili }} società.</template>
            <template v-else>Non disponibile: Yahoo non dà la crescita pluriennale dei comparabili.</template>
          </span>
        </div>
        <div class="ct-numero">
          <span class="ct-numero-nome">Valore teorico</span>
          <strong>{{ dollari(b.valore_teorico) }}</strong>
          <span class="tenue piccolo">
            <template v-if="b.valore_teorico != null">Utile atteso × crescita × PEG mediano · P/E implicito {{ volte(b.pe_implicito) }} · il prezzo sta {{ scriviDistanza(b.potenziale_teorico_pct == null ? null : (b.prezzo / b.valore_teorico - 1) * 100) }}.</template>
            <template v-else>Non calcolato. {{ b.motivo }}</template>
          </span>
        </div>
      </div>
      <p v-if="b.avviso_pe" class="ct-ve-avviso">{{ b.avviso_pe }}</p>

      <!-- Metodo distinto: valutazione relativa sui P/E forward dei comparabili (senza crescita pluriennale) -->
      <div v-if="b.valore_relativo != null" class="ct-ve-numeri">
        <div class="ct-numero">
          <span class="ct-numero-nome">Valutazione relativa (metodo diverso)</span>
          <strong>{{ dollari(b.valore_relativo) }}</strong>
          <span class="tenue piccolo">Utile atteso × P/E forward mediano dei comparabili ({{ volte(b.pe_mediano_comparabili) }}). Non tiene conto della crescita · il prezzo sta {{ scriviDistanza(b.valore_relativo ? (b.prezzo / b.valore_relativo - 1) * 100 : null) }}.</span>
        </div>
      </div>

      <p v-if="cercando" class="tenue piccolo" role="status"><span class="rotella" aria-hidden="true"></span> Cerco i titoli simili su Yahoo: il valore teorico e la valutazione relativa si aggiornano quando arrivano.</p>
      <template v-if="b.comparabili && b.comparabili.length">
        <h3>Titoli simili (suggeriti da Yahoo)</h3>
        <ul class="ct-ve-scenari" aria-label="Titoli simili">
          <li v-for="c in b.comparabili" :key="c.simbolo">
            <span>{{ c.simbolo }}</span>
            <strong>P/E forward {{ volte(c.pe_forward) }} <span class="tenue piccolo">· PEG annuale {{ peg(c.peg_annuale) }}</span></strong>
          </li>
        </ul>
      </template>

      <template v-if="target">
        <h3 class="ct-sottotitolo">Target price degli analisti ({{ target.analisti }} analisti)</h3>
        <ul class="ct-ve-scenari" aria-label="Target price degli analisti">
          <li v-for="[chiave, nome] in voceTarget" :key="chiave">
            <span>{{ nome }}</span>
            <strong>{{ dollari(target[chiave].valore) }} <span class="tenue piccolo">{{ potenziale(target[chiave].potenziale_pct) }}</span></strong>
          </li>
        </ul>
      </template>
      <p v-else class="tenue piccolo">Target price degli analisti: non disponibili.</p>

      <p class="tenue piccolo">
        Fonte: {{ b.fonte }}<template v-if="b.data">, aggiornato il {{ b.data }}</template>.
        Affidabilità delle stime: {{ affidabilita }}<template v-if="b.analisti_eps != null"> ({{ b.analisti_eps }} analisti sull'utile del prossimo esercizio)</template>.
      </p>
    </template>
  </section>
</template>
