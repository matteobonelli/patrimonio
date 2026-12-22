<!-- Finestra «Importa» da CSV: anteprima, righe non valide e sostituzione o aggiunta. -->
<script setup>
import { app } from '../../logica/app.js'
</script>

<template>
    <div class="modulo">
      <div class="modale-testa"><div><h2>{{ 'Importa: ' + app.modale.a.titolo }}</h2><div class="tenue piccolo">{{ app.modale.nomeFile }}</div></div><button type="button" class="icona-btn" @click="app.chiudiModale()" aria-label="Chiudi"><svg class="ic"><use href="#i-chiudi"/></svg></button></div>

      <template v-if="!app.modale.esito">
        <div class="modulo">
          <p><strong>{{ app.modale.a.valide }}</strong> righe valide<span v-show="app.modale.a.errori_totali">, <strong class="giu">{{ app.modale.a.errori_totali }}</strong> non valide (non verranno importate)</span>.</p>
          <template v-for="n in app.modale.a.note" :key="n"><p class="tenue piccolo">{{ n }}</p></template>
          <div v-show="app.modale.a.errori.length">
            <p class="piccolo titoletto">Righe non valide</p>
            <div class="elenco-errori">
              <template v-for="e in app.modale.a.errori" :key="e.riga"><div><strong>{{ 'Riga ' + e.riga + ': ' }}</strong><span>{{ e.motivo }}</span><br><code>{{ e.contenuto }}</code></div></template>
            </div>
          </div>
          <div v-show="app.modale.a.righe.length">
            <p class="piccolo titoletto">{{ 'Anteprima' + (app.modale.a.valide > app.modale.a.righe.length ? ' (prime ' + app.modale.a.righe.length + ' righe)' : '') }}</p>
            <div class="scorri anteprima">
              <table>
                <thead><tr><template v-for="c in app.modale.a.colonne" :key="c"><th>{{ c }}</th></template></tr></thead>
                <tbody><template v-for="(riga, i) in app.modale.a.righe" :key="i"><tr><template v-for="(cella, j) in riga" :key="j"><td class="intero">{{ cella }}</td></template></tr></template></tbody>
              </table>
            </div>
          </div>
          <div class="errore-modulo" v-show="app.erroreModulo">{{ app.erroreModulo }}</div>
          <div class="nota-modulo" v-show="app.modale.confermaSostituzione">{{ 'Confermi? I ' + app.modale.a.esistenti + ' dati già presenti in «' + app.modale.a.titolo + '» verranno eliminati e sostituiti con quelli del file. Non si può annullare.' }}</div>
          <div class="piede">
            <button type="button" class="pulsante" @click="app.chiudiModale()">Annulla</button>
            <template v-if="!app.modale.confermaSostituzione">
              <button type="button" class="pulsante pericolo" :disabled="app.occupato || !app.modale.a.valide" @click="app.modale.a.esistenti ? app.modale.confermaSostituzione = true : app.importa('sostituisci')">Sostituisci i dati esistenti</button>
            </template>
            <template v-if="app.modale.confermaSostituzione">
              <button type="button" class="pulsante pieno-pericolo" :disabled="app.occupato" @click="app.importa('sostituisci')">Sì, sostituisci</button>
            </template>
            <button type="button" class="pulsante primario" :disabled="app.occupato || !app.modale.a.valide" @click="app.importa('aggiungi')">Aggiungi ai dati esistenti</button>
          </div>
        </div>
      </template>

      <template v-if="app.modale.esito">
        <div class="modulo">
          <p><strong>{{ app.modale.esito.importate }}</strong> righe importate<span v-show="app.modale.esito.scartate_totali">, <strong class="giu">{{ app.modale.esito.scartate_totali }}</strong> scartate</span>.</p>
          <div class="elenco-errori" v-show="app.modale.esito.scartate.length">
            <template v-for="(e, i) in app.modale.esito.scartate" :key="i"><div><strong>{{ 'Riga ' + e.riga + ': ' }}</strong><span>{{ e.motivo }}</span><br><code>{{ e.contenuto }}</code></div></template>
          </div>
          <div class="piede"><button type="button" class="pulsante primario" @click="app.chiudiModale()">Chiudi</button></div>
        </div>
      </template>
    </div>
</template>
