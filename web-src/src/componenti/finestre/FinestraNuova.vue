<!-- Finestra «Nuova posizione»: prima la ricerca dello strumento, poi i dati e il primo acquisto. -->
<script setup>
import Segmenti from '../base/Segmenti.vue'
import CampiOperazione from '../CampiOperazione.vue'
import FinestraModulo from './FinestraModulo.vue'
import { vAutofocus } from './direttive.js'
import { app } from '../../logica/app.js'
</script>

<template>
  <template v-if="app.modale && app.modale.tipo === 'nuova' && app.modale.passo === 'cerca'">
    <div class="modulo">
      <div class="modale-testa"><h2>Nuova posizione</h2><button type="button" class="icona-btn" @click="app.chiudiModale()" aria-label="Chiudi"><svg class="ic"><use href="#i-chiudi"/></svg></button></div>
      <Segmenti larghi etichetta="Tipo di strumento" :opzioni="[{ valore: 'titoli', testo: 'Azioni ed ETF' }, { valore: 'cripto', testo: 'Cripto' }, { valore: 'manuale', testo: 'Obbligazioni e altro' }]" :model-value="app.modale.genere" @update:model-value="(v) => app.cambiaGenere(v)" />
      <template v-if="app.modale.genere !== 'manuale'">
        <div class="modulo">
          <form class="cerca" @submit.prevent="app.cerca()">
            <input autocomplete="off" type="search" v-model="app.modale.q" :placeholder="app.modale.genere === 'titoli' ? 'Ticker, ISIN o nome (es. AAPL)' : 'Sigla o nome (es. BTC, Ethereum)'" aria-label="Cerca lo strumento" v-autofocus>
            <button class="pulsante primario" :disabled="app.modale.cercando">{{ app.modale.cercando ? 'Cerco…' : 'Cerca' }}</button>
          </form>
          <p class="tenue piccolo" v-show="app.modale.genere === 'titoli' && !app.modale.cercato">Prezzi automatici per i titoli quotati negli USA e, tramite Yahoo Finance, sulle principali borse europee; per le altre puoi inserire il prezzo a mano. Per i titoli europei cerca la sigla (es. MNDO): con l'ISIN Yahoo trova spesso un'altra quotazione.</p>
          <div class="errore-modulo" v-show="app.modale.messaggio">{{ app.modale.messaggio }}</div>
          <div class="nota-modulo" v-show="app.modale.cercato && !app.modale.cercando && !app.modale.risultati.length && !app.modale.messaggio">{{ 'Nessuno strumento trovato per «' + app.modale.cercato + '». Controlla ticker o ISIN, oppure inseriscilo con prezzo manuale.' }}</div>
          <div class="risultati" v-show="app.modale.risultati.length">
            <template v-for="(r, i) in app.modale.risultati" :key="i">
              <button type="button" class="risultato" :class="{ spento: !r.disponibile }" @click="app.scegli(r)">
                <strong>{{ r.nome }}</strong><span class="etichetta">{{ r.sigla }}</span>
                <span class="dove">{{ 'Borsa: ' + r.borsa + (r.valuta ? ' · Valuta: ' + r.valuta + (r.disponibile ? '' : ' (da verificare)') : '') + (r.tipo ? ' · ' + r.tipo : '') }}</span>
                <span class="nota" v-show="r.nota">{{ r.nota }}</span>
              </button>
            </template>
          </div>
          <div class="piede" v-show="app.modale.cercato && !app.modale.cercando"><button type="button" class="pulsante piccolo" @click="app.scegliManuale()">Non lo trovo: inserisci con prezzo manuale</button></div>
        </div>
      </template>
      <template v-if="app.modale.genere === 'manuale'">
        <div class="modulo">
          <p class="tenue piccolo">Per obbligazioni e strumenti senza prezzo automatico: il prezzo lo inserisci tu e viene mostrato come «prezzo manuale» con la sua data.</p>
          <div class="piede"><button type="button" class="pulsante primario" @click="app.scegliManuale('obbligazione')">Continua</button></div>
        </div>
      </template>
    </div>
  </template>

  <template v-if="app.modale && app.modale.tipo === 'nuova' && app.modale.passo === 'modulo'">
    <FinestraModulo :titolo="app.modale.s.fonte === 'manuale' ? 'Strumento con prezzo manuale' : app.modale.s.nome" :sottotitolo="app.modale.s.fonte !== 'manuale' ? app.modale.s.sigla + ' · ' + app.modale.s.borsa + ' · ' + app.modale.s.valuta : ''" @invia="app.salvaNuova()">
      <template v-if="app.modale.s.fonte === 'manuale'">
        <div class="modulo">
          <label class="campo"><span>Nome</span><input autocomplete="off" type="text" v-model="app.modale.s.nome" maxlength="120" required v-autofocus></label>
          <div class="due">
            <label class="campo"><span>Tipo</span><select v-model="app.modale.s.classe" @change="app.modale.s.quotazione = app.modale.s.classe === 'obbligazione' ? 'percentuale' : 'unita'"><template v-for="(nome, codice) in app.classi" :key="codice"><option :value="codice" :selected="codice === app.modale.s.classe">{{ nome }}</option></template></select></label>
            <label class="campo"><span>Valuta</span><select v-model="app.modale.s.valuta" @change="app.modale.f.valuta = app.modale.s.valuta"><template v-for="v in app.valute" :key="v"><option :value="v" :selected="v === app.modale.s.valuta">{{ v }}</option></template></select></label>
          </div>
          <div class="due">
            <label class="campo"><span>ISIN (facoltativo)</span><input autocomplete="off" class="maiuscolo" type="text" v-model="app.modale.s.isin" maxlength="12"></label>
            <label class="campo"><span>Prezzo espresso</span><select v-model="app.modale.s.quotazione"><option value="unita" :selected="app.modale.s.quotazione === 'unita'">per unità</option><option value="percentuale" :selected="app.modale.s.quotazione === 'percentuale'">in % del nominale</option></select></label>
          </div>
        </div>
      </template>
      <template v-if="app.modale.s.fonte === 'finnhub' || app.modale.s.fonte === 'yahoo'">
        <label class="campo"><span>Tipo</span><select v-model="app.modale.s.classe"><option value="azione" :selected="app.modale.s.classe === 'azione'">Azione</option><option value="etf" :selected="app.modale.s.classe === 'etf'">ETF</option></select></label>
      </template>

      <h3 class="titoletto">{{ app.modale.s.quotazione === 'percentuale' ? 'Acquisto (prezzo in % del valore nominale)' : 'Acquisto' }}</h3>
      <CampiOperazione />

      <template v-if="app.modale.s.fonte === 'manuale'">
        <div class="modulo">
          <label class="campo" v-show="!app.modale.senzaPrezzo"><span>{{ 'Prezzo attuale' + (app.modale.s.quotazione === 'percentuale' ? ' (% del nominale)' : ' (' + app.modale.s.valuta + ')') }}</span>
            <input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.prezzoManuale" :placeholder="app.modale.f.prezzo || ''">
            <small>Sarà mostrato come «prezzo manuale» con la data di oggi.</small></label>
          <label class="spunta"><input type="checkbox" v-model="app.modale.senzaPrezzo"><span>Salva senza prezzo: la posizione resterà «non disponibile» e fuori dal totale finché non lo inserisco</span></label>
        </div>
      </template>
      <label class="spunta" v-show="app.modale.chiediForza"><input type="checkbox" v-model="app.modale.forza"><span>Salva comunque senza prezzo: la posizione resterà «non disponibile» finché il prezzo non arriva</span></label>
      <template #piede>
        <div class="piede">
          <button type="button" class="pulsante" v-show="app.modale.offriManuale" @click="app.scegliManuale(app.modale.s.classe, app.modale.s)">Inserisci con prezzo manuale</button>
          <button type="button" class="pulsante" @click="app.modale.passo = 'cerca'; app.erroreModulo = ''">Indietro</button>
          <button class="pulsante primario" :disabled="app.occupato">{{ app.occupato ? 'Verifico il prezzo…' : 'Salva posizione' }}</button>
        </div>
      </template>
    </FinestraModulo>
  </template>
</template>
