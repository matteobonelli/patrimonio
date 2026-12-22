<!-- Finestra «Aggiorna prezzo» manuale di una posizione. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocusSeleziona } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Aggiorna prezzo" :sottotitolo="app.modale.s.nome" @invia="app.salvaPrezzo()">
      <div class="due">
        <label class="campo"><span>{{ 'Prezzo' + (app.modale.s.quotazione === 'percentuale' ? ' (% del nominale)' : ' (' + app.modale.s.valuta + ')') }}</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.prezzo" required v-autofocus-seleziona></label>
        <label class="campo"><span>Data del prezzo</span><input autocomplete="off" type="date" v-model="app.modale.f.data" :max="app.dati.oggi" required></label>
      </div>
    </FinestraModulo>
</template>
