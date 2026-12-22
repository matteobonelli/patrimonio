<!-- Campi di un'operazione (data, quantità, prezzo, commissioni, conto): usati nelle finestre
     «Nuova posizione» e «Nuova operazione». -->
<script setup>
import { app } from '../logica/app.js'

const stato = app        // le schermate leggono lo stato e chiamano le funzioni dello stesso oggetto: l'app
</script>

<template>
  <div class="modulo">
      <div class="due">
        <label class="campo"><span>{{ stato.modale.s.quotazione === 'percentuale' ? 'Valore nominale' : 'Quantità' }}</span><input autocomplete="off" type="text" inputmode="decimal" v-model="stato.modale.f.quantita" required></label>
        <label class="campo"><span>{{ stato.modale.s.quotazione === 'percentuale' ? 'Prezzo (% del nominale)' : 'Prezzo unitario' }}</span><input autocomplete="off" type="text" inputmode="decimal" v-model="stato.modale.f.prezzo" required></label>
      </div>
      <div class="nota-modulo" v-show="app.controvalore()">{{ app.controvalore() }}</div>
      <details class="campo" :open="!!stato.modale.id">
        <summary>Altri dettagli (data, commissioni, conto…)</summary>
        <div class="pila">
          <div class="due">
            <label class="campo"><span>Data</span><input autocomplete="off" type="date" v-model="stato.modale.f.data" :max="stato.dati.oggi" required></label>
            <label class="campo"><span>Valuta</span>
          <select v-model="stato.modale.f.valuta">
            <option :value="stato.modale.s.valuta" :selected="stato.modale.f.valuta === stato.modale.s.valuta">{{ stato.modale.s.valuta }}</option>
            <template v-if="stato.modale.s.valuta !== 'EUR'"><option value="EUR" :selected="stato.modale.f.valuta === 'EUR'">EUR</option></template>
          </select></label>
          </div>
          <div class="due">
            <label class="campo"><span>{{ 'Commissioni (' + stato.modale.f.valuta + ', facoltative)' }}</span><input autocomplete="off" type="text" inputmode="decimal" v-model="stato.modale.f.commissioni" placeholder="0,00"></label>
            <label class="campo" v-show="stato.modale.s.valuta !== 'EUR'"><span>{{ 'Cambio: ' + stato.modale.s.valuta + ' per 1 €' }}</span><input autocomplete="off" type="text" inputmode="decimal" v-model="stato.modale.f.cambio" :placeholder="stato.modale.cambioAuto ? 'automatico (' + stato.modale.cambioAuto + ')' : 'automatico'">
          <small>Vuoto = cambio BCE del giorno. Inserisci quello del tuo broker se lo conosci.</small></label>
          </div>
          <label class="campo" v-show="stato.dati.conti.length"><span>{{ stato.modale.f.tipo === 'vendita' ? 'Accredita su' : 'Addebita su' }}</span>
        <select v-model="stato.modale.f.conto_id">
          <option value="" :selected="!stato.modale.f.conto_id">Nessun conto (la liquidità non cambia)</option>
          <template v-for="c in stato.dati.conti" :key="c.id"><option :value="c.id" :selected="String(c.id) === String(stato.modale.f.conto_id)">{{ c.nome }}</option></template>
        </select></label>
          <div class="nota-modulo" v-show="app.anteprimaAddebito()">{{ app.anteprimaAddebito() }}</div>
        </div>
      </details>
    </div>
</template>
