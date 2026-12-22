<!-- Schermata «Conti» (prima «Liquidità»): i conti con i loro saldi e l'elenco dei movimenti.
     I dati e le funzioni sono quelli dell'app (`app`, vedi logica/app.js); le finestre per modificare sono in Finestre.vue. -->
<script setup>
import { computed, ref } from 'vue'
import Carta from './base/Carta.vue'
import Icona from './base/Icona.vue'
import Pulsante from './base/Pulsante.vue'
import Aiuto from './base/Aiuto.vue'
import Ricorrenti from './v2/Ricorrenti.vue'
import SpesePreviste from './v2/SpesePreviste.vue'
import InteressiConti from './v2/InteressiConti.vue'
import { euro, euroSegno, dataOra } from '../logica/formati.js'
import { app } from '../logica/app.js'

const stato = app        // le schermate leggono lo stato e chiamano le funzioni dello stesso oggetto: l'app

function cambiaFiltro(evento) {
  app.filtroConto = evento.target.value
  app.caricaMovimenti()
}
// Sul telefono l'elenco mostra i primi MOVIMENTI_TELEFONO movimenti; «Mostra tutti» apre il resto.
const MOVIMENTI_TELEFONO = 20
const telefono = window.matchMedia('(max-width: 819.98px)')
const suTelefono = ref(telefono.matches)
telefono.addEventListener('change', (e) => { suTelefono.value = e.matches })
const tutti = ref(false)
const visibili = computed(() => suTelefono.value && !tutti.value ? stato.movimenti.slice(0, MOVIMENTI_TELEFONO) : stato.movimenti)

function modificaMovimento(m) {
  if (m.gruppo) app.apriTrasferimento(m)
  else app.apriMovimento(m)
}
</script>

<template>
  <div class="intestazione">
    <h1>Conti</h1>
    <div class="azioni">
      <Pulsante v-if="stato.conti.length" @click="app.apriMovimento(null, 'uscita')" icona="piu">Movimento
      </Pulsante>
      <Pulsante v-if="stato.conti.length > 1" title="Sposta denaro da un tuo conto a un altro" @click="app.apriTrasferimento()" icona="scambio">Trasferimento
      </Pulsante>
      <Pulsante primario @click="app.apriConto()" icona="piu">Conto
      </Pulsante>
    </div>
    <div class="cifre cifre-sezione">
      <div class="cifra principale"><span>Totale sui conti</span><strong>{{ euro(stato.liquidita) }}</strong></div>
    </div>
  </div>

  <Carta>
    <div v-if="!stato.conti.length" class="vuoto">
      <p>Aggiungi conti correnti, contanti, conti deposito e carte prepagate: i saldi li aggiorni tu.</p>
    </div>
    <div v-for="c in stato.conti" :key="c.id" class="conto">
      <div class="conto-info">
        <div class="conto-testa">
          <strong>{{ c.nome }}</strong>
          <svg v-if="app.notaBollo(c)" class="ic ic-stato" :class="'lim-' + c.bollo_stato" role="img" :aria-label="'Bollo: ' + app.nomeStato(c.bollo_stato)"><use :href="'#i-lim-' + c.bollo_stato" /></svg>
          <Aiuto v-if="app.notaConto(c) || app.notaBollo(c)">{{ [app.notaConto(c), app.notaBollo(c)].filter(Boolean).join(' · ') }}</Aiuto>
        </div>
        <span>{{ c.tipo_nome + (c.aggiornato_il ? ' · aggiornato il ' + dataOra(c.aggiornato_il) : '') }}</span>
      </div>
      <div class="conto-saldo num" :class="{ giu: c.saldo < 0 }">{{ euro(c.saldo) }}</div>
      <div class="conto-azioni">
        <Pulsante piccolo @click="app.apriSaldo(c)">Aggiorna saldo</Pulsante>
        <button class="icona-btn" title="Registra un'entrata" aria-label="Registra un'entrata" @click="app.apriMovimento(null, 'entrata', c.id)"><Icona nome="piu" /></button>
        <button class="icona-btn" title="Registra un'uscita" aria-label="Registra un'uscita" @click="app.apriMovimento(null, 'uscita', c.id)"><Icona nome="meno" /></button>
        <span class="spazio"></span>
        <details class="menu-altro">
          <summary class="icona-btn" title="Altre azioni" aria-label="Altre azioni del conto">⋯</summary>
          <div class="menu-altro-voci">
            <Pulsante piccolo @click="app.apriConto(c)" icona="matita">Modifica</Pulsante>
            <Pulsante piccolo pericolo @click="app.eliminaConto(c)" icona="cestino">Elimina</Pulsante>
          </div>
        </details>
      </div>
    </div>
  </Carta>

  <Ricorrenti v-if="stato.conti.length" />

  <SpesePreviste v-if="stato.conti.length" />

  <InteressiConti v-if="stato.conti.length" />

  <Carta titolo="Movimenti" v-if="stato.conti.length" piegabile chiave="conti-movimenti"><template #azioni><select class="filtro" aria-label="Filtra per conto" :value="stato.filtroConto" @change="cambiaFiltro">
        <option value="">Tutti i conti</option>
        <option v-for="c in stato.conti" :key="c.id" :value="c.id">{{ c.nome }}</option>
      </select></template>
    <div v-if="!stato.movimenti.length" class="vuoto"><p>Nessun movimento.</p></div>
    <div v-for="m in visibili" :key="m.id" class="mov">
      <div class="mov-desc">
        <strong>{{ app.titoloMovimento(m) }}</strong>
        <span>{{ app.dettaglioMovimento(m) }}</span>
      </div>
      <div class="mov-importo num" :class="{ su: m.importo > 0 }">{{ euroSegno(m.importo) }}</div>
      <div v-if="!m.operazione_id" class="mov-azioni">
        <button class="icona-btn" title="Modifica" :aria-label="m.gruppo ? 'Modifica il trasferimento' : 'Modifica il movimento'" @click="modificaMovimento(m)">
          <Icona nome="matita" />
        </button>
        <button class="icona-btn pericolo" title="Elimina" :aria-label="m.gruppo ? 'Elimina il trasferimento' : 'Elimina il movimento'" @click="app.eliminaMovimento(m)">
          <Icona nome="cestino" />
        </button>
      </div>
    </div>
    <p v-if="visibili.length < stato.movimenti.length" class="sopra">
      <Pulsante piccolo @click="tutti = true">Mostra tutti ({{ stato.movimenti.length }})</Pulsante>
    </p>
    <p v-if="stato.movimentiTotali > stato.movimenti.length" class="tenue piccolo sopra">
      Sono mostrati gli ultimi {{ stato.movimenti.length }} movimenti su {{ stato.movimentiTotali }}. L'elenco completo è nel file CSV (sezione Dati).
    </p>
  </Carta>
</template>
