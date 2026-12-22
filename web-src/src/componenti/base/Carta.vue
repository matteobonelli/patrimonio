<!-- Carta: il riquadro con titolo. <Carta titolo="Allocazione" piatta> ... </Carta>
     Lo slot «azioni» mette pulsanti a destra del titolo. Altre classi passano alla carta.
     Con `piegabile` e una `chiave`, sul telefono (sotto 820 px) la carta parte chiusa e si apre toccando il titolo
     o la freccia; la scelta resta in memoria (localStorage «piega:<chiave>»). Sugli schermi larghi è sempre aperta
     (le regole di .piegabile in stile.css valgono solo sul telefono). -->
<script setup>
import { ref } from 'vue'

const props = defineProps({ titolo: { type: String, default: '' }, piatta: Boolean, piegabile: Boolean, chiave: { type: String, default: '' } })

const memoria = () => 'piega:' + (props.chiave || props.titolo)
const aperta = ref((() => { try { return localStorage.getItem(memoria()) === '1' } catch (e) { return false } })())
function cambia() {
  aperta.value = !aperta.value
  try { localStorage.setItem(memoria(), aperta.value ? '1' : '0') } catch (e) { /* non indispensabile */ }
}
/** Tocco sul titolo: apre o chiude, ma solo sul telefono e non se il tocco era su un pulsante dell'intestazione. */
function tocca(evento) {
  if (props.piegabile && !evento.target.closest('button, a, input, select') && window.matchMedia('(max-width: 819.98px)').matches) cambia()
}
</script>

<template>
  <div class="carta" :class="{ piatta, piegabile, aperta: piegabile && aperta }">
    <div v-if="titolo || $slots.azioni" class="carta-testa" @click="tocca">
      <h2>{{ titolo }}</h2>
      <slot name="azioni" />
      <button v-if="piegabile" type="button" class="piega-tasto" :aria-expanded="aperta"
              :aria-label="(aperta ? 'Chiudi' : 'Apri') + ' «' + titolo + '»'" @click.stop="cambia"><span aria-hidden="true"></span></button>
    </div>
    <slot />
  </div>
</template>
