<!-- «PAC di questo mese»: il PAC mensile salvato per il perimetro, diviso secondo la regola a tre zone.
     Tutto in verde → PAC normale (secondo gli obiettivi); una classe in gialla → PAC indirizzato (come «Nuovi fondi / PAC»,
     con i soli soldi del PAC); una in rossa → anche PIC o vendita. Usato in Ribilanciamento (esteso) e Dashboard (compatto). -->
<script setup>
import { computed } from 'vue'
import { euro, num } from '../../logica/formati.js'
import { divisionePac, testoRientro } from '../../logica/contabilita.js'
import { app } from '../../logica/app.js'
import Pulsante from '../base/Pulsante.vue'

const props = defineProps({ sim: { type: Object, default: null }, compatto: Boolean })

// divisione del PAC (normale o indirizzato, con la quota minima): la stessa della finestra «Registra il PAC»
const divisione = computed(() => divisionePac(props.sim))
const pac = computed(() => divisione.value.pac)
const stato = computed(() => divisione.value.stato)
const quota = computed(() => divisione.value.quota)
const normale = computed(() => divisione.value.normale)
const indirizzato = computed(() => divisione.value.indirizzato)
const residuo = computed(() => (props.sim && props.sim.liquidita_residua) || 0)
/** Liquidità delle casse oltre la riserva (in % per cassa e fissa del perimetro): il PAC non la tocca.
 *  Campi già dati dalla simulazione; con un server che non li ha la riga non compare. */
const oltreRiserva = computed(() => (props.sim && 'liquidita_usabile' in props.sim) ? props.sim.liquidita_usabile : null)
const saldoCasse = computed(() => ((props.sim && props.sim.casse) || []).reduce((s, c) => s + (c.saldo || 0), 0))
/** Spese previste (server dalla versione 35): quota già da parte sulle casse del perimetro, fuori dalla liquidità da investire. */
const speseDaParte = computed(() => (props.sim && props.sim.riserva_spese) || 0)
const riservaTotale = computed(() => ((props.sim && props.sim.casse) || []).reduce((s, c) => s + (c.riserva || 0), 0)
  + ((props.sim && props.sim.riserva_fissa) || 0) + speseDaParte.value)
const scoperta = computed(() => (props.sim && props.sim.carenza_riserva) || 0)
const gennaio = new Date().getMonth() === 0
const elenco = (righe) => righe.map(r => r.nome + ' ' + euro(r.importo)).join(' · ')
</script>

<template>
  <template v-if="pac !== null">
    <!-- Dashboard: una riga -->
    <div v-if="compatto && pac > 0" class="piccolo">
      <template v-if="stato === 'verde'"><strong>PAC di questo mese ({{ euro(pac, 0) }}), tutto in verde: PAC normale.</strong> {{ elenco(normale) }}</template>
      <template v-else><strong>PAC di questo mese ({{ euro(pac, 0) }}), indirizzato:</strong> {{ elenco(indirizzato) || 'nessun acquisto possibile' }}<template v-if="quota"> · di cui {{ euro(quota.importo, 0) }} quota minima su {{ quota.nome }}</template></template>
      <template v-if="gennaio"> · Gennaio: ribilanciamento annuale, riporta tutto agli obiettivi.</template>
    </div>
    <!-- Ribilanciamento: la carta -->
    <div v-else-if="!compatto">
      <p v-if="pac <= 0" class="tenue piccolo">Scrivi il <strong>PAC mensile</strong> nella carta Simulazione e salva: qui vedrai come dividerlo ogni mese.</p>
      <template v-else>
        <p class="piccolo">
          <span class="pastiglia" :class="{ verde: 'stato-disponibile', gialla: 'stato-stimato', rossa: 'stato-mancante' }[stato]">{{ { verde: 'Tutto in verde', gialla: 'Una classe in gialla', rossa: 'Una classe in rossa' }[stato] }}</span>
          {{ stato === 'verde' ? 'PAC normale: si divide secondo gli obiettivi.' : 'PAC indirizzato: va alle classi sotto peso, niente acquisti su quelle sopra.' }}
        </p>
        <p v-if="quota" class="piccolo">Quota minima: <strong>{{ euro(quota.importo, 0) }}</strong> ({{ num(quota.pct, 0) }} % del PAC) vanno comunque su {{ quota.nome }}<template v-if="stato !== 'verde'">; il resto è indirizzato</template>.</p>
        <table class="v2-tabella">
          <thead><tr><th>Strumento</th><th class="num">{{ stato === 'verde' ? 'PAC normale' : 'PAC indirizzato' }}</th><th v-if="stato !== 'verde'" class="num tenue">Normale, per confronto</th></tr></thead>
          <tbody>
            <tr v-for="r in normale" :key="r.nome">
              <td>{{ r.nome }}</td>
              <td class="num"><strong>{{ euro(stato === 'verde' ? r.importo : ((indirizzato.find(x => x.nome === r.nome) || {}).importo || 0)) }}</strong></td>
              <td v-if="stato !== 'verde'" class="num tenue">{{ euro(r.importo) }}</td>
            </tr>
          </tbody>
        </table>
        <p v-if="stato !== 'verde' && sim.rientro" class="piccolo"><strong>Per tornare in verde:</strong> {{ testoRientro(sim.rientro) }}
          <span class="tenue">Prezzi fermi: è un ordine di grandezza, non una previsione.</span></p>
        <p v-if="stato !== 'verde' && residuo > 0.5" class="tenue piccolo">Restano {{ euro(residuo) }} per i lotti minimi: passano al mese dopo.</p>
        <p v-if="oltreRiserva !== null && oltreRiserva >= 50" class="piccolo">
          <strong>Liquidità oltre la riserva: {{ euro(oltreRiserva, 0) }}</strong>
          <span class="tenue"> (casse {{ euro(saldoCasse, 0) }}, riserva {{ euro(riservaTotale, 0) }}<template v-if="speseDaParte >= 1">, di cui {{ euro(speseDaParte, 0) }} tenuti da parte per le spese previste</template>).</span>
<template v-if="stato === 'rossa'"> Può servire per il PIC che chiede la regola: guarda «Simula».</template>
        </p>
        <p v-else-if="oltreRiserva !== null && scoperta >= 1" class="piccolo">Riserva scoperta di {{ euro(scoperta, 0) }}: nelle casse c'è meno della riserva<template v-if="speseDaParte >= 1"> (che comprende {{ euro(speseDaParte, 0) }} già da parte per le spese previste)</template>.</p>
        <p v-if="stato === 'rossa'" class="piccolo">C'è una classe in zona rossa: oltre al PAC la regola chiede un PIC o una vendita. Guarda «Simula» qui sotto.</p>
        <div class="v2-pac-registra">
          <Pulsante primario piccolo @click="app.apriRegistraPac()">Registra il PAC</Pulsante>
          <span class="tenue piccolo">Apre gli acquisti già compilati: li correggi e li registri tutti insieme.</span>
        </div>
        <p v-if="gennaio" class="piccolo">Gennaio: ribilanciamento annuale. Riporta tutto agli obiettivi anche se è in verde, prima con PAC e soldi nuovi, vendendo solo se serve («Simula»).</p>

      </template>
    </div>
  </template>
</template>
