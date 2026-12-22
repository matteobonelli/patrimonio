<!-- CampoScelta: etichetta + menu a tendina.
     <CampoScelta etichetta="Tipo" v-model="f.tipo" :opzioni="app.tipiConto" />
     opzioni: oggetto {codice: nome}, oppure elenco di testi, oppure elenco di {valore, testo}.
     vuoto="Non indicato": aggiunge in cima la voce con valore "". -->
<script setup>
import { computed } from 'vue'

const props = defineProps({
  modelValue: { default: '' },
  etichetta: { type: String, required: true },
  opzioni: { type: [Object, Array], required: true },
  vuoto: { type: String, default: '' },
})
defineOptions({ inheritAttrs: false })
const emit = defineEmits(['update:modelValue'])

// Rimanda il valore originale (anche un numero), non il testo che il browser darebbe sempre come stringa.
const scegli = (e, emit) => {
  const i = e.target.selectedIndex - (props.vuoto ? 1 : 0)
  emit('update:modelValue', i < 0 ? '' : voci.value[i].valore)
}

const voci = computed(() => {
  const o = props.opzioni
  if (Array.isArray(o)) return o.map((x) => (x !== null && typeof x === 'object' ? x : { valore: x, testo: String(x) }))
  return Object.entries(o).map(([valore, testo]) => ({ valore, testo }))
})
</script>

<template>
  <label class="campo">
    <span>{{ etichetta }}</span>
    <select v-bind="$attrs" :value="modelValue" @change="scegli($event, emit)">
      <option v-if="vuoto" value="">{{ vuoto }}</option>
      <option v-for="v in voci" :key="v.valore" :value="v.valore" :selected="String(v.valore) === String(modelValue)">{{ v.testo }}</option>
    </select>
    <slot />
  </label>
</template>
