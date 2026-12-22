<!-- Finestra «Trasferimento» tra due conti. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="app.modale.id ? 'Modifica trasferimento' : 'Nuovo trasferimento'" @invia="app.salvaTrasferimento()">
      <div class="nota-modulo">Sposta denaro tra due tuoi conti: la liquidità totale non cambia.</div>
      <div class="due">
        <label class="campo"><span>Da</span>
          <select v-model="app.modale.f.da_conto_id"><template v-for="c in app.dati.conti" :key="c.id"><option :value="c.id" :selected="String(c.id) === String(app.modale.f.da_conto_id)">{{ c.nome }}</option></template></select></label>
        <label class="campo"><span>A</span>
          <select v-model="app.modale.f.a_conto_id"><template v-for="c in app.dati.conti" :key="c.id"><option :value="c.id" :selected="String(c.id) === String(app.modale.f.a_conto_id)">{{ c.nome }}</option></template></select></label>
      </div>
      <div class="due">
        <label class="campo"><span>Importo (€)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.importo" @blur="app.modale && (app.modale.f.importo = app.sistema(app.modale.f.importo, 2))" required placeholder="0,00" v-autofocus></label>
        <label class="campo"><span>Data</span><input autocomplete="off" type="date" v-model="app.modale.f.data" :max="app.dati.oggi" required></label>
      </div>
      <label class="campo"><span>Descrizione (facoltativa)</span><input autocomplete="off" type="text" v-model="app.modale.f.descrizione" maxlength="200"></label>
    </FinestraModulo>
</template>
