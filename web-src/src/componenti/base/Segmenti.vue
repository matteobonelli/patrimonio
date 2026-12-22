<!-- Segmenti: scelta di una sola voce tra poche (come il tema).
     <Segmenti larghi etichetta="Tema" :opzioni="[{ valore: 'auto', testo: 'Auto' }]" :model-value="x" @update:model-value="f" /> -->
<script setup>
defineProps({
  modelValue: { default: null },
  opzioni: { type: Array, required: true },   // [{ valore, testo }]
  etichetta: { type: String, default: '' },
  larghi: Boolean,
})
defineEmits(['update:modelValue'])
</script>

<template>
  <div class="segmenti" :class="{ larghi }" role="group" :aria-label="etichetta || undefined">
    <button v-for="o in opzioni" :key="o.valore" type="button" :aria-pressed="modelValue === o.valore" @click="$emit('update:modelValue', o.valore)">{{ o.testo }}</button>
  </div>
</template>
