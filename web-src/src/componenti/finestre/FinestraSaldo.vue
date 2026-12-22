<!-- Finestra «Aggiorna saldo» di un conto: scrive il saldo reale e mostra la differenza. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocusSeleziona } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="'Aggiorna saldo · ' + app.modale.conto.nome" @invia="app.salvaSaldo()">
      <p class="tenue">{{ 'Saldo registrato: ' + app.euro(app.modale.conto.saldo) }}</p>
      <label class="campo"><span>Saldo reale adesso (€)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.saldo" @blur="app.modale && (app.modale.f.saldo = app.sistema(app.modale.f.saldo, 2))" required v-autofocus-seleziona></label>
      <div class="nota-modulo">{{ app.notaDifferenza() }}</div>
    </FinestraModulo>
</template>
