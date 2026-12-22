<!-- Una riga di un passo: nome a sinistra, numero a destra. Se la voce ha una spiegazione, toccandola si apre sotto.
     Il colore del numero dipende dal «tono» (in linea, da guardare, dato mancante), ma c'è anche un simbolo e una parola
     nascosta per chi non distingue i colori. -->
<script setup>
import { ref } from 'vue'
import { scriviValore, nomeTono } from '../../logica/controllo.js'

const props = defineProps({ voce: { type: Object, required: true } })

const aperta = ref(false)                                   // la spiegazione è aperta?
const haNota = () => !!props.voce.nota
const eTesto = () => props.voce.tipo === 'testo'            // un testo lungo (settore, nota) va a capo sotto il nome
</script>

<template>
  <div class="ct-voce" :class="[voce.tono, { testo: eTesto() }]">
    <button type="button" class="ct-voce-riga" :disabled="!haNota()" :aria-expanded="haNota() ? aperta : null" @click="aperta = !aperta">
      <span class="ct-voce-nome">{{ voce.etichetta }}</span>
      <span class="ct-voce-valore">
        {{ scriviValore(voce) }}
        <span class="solo-lettori">{{ nomeTono(voce.tono) }}</span>
      </span>
      <svg v-if="haNota()" class="ic ct-voce-freccia" :class="{ aperta }" aria-hidden="true"><use href="#i-avanti" /></svg>
    </button>
    <p v-if="haNota() && aperta" class="ct-voce-nota">{{ voce.nota }}</p>
  </div>
</template>
