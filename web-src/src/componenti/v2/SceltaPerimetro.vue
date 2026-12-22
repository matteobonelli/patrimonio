<!-- SceltaPerimetro: su quale perimetro (tutto, aggregazione, comparto) lavora la schermata; facoltativi periodo e ratei. -->
<script setup>
import { app } from '../../logica/app.js'
import Aiuto from '../base/Aiuto.vue'
defineProps({ periodo: Boolean, ratei: Boolean })
</script>

<template>
  <div class="v2-scelte">
    <label class="campo compatto"><span>Perimetro</span>
      <select :value="app.v2.perimetro" @change="app.v2Scegli('perimetro', $event.target.value); $event.target.value = app.v2.perimetro">
        <optgroup v-for="g in [['tutto', 'Generale'], ['aggregazione', 'Aggregazioni'], ['comparto', 'Comparti']]" :key="g[0]" :label="g[1]">
          <template v-for="p in app.perimetriV2.filter(x => x.tipo === g[0])" :key="p.chiave"><option :value="p.chiave">{{ p.nome }}</option></template>
        </optgroup>
      </select>
    </label>
    <template v-if="periodo">
      <label class="campo compatto"><span>Periodo</span>
        <select :value="app.v2.periodo" @change="app.v2Scegli('periodo', $event.target.value)">
          <template v-for="p in (app.v2.struttura ? app.v2.struttura.periodi : [])" :key="p.id"><option :value="p.id">{{ p.nome }}</option></template>
        </select>
      </label>
      <template v-if="app.v2.periodo === 'personalizzato'">
        <label class="campo compatto"><span>Dal</span><input type="date" v-model="app.v2.dal" :max="app.dati.oggi" @change="app.v2Carica()"></label>
        <label class="campo compatto"><span>Al</span><input type="date" v-model="app.v2.al" :max="app.dati.oggi" @change="app.v2Carica()"></label>
      </template>
    </template>
    <label v-if="ratei" class="interruttore" title="Valorizzazione delle obbligazioni a corso secco o tel quel (con il rateo maturato)">
      <input type="checkbox" :checked="app.v2.telquel" @change="app.v2Scegli('telquel', $event.target.checked)">
      <span>Ratei inclusi</span>
    </label>
    <Aiuto v-if="ratei">Con i ratei inclusi le obbligazioni valgono «tel quel», cioè con la cedola maturata dall'ultimo stacco; senza, a corso secco (solo il prezzo).</Aiuto>
  </div>
</template>
