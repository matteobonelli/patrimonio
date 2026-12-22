<!-- La pagina intera: schermata della password, intestazione, menu, le sei schermate, barra in basso e finestre.
     Lo stato dell'app (dati, schermata aperta, tema...) è `app`, in logica/app.js; le funzioni sono nei file di logica/. -->
<script setup>
import { app } from './logica/app.js'
import Investimenti from './componenti/Investimenti.vue'
import Controllo from './componenti/Controllo.vue'
import Liquidita from './componenti/Liquidita.vue'
import Dati from './componenti/Dati.vue'
import Finestre from './componenti/Finestre.vue'
import Segmenti from './componenti/base/Segmenti.vue'
import Cruscotto from './componenti/v2/Cruscotto.vue'
import MovimentiV2 from './componenti/v2/Movimenti.vue'
import Ribilanciamento from './componenti/v2/Ribilanciamento.vue'
import Strumenti from './componenti/v2/Strumenti.vue'
import Storico from './componenti/v2/Storico.vue'
import Quotazioni from './componenti/v2/Quotazioni.vue'
import Comparti from './componenti/v2/Comparti.vue'
import Archivio from './componenti/v2/Archivio.vue'

// Porta il cursore nel campo della password appena compare.
const vFocus = { mounted: (el) => el.focus() }
</script>

<template>
  <!-- Accesso dal telefono: compare solo se il server chiede la password -->
  <div v-if="app.accessoRichiesto" class="accesso">
    <form class="carta" @submit.prevent="app.entra()">
      <h1>Patrimonio</h1>
      <p class="tenue">Inserisci la password per entrare.</p>
      <label class="campo"><span>Password</span><input v-model="app.accessoPassword" v-focus type="password" autocomplete="current-password" required></label>
      <div v-show="app.accessoErrore" class="errore-modulo">{{ app.accessoErrore }}</div>
      <button class="pulsante primario" :disabled="app.accessoOccupato">Entra</button>
    </form>
  </div>

  <header class="testata" :class="{ 'menu-aperto': app.menuAperto }">
    <button v-if="app.v2.attivo" class="icona-btn apri-menu" :aria-expanded="app.menuAperto" aria-controls="barra-laterale" aria-label="Menu" @click="app.menuAperto = !app.menuAperto">
      <svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" stroke-width="2" stroke-linecap="round" fill="none" /></svg>
    </button>
    <div class="marchio">Patrimonio</div>
    <!-- Versione 27: sezioni della contabilità per comparti; quelle di prima sotto «Altro». Sul telefono si apre col pulsante Menu. -->
    <nav id="barra-laterale" class="schede v2-menu" aria-label="Sezioni">
      <button v-for="m in app.menuV2" :key="m.id" :aria-current="app.voceMenuAttiva(m) ? 'page' : null" @click="app.apriVoceMenu(m)">
        <svg class="ic"><use :href="'#' + m.icona" /></svg><span>{{ m.nome }}</span>
        <span v-if="m.id === 'liquidita' && app.v2.qualita && app.v2.qualita.aperti_gravi" class="contatore" :title="app.v2.qualita.aperti_gravi + ' problemi gravi nei dati'">{{ app.v2.qualita.aperti_gravi }}</span>
      </button>
      <div v-if="app.menuAltro.length" class="gruppo">Altro</div>
      <button v-for="m in app.menuAltro" :key="m.id" class="secondaria" :aria-current="app.vista === m.id ? 'page' : null" @click="app.vai(m.id)"><span>{{ m.nome }}</span></button>
    </nav>
    <div class="testata-destra">
      <div class="stato-rete" :title="app.statoEsteso()">
        <span class="pallino" :class="{ problema: app.caricato && (!app.collegato || app.vecchio), spento: !app.caricato }"></span>
        <span v-show="!app.caricato || !app.collegato || app.vecchio">{{ app.statoBreve() }}</span>
        <span v-show="app.caricato && app.collegato && !app.vecchio"><span class="lungo">Aggiornato </span><span>{{ app.oraAggiornamento() }}</span></span>
      </div>
      <button class="icona-btn" :class="{ gira: app.aggiornando }" title="Aggiorna adesso" aria-label="Aggiorna adesso" @click="app.aggiornaOra()">
        <svg class="ic"><use href="#i-aggiorna" /></svg>
      </button>
      <button class="icona-btn" :aria-pressed="app.riservato" :title="app.riservato ? 'Importi nascosti (tocca per mostrarli)' : 'Nascondi gli importi'" :aria-label="app.riservato ? 'Mostra gli importi' : 'Nascondi gli importi'" @click="app.cambiaRiservato()">
        <svg class="ic"><use :href="app.riservato ? '#i-occhio-chiuso' : '#i-occhio'" /></svg>
      </button>
      <button class="icona-btn" :class="{ attiva: app.vista === 'dati' }" :aria-current="app.vista === 'dati' ? 'page' : null" title="Dati: importa, copie di sicurezza, impostazioni" aria-label="Dati: importa, copie di sicurezza, impostazioni" @click="app.vai('dati')">
        <svg class="ic"><use href="#i-dati" /></svg>
      </button>
      <button class="icona-btn" :title="'Tema: ' + app.nomeTema() + ' (tocca per cambiare)'" aria-label="Cambia tema" @click="app.cambiaTema()">
        <svg class="ic"><use :href="app.tema === 'auto' ? '#i-auto' : app.tema === 'scuro' ? '#i-luna' : '#i-sole'" /></svg>
      </button>
    </div>
  </header>

  <!-- Avvisi discreti: l'app resta utilizzabile. -->
  <div class="fascia" role="status" aria-live="polite">
    <div v-for="a in app.avvisiPrezzo" :key="a.chiave" class="avviso" :class="{ calmo: a.lato !== 'sotto' }">
      <svg class="ic"><use href="#i-campanella" /></svg>
      <span><strong>{{ a.nome }}</strong><span>{{ a.testo }}</span><strong>{{ a.forte }}</strong><span>{{ a.coda }}</span></span>
      <button class="pulsante piccolo a-lato" @click="app.avvisoVisto(a)">Visto</button>
    </div>
    <div v-show="app.caricato && (!app.collegato || app.vecchio)" class="avviso">
      <svg class="ic"><use href="#i-avviso" /></svg>
      <span>Collegamento con l'app interrotto: stai vedendo i dati delle <strong>{{ app.ora(app.dati.ora) }}</strong>. Riprovo da solo.</span>
    </div>
  </div>

  <div v-if="app.v2.attivo && app.menuAperto" class="velo-menu" @click="app.menuAperto = false"></div>

  <main class="contenuto" :class="{ largo: app.v2.attivo }">
    <div v-show="!app.caricato" class="carta vuoto">
      <p role="status"><span v-show="!app.erroreAvvio" class="rotella" aria-hidden="true"></span> <span>{{ app.erroreAvvio || 'Carico i dati…' }}</span></p>
    </div>
    <Segmenti v-if="app.caricato && app.gruppoVista" larghi :etichetta="app.gruppoVista.nome" :opzioni="app.gruppoVista.schede"
              :model-value="app.vista" @update:model-value="app.vai($event)" style="margin-bottom: 16px" />
    <section v-show="app.caricato && app.vista === 'controllo'"><Controllo /></section>
    <section v-show="app.caricato && app.vista === 'liquidita'"><Liquidita /></section>
    <section v-show="app.caricato && app.vista === 'investimenti'"><Investimenti /></section>
    <section v-show="app.caricato && app.vista === 'dati'"><Dati /></section>
    <section v-if="app.caricato && app.vista === 'cruscotto'"><Cruscotto /></section>
    <section v-if="app.caricato && app.vista === 'movimenti'"><MovimentiV2 /></section>
    <section v-if="app.caricato && app.vista === 'ribilanciamento'"><Ribilanciamento /></section>
    <section v-if="app.caricato && app.vista === 'strumenti'"><Strumenti /></section>
    <section v-if="app.caricato && app.vista === 'storico'"><Storico /></section>
    <section v-if="app.caricato && app.vista === 'quotazioni'"><Quotazioni /></section>
    <section v-if="app.caricato && app.vista === 'comparti'"><Comparti /></section>
    <section v-if="app.caricato && app.vista === 'archivio'"><Archivio /></section>
  </main>

  <nav class="barra-basso" aria-label="Sezioni">
    <button v-for="m in app.breviBasso" :key="m.id" type="button" :aria-current="app.voceMenuAttiva(m) ? 'page' : null" :aria-label="m.nome" @click="app.apriVoceMenu(m)">
      <svg class="ic"><use :href="'#' + m.icona" /></svg><span>{{ m.breve || m.nome }}</span>
    </button>
  </nav>

  <!-- Finestre di modifica, conferme e avvisi a comparsa -->
  <Finestre />
</template>
