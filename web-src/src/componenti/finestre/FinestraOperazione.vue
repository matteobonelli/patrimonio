<!-- Finestra «Operazione» (acquisto o vendita) su una posizione esistente. -->
<script setup>
import Segmenti from '../base/Segmenti.vue'
import CampiOperazione from '../CampiOperazione.vue'
import FinestraModulo from './FinestraModulo.vue'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="app.modale.id ? 'Modifica operazione' : 'Nuova operazione'" :sottotitolo="app.modale.s.nome" @invia="app.salvaOperazione()">
      <Segmenti larghi etichetta="Tipo di operazione" :opzioni="[{ valore: 'acquisto', testo: 'Acquisto' }, { valore: 'vendita', testo: 'Vendita' }]" v-model="app.modale.f.tipo" />
      <CampiOperazione />
    </FinestraModulo>
</template>
