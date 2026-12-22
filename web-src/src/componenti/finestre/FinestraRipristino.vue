<!-- Finestra «Ripristina i dati»: sceglie una copia, mostra l'anteprima e ripristina. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Ripristina i dati" @invia="app.modale.anteprima ? app.eseguiRipristino() : app.anteprimaRipristino()">
      <template v-if="!app.modale.anteprima">
        <div class="modulo">
          <fieldset class="campo">
            <legend>Scegli una copia</legend>
            <div class="tenue piccolo" v-show="!app.modale.copie.length">Non ci sono copie nella cartella dati/copie.</div>
            <template v-for="c in app.modale.copie" :key="c.nome">
              <label class="spunta"><input type="radio" name="copia" :value="c.nome" v-model="app.modale.scelta" @change="app.modale.contenuto = ''; app.modale.nomeFile = ''"><span>{{ app.nomeCopia(c) }}</span></label>
            </template>
          </fieldset>
          <label class="campo"><span>Oppure carica un file .db scaricato</span><input type="file" accept=".db,application/octet-stream" @change="app.leggiFileRipristino($event)"></label>
        </div>
      </template>
      <template v-if="app.modale.anteprima">
        <div class="modulo">
          <div class="nota-modulo">{{ 'Copia scelta: ' + (app.modale.nomeFile || app.modale.scelta) }}</div>
          <div class="due">
            <div class="cifra"><span>Nella copia</span><strong>{{ app.riassuntoCopia(app.modale.anteprima.copia) }}</strong></div>
            <div class="cifra"><span>Adesso</span><strong>{{ app.riassuntoCopia(app.modale.anteprima.attuale) }}</strong></div>
          </div>
          <div class="avviso"><svg class="ic"><use href="#i-avviso"/></svg><span>I dati di adesso vengono sostituiti da quelli della copia. Lo stato di adesso viene salvato prima, come copia «prima del ripristino», e puoi tornarci da qui.</span></div>
        </div>
      </template>
      <template #piede>
        <div class="piede">
          <button type="button" class="pulsante" v-show="app.modale.anteprima" @click="app.modale.anteprima = null; app.erroreModulo = ''">Indietro</button>
          <button type="button" class="pulsante" @click="app.chiudiModale()">Annulla</button>
          <button class="pulsante primario" :class="{ pericolo: app.modale.anteprima }" :disabled="app.occupato || (!app.modale.scelta && !app.modale.contenuto)">{{ app.modale.anteprima ? 'Ripristina' : 'Controlla la copia' }}</button>
        </div>
      </template>
    </FinestraModulo>
</template>
