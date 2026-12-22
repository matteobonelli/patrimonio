<!-- Finestra «Frazionamento» (split o raggruppamento) con anteprima. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Frazionamento" :sottotitolo="app.modale.s.nome" :testo-salva="app.modale.anteprima ? 'Applica il frazionamento' : 'Vedi cosa cambia'" @invia="app.modale.anteprima ? app.applicaFrazionamento() : app.anteprimaFrazionamento()">
      <div class="due">
        <label class="campo"><span>Per ogni… azioni vecchie</span><input autocomplete="off" type="text" inputmode="numeric" v-model="app.modale.f.da" required @input="app.modale.anteprima = null" v-autofocus></label>
        <label class="campo"><span>…ne ricevi (nuove)</span><input autocomplete="off" type="text" inputmode="numeric" v-model="app.modale.f.a" required @input="app.modale.anteprima = null"></label>
      </div>
      <label class="campo"><span>Data in cui è efficace</span><input autocomplete="off" type="date" v-model="app.modale.f.data" :max="app.dati.oggi" required @input="app.modale.anteprima = null">
        <small>Le operazioni precedenti a questa data vengono rettificate; quelle di quel giorno e successive no. Per un raggruppamento scrivi, per esempio, 10 vecchie → 1 nuova.</small></label>
      <template v-if="app.modale.anteprima">
        <div class="nota-modulo">
          <div>{{ 'Quantità: ' + app.num(app.pos.quantita, 8) + ' → ' + app.num(app.pos.quantita * app.modale.f.a / app.modale.f.da, 8) + '. Il costo di carico non cambia.' }}</div>
          <div class="tenue piccolo" v-show="app.modale.anteprima.prezzi_manuali">{{ 'Anche ' + app.modale.anteprima.prezzi_manuali + ' prezzi inseriti a mano prima di quella data vengono rettificati.' }}</div>
          <template v-for="s in (app.modale.anteprima.soglie || [])" :key="s.lato">
            <div class="tenue piccolo">{{ 'Avviso di prezzo «' + s.lato + '»: ' + app.num(s.prima, 6) + ' → ' + app.num(s.dopo, 6) }}</div>
          </template>
          <template v-for="r in app.modale.anteprima.operazioni" :key="r.data + r.quantita_prima">
            <div class="tenue piccolo">{{ app.dataIt(r.data) + ' · ' + (r.tipo === 'acquisto' ? 'Acquisto' : 'Vendita') + ': ' + app.num(r.quantita_prima, 8) + ' a ' + app.num(r.prezzo_prima, 6) + ' → ' + app.num(r.quantita_dopo, 8) + ' a ' + app.num(r.prezzo_dopo, 6) }}</div>
          </template>
        </div>
      </template>
      <p class="tenue piccolo">Applicalo quando il prezzo che vedi nell'app è già quello dopo il frazionamento. Prima di rettificare l'app salva una copia dei dati («prima del frazionamento»): da <em>Dati → Ripristina</em> puoi tornare indietro.</p>
    </FinestraModulo>
</template>
