<!-- Finestra «Profilo» di una posizione: paese, settore, nota. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="'Profilo · ' + app.modale.s.nome" @invia="app.salvaProfilo()">
      <div class="due">
        <label class="campo"><span>Paese</span><input autocomplete="off" type="text" v-model="app.modale.f.paese" maxlength="40" list="elenco-paesi" placeholder="Stati Uniti, Mondo…" v-autofocus></label>
        <label class="campo"><span>Settore</span><input autocomplete="off" type="text" v-model="app.modale.f.settore" maxlength="40" list="elenco-settori" placeholder="Tecnologia, Diversificato…"></label>
      </div>
      <datalist id="elenco-paesi"><template v-for="v in app.paesiNoti" :key="v"><option :value="v"></option></template></datalist>
      <datalist id="elenco-settori"><template v-for="v in app.settoriNoti" :key="v"><option :value="v"></option></template></datalist>
      <label class="campo"><span>Nota (facoltativa)</span><textarea v-model="app.modale.f.nota_libera" rows="3" maxlength="500" placeholder="Perché l'hai comprata, cosa tenere d'occhio…"></textarea></label>
      <p class="tenue piccolo">Paese e settore servono alla ripartizione in Panoramica. Per un ETF globale scrivi «Mondo» e «Diversificato».</p>
    </FinestraModulo>
</template>
