<!-- Finestra «Copia fuori dal PC»: cartella della copia giornaliera esterna. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Copia fuori dal PC" @invia="app.salvaCopiaEsterna()">
      <label class="campo"><span>Percorso completo della cartella</span><input type="text" v-model="app.modale.f.cartella" required placeholder="D:\Copie\Patrimonio" autocomplete="off" v-autofocus></label>
      <p class="tenue piccolo">Ogni giorno l'app ci mette una copia e tiene le ultime 30; gli altri file della cartella non vengono toccati. Ora ne fa una di prova: se non riesce a scrivere, non salva nulla.</p>
    </FinestraModulo>
</template>
