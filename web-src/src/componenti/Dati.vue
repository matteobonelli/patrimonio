<!-- Schermata «Dati»: aspetto, esportazione e importazione CSV, estratto conto, pagina da condividere,
     accesso dal telefono, copie di sicurezza e ripristino.
     Dal 2/12/2026, nella carta dell'estratto conto, la «cartella degli estratti» (GET/PUT /api/estratti/cartella):
     l'app ci cerca gli estratti nuovi e li propone in Da fare; con un server di prima la riga non compare.
     I dati e le azioni (importare, impostare la password, ripristinare) sono quelli dell'app (`app`, vedi logica/app.js). -->
<script setup>
import RigaDati from './base/RigaDati.vue'
import Icona from './base/Icona.vue'
import Pulsante from './base/Pulsante.vue'
import { computed, ref } from 'vue'
import { app } from '../logica/app.js'
import { api } from '../logica/server.js'
import Carta from './base/Carta.vue'
import Aiuto from './base/Aiuto.vue'
import Segmenti from './base/Segmenti.vue'

const stato = app        // le schermate leggono lo stato e chiamano le funzioni dello stesso oggetto: l'app

const dati = computed(() => stato.dati || { rete_locale: false, password_impostata: false, copie: null, copia_esterna: null })
const copiaEsternaAttiva = computed(() => !!(dati.value.copia_esterna && dati.value.copia_esterna.attiva))

// Cartella degli estratti: dove l'app cerca da sola gli estratti scaricati (server dal 2/12/2026)
const cartella = ref(null)
const cartellaTesto = ref('')
const cambiaCartella = ref(false)
api('GET', '/estratti/cartella').then((r) => { cartella.value = r }).catch(() => { cartella.value = null })
function apriCambio() {
  cartellaTesto.value = (cartella.value && (cartella.value.cartella || cartella.value.suggerita)) || ''
  cambiaCartella.value = true
}
async function salvaCartella(testo) {
  try {
    cartella.value = await api('PUT', '/estratti/cartella', { cartella: testo })
    cambiaCartella.value = false
    const n = cartella.value.file.length
    app.avvisa(!testo ? 'Non cerco più gli estratti in una cartella.'
      : n ? `Cartella salvata: ${n === 1 ? 'un estratto nuovo' : n + ' estratti nuovi'} in Da fare.` : 'Cartella salvata: per ora nessun estratto nuovo.')
  } catch (e) { app.avvisa(e.message, 'errore') }
}

// Sezioni che su telefono si aprono e chiudono toccando il titolo.
const piegaCsv = ref(false)
const piegaAccesso = ref(false)
const piegaCopia = ref(false)
function tocca(piega, evento) {
  if (!evento.target.closest('button, a, input, select') && window.matchMedia('(max-width: 819.98px)').matches) piega.value = !piega.value
}
</script>

<template>
  <div class="intestazione"><h1>Dati</h1></div>

  <!-- Aspetto: la scelta più usata sta in cima -->
  <Carta titolo="Aspetto" piatta>
    <Segmenti larghi etichetta="Tema" :model-value="stato.tema" @update:model-value="(v) => app.impostaTema(v)"
      :opzioni="[{ valore: 'auto', testo: 'Come il dispositivo' }, { valore: 'chiaro', testo: 'Chiaro' }, { valore: 'scuro', testo: 'Scuro' }]" />
  </Carta>

  <Carta piatta :class="{ aperta: piegaCsv }" class="piegabile">
    <div class="carta-testa" @click="tocca(piegaCsv, $event)">
      <h2>Esporta e importa (CSV)</h2>
      <Aiuto>File con punto e virgola e virgola decimale, apribili con Excel. Prima di importare vedi un'anteprima e scegli se aggiungere o sostituire.</Aiuto>
      <button type="button" class="piega-tasto" :aria-expanded="piegaCsv" :aria-label="(piegaCsv ? 'Chiudi' : 'Apri') + ' la sezione'" @click.stop="piegaCsv = !piegaCsv"><span aria-hidden="true"></span></button>
    </div>
    <div class="elenco-dati">
      <RigaDati v-for="i in stato.insiemi" :key="i.id">
        <template #sinistra><strong>{{ i.nome }}</strong><span class="tenue">{{ i.descrizione }}</span></template>
        <div class="azioni">
          <a class="pulsante piccolo" :href="'/api/csv/' + i.id" :download="i.id + '.csv'"><Icona nome="scarica" />Esporta</a>
          <label class="pulsante piccolo"><Icona nome="carica" />Importa…
            <input type="file" accept=".csv,text/csv" hidden @change="app.scegliFile(i.id, $event)">
          </label>
        </div>
      </RigaDati>
    </div>
  </Carta>

  <Carta titolo="Importa estratto conto" piatta>
    <template #azioni><Aiuto>Scegli il file scaricato dalla banca: il CSV di Broker Demo o l'xlsx «Ultime transazioni» di BancaDemo. L'app registra operazioni, movimenti, interessi e dividendi e allinea i saldi. Prima di scrivere vedi un'anteprima e viene salvata una copia dei dati.</Aiuto></template>
    <label class="pulsante piccolo"><Icona nome="carica" />Scegli il file…
      <input type="file" accept=".csv,.xlsx,text/csv" hidden @change="app.scegliEstratto($event)">
    </label>
    <div v-if="cartella" class="elenco-dati">
      <RigaDati>
        <template #sinistra>
          <strong>Cartella degli estratti</strong>
          <span class="tenue" v-if="cartella.cartella">{{ cartella.cartella }}: gli estratti scaricati qui negli ultimi 45 giorni, se portano qualcosa di nuovo, compaiono in Da fare.</span>
          <span class="tenue" v-else>Scegli dove scarichi gli estratti (di solito Download): l'app li troverà da sola e li proporrà in Da fare.</span>
          <span v-if="cartella.errore" class="stato-mancante">{{ cartella.errore }}</span>
        </template>
        <div v-if="stato.dalComputer && !cambiaCartella" class="azioni">
          <Pulsante piccolo v-if="!cartella.cartella && cartella.suggerita" primario @click="salvaCartella(cartella.suggerita)">Usa Download</Pulsante>
          <Pulsante piccolo @click="apriCambio()">{{ cartella.cartella ? 'Cambia' : 'Scegli…' }}</Pulsante>
          <Pulsante piccolo pericolo v-if="cartella.cartella" @click="salvaCartella('')">Togli</Pulsante>
        </div>
      </RigaDati>
      <form v-if="cambiaCartella" class="riga-dati" @submit.prevent="salvaCartella(cartellaTesto)">
        <label class="campo"><span>Percorso completo della cartella</span><input type="text" v-model="cartellaTesto" required></label>
        <div class="azioni">
          <Pulsante piccolo @click="cambiaCartella = false">Annulla</Pulsante>
          <Pulsante piccolo primario type="submit">Salva</Pulsante>
        </div>
      </form>
    </div>
  </Carta>

  <Carta titolo="Pagina da condividere" piatta>
    <template #azioni><Aiuto>Una fotografia di sola lettura del patrimonio, un file che si apre in qualsiasi browser. Non si aggiorna e non dà accesso all'app né ai tuoi dati.</Aiuto></template>
    <div class="azioni">
      <Pulsante piccolo @click="app.scaricaIstantanea(false)" icona="scarica">Solo percentuali</Pulsante>
      <Pulsante piccolo @click="app.scaricaIstantanea(true)" icona="scarica">Con gli importi</Pulsante>
    </div>
  </Carta>

  <Carta piatta :class="{ aperta: piegaAccesso }" class="piegabile">
    <div class="carta-testa" @click="tocca(piegaAccesso, $event)">
      <h2>Accesso dal telefono</h2>
      <Aiuto v-if="dati.rete_locale">L'indirizzo da aprire sul telefono è scritto nella finestra del terminale.</Aiuto>
      <button type="button" class="piega-tasto" :aria-expanded="piegaAccesso" :aria-label="(piegaAccesso ? 'Chiudi' : 'Apri') + ' la sezione'" @click.stop="piegaAccesso = !piegaAccesso"><span aria-hidden="true"></span></button>
    </div>
    <div class="elenco-dati">
      <RigaDati>
        <template #sinistra>
          <strong>{{ dati.rete_locale ? (dati.password_impostata ? 'Password impostata' : 'Nessuna password') : 'Accesso da rete locale disattivato' }}</strong>
          <span class="tenue">{{ !dati.rete_locale ? "L'app risponde solo a questo computer. Per usarla dal telefono vedi il README (CONSENTI_RETE_LOCALE)."
            : dati.password_impostata ? 'Dal telefono la password si chiede una volta e resta valida 30 giorni. Su questo computer non serve.'
            : 'Chiunque sia collegato alla tua rete può vedere e modificare i dati: imposta una password.' }}</span>
        </template>
        <span v-show="dati.rete_locale" class="etichetta" :class="dati.password_impostata ? 'lim-ok' : 'lim-vicino'">{{ dati.password_impostata ? 'protetto' : 'senza password' }}</span>
      </RigaDati>
      <div v-show="dati.rete_locale" class="riga-dati">
        <div v-show="!stato.dalComputer" class="tenue">La password si imposta e si cambia solo dal computer su cui gira l'app.</div>
        <div v-show="stato.dalComputer" class="azioni">
          <Pulsante piccolo @click="app.apriPassword()">{{ dati.password_impostata ? 'Cambia password' : 'Imposta password' }}</Pulsante>
          <Pulsante piccolo pericolo v-show="dati.password_impostata" @click="app.rimuoviPassword()">Togli password</Pulsante>
        </div>
      </div>
    </div>
  </Carta>

  <Carta piatta :class="{ aperta: piegaCopia }" class="piegabile">
    <div class="carta-testa" @click="tocca(piegaCopia, $event)">
      <h2>Copia di sicurezza</h2>
      <Aiuto>La copia fuori dal PC è una cartella su un altro disco, una chiavetta o OneDrive: se il disco si rompe, le copie restano. Prima di ripristinare, i dati di adesso vengono salvati in una copia. Per ripristinare un file scaricato segui le istruzioni nel README.</Aiuto>
      <button type="button" class="piega-tasto" :aria-expanded="piegaCopia" :aria-label="(piegaCopia ? 'Chiudi' : 'Apri') + ' la sezione'" @click.stop="piegaCopia = !piegaCopia"><span aria-hidden="true"></span></button>
    </div>
    <div class="elenco-dati">
      <RigaDati v-if="dati.copie">
        <template #sinistra><strong>Copie automatiche</strong><span class="tenue">{{ app.testoCopie() }}</span></template>
        <span class="etichetta">{{ dati.copie.quante + (dati.copie.quante === 1 ? ' copia' : ' copie') }}</span>
      </RigaDati>
      <RigaDati v-if="dati.copia_esterna">
        <template #sinistra>
          <strong>Copia fuori dal PC</strong>
          <span class="tenue">{{ app.testoCopiaEsterna() }}</span>
        </template>
        <span class="etichetta" :class="app.statoCopiaEsterna().classe">{{ app.statoCopiaEsterna().testo }}</span>
      </RigaDati>
      <div v-show="dati.copia_esterna && stato.dalComputer" class="riga-dati">
        <div class="azioni">
          <Pulsante piccolo @click="app.apriCopiaEsterna()">{{ copiaEsternaAttiva ? 'Cambia cartella' : 'Scegli cartella' }}</Pulsante>
          <Pulsante piccolo v-if="copiaEsternaAttiva && 'prova' in dati.copia_esterna" @click="app.provaCopiaEsterna()">Prova la copia</Pulsante>
          <Pulsante piccolo pericolo v-show="copiaEsternaAttiva" @click="app.togliCopiaEsterna()">Togli</Pulsante>
        </div>
      </div>
      <RigaDati>
        <template #sinistra><strong>Tutti i dati in un file</strong><span class="tenue">Copia completa del database.</span></template>
        <a class="pulsante piccolo" href="/api/backup" download><Icona nome="scarica" />Scarica copia</a>
      </RigaDati>
      <RigaDati>
        <template #sinistra>
          <strong>Ripristina i dati</strong>
          <span class="tenue">{{ stato.dalComputer ? 'Torna a una copia automatica o a un file scaricato.' : "Il ripristino si fa solo dal computer su cui gira l'app." }}</span>
        </template>
        <Pulsante piccolo v-show="stato.dalComputer" @click="app.apriRipristino()">Ripristina…</Pulsante>
      </RigaDati>
    </div>
  </Carta>
</template>
