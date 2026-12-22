<!-- FinestraModulo: lo scheletro di ogni finestra con un modulo: titolo con «Chiudi», campi, errore, Annulla/Salva.
     <FinestraModulo titolo="Nuovo conto" @invia="app.salvaConto()"> ...campi... </FinestraModulo>
     sottotitolo: riga piccola sotto il titolo. testoSalva: scritta del pulsante principale (di norma «Salva»).
     disattivaSalva: blocca il pulsante principale oltre a quando l'app è occupata.
     Slot «piede»: sostituisce Annulla/Salva con i pulsanti che vuoi tu (dentro <div class="piede">).
     L'errore e lo stato «occupato» li legge da soli dall'app (app.erroreModulo, app.occupato). -->
<script setup>
import { app } from '../../logica/app.js'
import Icona from '../base/Icona.vue'
import Pulsante from '../base/Pulsante.vue'
import ErroreModulo from '../base/ErroreModulo.vue'

defineProps({
  titolo: { type: String, required: true },
  sottotitolo: { type: String, default: '' },
  testoSalva: { type: String, default: 'Salva' },
  disattivaSalva: Boolean,
})
defineEmits(['invia'])
</script>

<template>
  <form class="modulo" @submit.prevent="$emit('invia')">
    <div class="modale-testa">
      <div v-if="sottotitolo"><h2>{{ titolo }}</h2><div class="tenue piccolo">{{ sottotitolo }}</div></div>
      <h2 v-else>{{ titolo }}</h2>
      <button type="button" class="icona-btn" @click="app.chiudiModale()" aria-label="Chiudi"><Icona nome="chiudi" /></button>
    </div>
    <slot />
    <ErroreModulo :testo="app.erroreModulo" />
    <slot name="piede">
      <div class="piede">
        <Pulsante @click="app.chiudiModale()">Annulla</Pulsante>
        <Pulsante primario type="submit" :disabled="app.occupato || disattivaSalva">{{ testoSalva }}</Pulsante>
      </div>
    </slot>
  </form>
</template>
