<!-- Finestre: i moduli di modifica (conto, movimento, posizione, operazione, ...), la conferma e gli avvisi (toast).
     Lo stato (stato.modale, stato.conferma, stato.erroreModulo, stato.occupato, stato.toasts) vive qui, in Vue:
     le funzioni dell'app (app.salvaConto(), app.invia(), app.avvisa() ...) lo leggono e lo scrivono. -->
<script setup>
import { onMounted, onBeforeUnmount, watch } from 'vue'
import FinestraConto from './finestre/FinestraConto.vue'
import FinestraSaldo from './finestre/FinestraSaldo.vue'
import FinestraMovimento from './finestre/FinestraMovimento.vue'
import FinestraTrasferimento from './finestre/FinestraTrasferimento.vue'
import FinestraNuova from './finestre/FinestraNuova.vue'
import FinestraOperazione from './finestre/FinestraOperazione.vue'
import FinestraPrezzo from './finestre/FinestraPrezzo.vue'
import FinestraFrazionamento from './finestre/FinestraFrazionamento.vue'
import FinestraStrumento from './finestre/FinestraStrumento.vue'
import FinestraProfilo from './finestre/FinestraProfilo.vue'
import FinestraEstratto from './finestre/FinestraEstratto.vue'
import FinestraRipristino from './finestre/FinestraRipristino.vue'
import FinestraPassword from './finestre/FinestraPassword.vue'
import FinestraCopiaEsterna from './finestre/FinestraCopiaEsterna.vue'
import FinestraImporta from './finestre/FinestraImporta.vue'
import FinestraV2 from './finestre/FinestraV2.vue'
import { app } from '../logica/app.js'

const stato = app        // le schermate leggono lo stato e chiamano le funzioni dello stesso oggetto: l'app


// Tastiera (Esc chiude, Tab resta dentro) e fuoco: le funzioni sono quelle di web/js/moduli.js.
const tastiera = (e) => app.tastiera(e)
onMounted(() => window.addEventListener('keydown', tastiera))
onBeforeUnmount(() => window.removeEventListener('keydown', tastiera))
watch(() => stato.modale, (ora, prima) => app.seguiFinestra(ora, prima))
watch(() => stato.conferma, (ora, prima) => app.seguiFinestra(ora, prima))
</script>

<template>
  <div class="velo" v-show="stato.modale" @mousedown.self="app.chiudiModale()">
    <div class="modale" id="finestra-modulo" :class="{ larga: stato.modale && ['importa', 'nota', 'v2pac'].includes(stato.modale.tipo) }" role="dialog" aria-modal="true" :aria-busy="stato.occupato">

      <!-- conto -->
      <FinestraConto v-if="stato.modale && stato.modale.tipo === 'conto'" />

      <!-- ripristino da una copia -->
      <FinestraRipristino v-if="stato.modale && stato.modale.tipo === 'ripristino'" />

      <!-- password per il telefono -->
      <FinestraPassword v-if="stato.modale && stato.modale.tipo === 'password'" />

      <!-- cartella della copia esterna -->
      <FinestraCopiaEsterna v-if="stato.modale && stato.modale.tipo === 'copiaesterna'" />

      <!-- aggiornamento rapido del saldo -->
      <FinestraSaldo v-if="stato.modale && stato.modale.tipo === 'saldo'" />

      <!-- movimento -->
      <FinestraMovimento v-if="stato.modale && stato.modale.tipo === 'movimento'" />

      <!-- trasferimento tra conti -->
      <FinestraTrasferimento v-if="stato.modale && stato.modale.tipo === 'trasferimento'" />

      <!-- nuova posizione: ricerca -->
      <FinestraNuova v-if="stato.modale && stato.modale.tipo === 'nuova'" />

      <!-- nuova posizione: dati e primo acquisto -->

      <!-- operazione su una posizione esistente -->
      <FinestraOperazione v-if="stato.modale && stato.modale.tipo === 'operazione'" />

      <!-- prezzo manuale -->
      <FinestraPrezzo v-if="stato.modale && stato.modale.tipo === 'prezzo'" />

      <!-- frazionamento -->
      <FinestraFrazionamento v-if="stato.modale && stato.modale.tipo === 'frazionamento'" />

      <!-- modifica dello strumento -->
      <FinestraStrumento v-if="stato.modale && stato.modale.tipo === 'strumento'" />

      <!-- importazione di un estratto conto -->
      <FinestraEstratto v-if="stato.modale && stato.modale.tipo === 'estratto'" />

      <!-- dividendo -->

      <!-- altro bene -->

      <!-- obiettivo di risparmio -->

      <!-- obiettivi di allocazione -->

      <!-- profilo e nota di una posizione -->
      <FinestraProfilo v-if="stato.modale && stato.modale.tipo === 'profilo'" />

      <!-- importazione CSV -->
      <FinestraImporta v-if="stato.modale && stato.modale.tipo === 'importa'" />

      <!-- contabilità per comparti (operazione, comparto, aggregazione, strumento, prezzo) -->
      <FinestraV2 v-if="stato.modale && stato.modale.tipo.startsWith('v2')" />
    </div>
  </div>

  <!-- conferma delle eliminazioni -->
  <div class="velo velo-alto" v-show="stato.conferma" @mousedown.self="app.chiudiConferma()">
    <div class="modale" id="finestra-conferma" role="alertdialog" aria-modal="true" :aria-busy="stato.occupato">
      <template v-if="stato.conferma">
        <div class="modulo">
          <div class="modale-testa"><h2>{{ stato.conferma.titolo }}</h2></div>
          <p class="tenue">{{ stato.conferma.testo }}</p>
          <div class="errore-modulo" v-show="stato.erroreModulo">{{ stato.erroreModulo }}</div>
          <div class="piede"><button type="button" class="pulsante" data-fuoco @click="app.chiudiConferma()">Annulla</button><button type="button" class="pulsante pieno-pericolo" :disabled="stato.occupato" @click="app.eseguiConferma()">{{ stato.conferma.etichetta || 'Elimina' }}</button></div>
        </div>
      </template>
    </div>
  </div>

  <div class="toasts" aria-live="polite">
    <template v-for="t in stato.toasts" :key="t.id">
      <div class="toast" :class="[t.tipo, t.azione ? 'con-azione' : '']" :role="t.tipo === 'errore' ? 'alert' : 'status'">
        <span>{{ t.testo }}</span>
        <button type="button" class="toast-azione" v-show="t.azione" @click="app.azioneAvviso(t)">{{ t.azione && t.azione.etichetta }}</button>
      </div>
    </template>
  </div>

  <!-- ============================================================ MODELLI CONDIVISI -->
</template>
