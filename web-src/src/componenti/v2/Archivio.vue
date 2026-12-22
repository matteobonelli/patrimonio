<!-- Archivio: qualità dei dati (segnalazioni con verifica, archiviazione e riapertura) e, sotto, la schermata Dati
     di sempre (importazioni, copie di sicurezza, esportazioni, impostazioni). -->
<script setup>
import { app } from '../../logica/app.js'
import Carta from '../base/Carta.vue'
import Segmenti from '../base/Segmenti.vue'
import Dati from '../Dati.vue'

const GRAVITA = { alta: 'Alta', media: 'Media', bassa: 'Bassa' }
</script>

<template>
  <div class="v2">
    <div class="v2-testa"><h1>Archivio</h1></div>
    <Carta v-if="app.v2.attivo" titolo="Qualità dei dati">
      <template #azioni>
        <Segmenti etichetta="Mostra" :opzioni="[{ valore: 'aperta', testo: 'Aperte' + (app.v2.qualita ? ' ' + app.v2.qualita.conteggi.aperta : '') }, { valore: 'verificata', testo: 'Verificate' }, { valore: 'archiviata', testo: 'Archiviate' }, { valore: '', testo: 'Tutte' }]" v-model="app.v2.filtroQualita" />
      </template>
      <ul class="v2-problemi">
        <li v-for="p in app.problemiV2" :key="p.chiave" :class="'gravita-' + p.gravita">
          <div><span class="pastiglia" :class="'gravita-' + p.gravita">{{ GRAVITA[p.gravita] }}</span> <span class="tenue piccolo">{{ p.area }}</span></div>
          <div><strong>{{ p.titolo }}</strong><div class="tenue piccolo">{{ p.testo }}</div></div>
          <div class="azioni-riga">
            <button v-if="p.stato !== 'verificata'" class="pulsante piccolo" @click="app.v2Segnalazione(p, 'verificata')">Verificata</button>
            <button v-if="p.stato !== 'archiviata'" class="pulsante piccolo" @click="app.v2Segnalazione(p, 'archiviata')">Archivia</button>
            <button v-if="p.stato !== 'aperta'" class="pulsante piccolo" @click="app.v2Segnalazione(p, 'aperta')">Riapri</button>
          </div>
        </li>
      </ul>
      <p v-if="app.v2.qualita && !app.problemiV2.length" class="tenue">Nessuna segnalazione in questo elenco.</p>
    </Carta>
    <Dati />
  </div>
</template>
