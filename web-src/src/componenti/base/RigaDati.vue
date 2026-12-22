<!-- RigaDati: una riga di un elenco (titolo, dettaglio a sinistra; valore o pulsanti a destra).
     <RigaDati titolo="Dividendi" dettaglio="Già compresi...">  <span class="num">+12 €</span>  </RigaDati>
     Per un testo a sinistra più ricco usa lo slot «sinistra». -->
<script setup>
defineProps({ titolo: { type: String, default: '' }, dettaglio: { type: String, default: '' } })
</script>

<template>
  <div class="riga-dati">
    <div>
      <slot name="sinistra"><strong>{{ titolo }}</strong><span v-if="dettaglio" class="tenue">{{ dettaglio }}</span></slot>
    </div>
    <slot />
  </div>
</template>
