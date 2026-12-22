<!-- Campo: etichetta + casella di testo, numero o data, collegata con v-model.
     <Campo etichetta="Nome" v-model="f.nome" maxlength="80" required fuoco />
     decimali="2": a fine digitazione riscrive l'importo (virgola, 2 cifre) come faceva app.sistema().
     fuoco: porta il cursore nel campo all'apertura; seleziona: lo porta e seleziona il testo.
     Gli altri attributi (required, placeholder, maxlength, :disabled...) vanno alla casella; v-show alla riga. -->
<script setup>
import { nextTick, onMounted, ref } from 'vue'
import { sistema } from '../../logica/formati.js'

defineOptions({ inheritAttrs: false })
const props = defineProps({
  modelValue: { default: '' },
  etichetta: { type: String, required: true },
  tipo: { type: String, default: 'text' },
  decimali: { type: Number, default: null },
  fuoco: Boolean,
  seleziona: Boolean,
})
const emit = defineEmits(['update:modelValue'])
const casella = ref(null)

onMounted(() => {
  if (props.fuoco || props.seleziona) nextTick(() => { casella.value.focus(); if (props.seleziona) casella.value.select() })
})
const alCambio = (e) => emit('update:modelValue', e.target.value)
const allaFine = () => { if (props.decimali != null) emit('update:modelValue', sistema(props.modelValue, props.decimali)) }
</script>

<template>
  <label class="campo">
    <span>{{ etichetta }}</span>
    <input ref="casella" v-bind="$attrs" autocomplete="off" :type="tipo" :inputmode="decimali != null ? 'decimal' : undefined" :value="modelValue" @input="alCambio" @blur="allaFine">
    <slot />
  </label>
</template>
