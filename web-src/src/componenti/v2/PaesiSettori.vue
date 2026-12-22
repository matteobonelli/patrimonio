<!-- Paesi e settori delle posizioni aperte (tutto il patrimonio): spostata qui dalla vecchia schermata «Analisi».
     Paese e settore si scelgono nella scheda della posizione, con «Profilo e nota». -->
<script setup>
import { computed } from 'vue'
import { app } from '../../logica/app.js'
import { num } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'

const dati = computed(() => app.dati)
const haProfili = computed(() => (dati.value.posizioni || []).some((p) => !p.chiusa && (p.paese || p.settore)))
const gruppi = computed(() => [
  { titolo: 'Per paese', voci: dati.value.per_paese || [] },
  { titolo: 'Per settore', voci: dati.value.per_settore || [] },
])
</script>

<template>
  <Carta v-if="haProfili" titolo="Paesi e settori">
    <template #azioni><Aiuto>Su tutto il patrimonio investito. Paese e settore si scelgono nella scheda della posizione («Profilo e nota»).</Aiuto></template>
    <div class="doppia-quota">
      <div v-for="g in gruppi" :key="g.titolo">
        <h3 class="titoletto">{{ g.titolo }}</h3>
        <div v-for="v in g.voci" :key="v.nome" class="quota-riga" :class="{ tenue: v.nome === 'Non indicato' }">
          <div class="quota-testa"><span>{{ v.nome }}</span><span class="num">{{ num(v.quota, 1, 1) + '%' }}</span></div>
          <div class="quota-barra" aria-hidden="true"><span :style="'width:' + Math.min(100, v.quota) + '%'"></span></div>
        </div>
      </div>
    </div>
  </Carta>
</template>
