<!-- Finestra «Movimento»: entrata o uscita su un conto (o movimento di tipo fisso). -->
<script setup>
import Segmenti from '../base/Segmenti.vue'
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="app.modale.id ? 'Modifica movimento' : 'Nuovo movimento'" @invia="app.salvaMovimento()">
      <Segmenti larghi v-show="!app.modale.fisso" etichetta="Tipo di movimento" :opzioni="[{ valore: 'entrata', testo: 'Entrata' }, { valore: 'uscita', testo: 'Uscita' }]" v-model="app.modale.f.tipo" />
      <div class="nota-modulo" v-show="app.modale.fisso">{{ 'Movimento di tipo «' + (app.nomiMovimento[app.modale.fisso] || '').toLowerCase() + '»: l\'importo ha il segno (negativo se riduce il saldo).' }}</div>
      <label class="campo"><span>Conto</span>
        <select v-model="app.modale.f.conto_id"><template v-for="c in app.dati.conti" :key="c.id"><option :value="c.id" :selected="String(c.id) === String(app.modale.f.conto_id)">{{ c.nome }}</option></template></select></label>
      <div class="due">
        <label class="campo"><span>Importo (€)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.importo" @blur="app.modale && (app.modale.f.importo = app.sistema(app.modale.f.importo, 2))" required placeholder="0,00" v-autofocus></label>
        <label class="campo"><span>Data</span><input autocomplete="off" type="date" v-model="app.modale.f.data" :max="app.dati.oggi" required></label>
      </div>
      <label class="campo"><span>Descrizione</span><input autocomplete="off" type="text" v-model="app.modale.f.descrizione" maxlength="200"></label>
      <label class="campo"><span>Categoria (facoltativa)</span><input autocomplete="off" type="text" v-model="app.modale.f.categoria" maxlength="60" list="elenco-categorie"></label>
      <datalist id="elenco-categorie"><template v-for="c in app.categorie" :key="c"><option :value="c"></option></template></datalist>
    </FinestraModulo>
</template>
