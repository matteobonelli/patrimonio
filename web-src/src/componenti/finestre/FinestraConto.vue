<!-- Finestra «Conto»: nuovo conto o modifica (tipo, saldo, tassi, soglia del bollo). -->
<script setup>
import Campo from '../base/Campo.vue'
import CampoScelta from '../base/CampoScelta.vue'
import FinestraModulo from './FinestraModulo.vue'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo :titolo="app.modale.id ? 'Modifica conto' : 'Nuovo conto'" @invia="app.salvaConto()">
      <Campo etichetta="Nome" v-model="app.modale.f.nome" maxlength="80" required fuoco />
      <CampoScelta etichetta="Tipo" v-model="app.modale.f.tipo" :opzioni="app.tipiConto" />
      <label class="campo" v-show="!app.modale.id"><span>Saldo attuale (€)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.saldo" @blur="app.modale && (app.modale.f.saldo = app.sistema(app.modale.f.saldo, 2))" placeholder="0,00"></label>
      <div class="due">
        <label class="campo"><span>Tasso annuo lordo (%)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.tasso" placeholder="facoltativo"></label>
        <label class="campo"><span>Soglia giacenza media per il bollo (€)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.soglia_bollo" @blur="app.modale && (app.modale.f.soglia_bollo = app.sistema(app.modale.f.soglia_bollo, 2))" placeholder="facoltativa"></label>
      </div>
      <div class="due">
        <label class="campo"><span>Nuovo tasso (%)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.tasso_nuovo" placeholder="facoltativo"></label>
        <label class="campo"><span>Nuovo tasso dal</span><input autocomplete="off" type="date" v-model="app.modale.f.tasso_dal" :required="!!app.modale.f.tasso_nuovo"></label>
      </div>
      <template v-if="app.modale.f.nuovi">
        <div class="due">
          <label class="campo"><span>Tasso garantito fino al</span><input autocomplete="off" type="date" v-model="app.modale.f.tasso_fino_al"></label>
          <label class="campo"><span>Interessi accreditati il giorno (ogni mese)</span><input autocomplete="off" type="text" inputmode="numeric" v-model="app.modale.f.interessi_giorno" placeholder="es. 1; vuoto = non indicato"></label>
        </div>
        <label class="spunta"><input type="checkbox" v-model="app.modale.f.interessi_netti"><span>Interessi accreditati al netto della ritenuta del 26%</span></label>
      </template>
      <p class="tenue piccolo">Il nuovo tasso sostituisce quello attuale dalla data indicata. La giacenza media è calcolata sui movimenti dell'anno in corso.
        <template v-if="app.modale.f.nuovi"> Con il giorno dell'accredito, la carta «Da fare» propone gli interessi del mese; 14 giorni prima della fine del tasso garantito ricorda di controllare quello nuovo.</template></p>
    </FinestraModulo>
</template>
