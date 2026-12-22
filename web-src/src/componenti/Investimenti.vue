<!-- Schermata «Investimenti»: la scheda di una posizione, aperta da Titoli o dalla Dashboard (valori, rendimento, andamento, operazioni, frazionamenti, prezzi manuali).
     I dati e i calcoli di testo sono quelli dell'app (`app`, vedi logica/app.js); le finestre sono in Finestre.vue.
     Il grafico del prezzo è il componente GraficoPrezzo.vue. -->
<script setup>
import RigaDati from './base/RigaDati.vue'
import Carta from './base/Carta.vue'
import Icona from './base/Icona.vue'
import Pulsante from './base/Pulsante.vue'
import Segmenti from './base/Segmenti.vue'
import { computed, ref } from 'vue'
import GraficoPrezzo from './GraficoPrezzo.vue'
import { euro, euroSegno, segno, num, pct, dataIt, quantita } from '../logica/formati.js'
import { app } from '../logica/app.js'

const stato = app        // le schermate leggono lo stato e chiamano le funzioni dello stesso oggetto: l'app

const VUOTI = { conti: [], posizioni: [], ripartizione: [] }
const dati = computed(() => stato.dati || VUOTI)
const pos = computed(() => stato.pos || {})
const dettaglio = computed(() => stato.dettaglio || { strumento: null, operazioni: [], prezzi_manuali: [], frazionamenti: [] })
const andamento = computed(() => stato.andamento)

// Sezioni che si chiudono su telefono (toccando il titolo) e azioni extra della scheda.
const piegaAndamento = ref(false)
const piegaOperazioni = ref(false)
const altreAzioni = ref(false)
const schermoStretto = () => window.matchMedia('(max-width: 819.98px)').matches
function tocca(piega, evento) {
  if (!evento.target.closest('button, a, input, select') && schermoStretto()) piega.value = !piega.value
}
</script>

<template>
  <!-- Senza una posizione aperta (per esempio dopo aver ricaricato la pagina): si torna a Titoli. -->
  <div v-if="!stato.dettaglioId" class="carta vuoto">
    <p>Scegli un titolo in <strong>Titoli → Strumenti</strong> e premi «Scheda» per aprirne la scheda.</p>
    <Pulsante @click="app.vai('strumenti')">Vai agli strumenti</Pulsante>
  </div>

  <!-- SCHEDA DI UNA POSIZIONE -->
  <div v-else class="pila">
    <div><Pulsante piccolo @click="app.vai('strumenti')" icona="indietro">Torna agli strumenti</Pulsante></div>
    <Carta>
      <div class="carta-testa">
        <div class="restringibile">
          <h1>{{ pos.nome }}</h1>
          <div class="tenue">{{ app.sottotitolo(pos) + (pos.isin ? ' · ISIN ' + pos.isin : '') }}</div>
        </div>
        <div class="azioni azioni-pos" :class="{ 'altre-aperte': altreAzioni }">
          <Pulsante piccolo primario @click="app.apriOperazione(null, 'acquisto')" icona="piu">Acquisto</Pulsante>
          <Pulsante piccolo v-show="!pos.chiusa" @click="app.apriOperazione(null, 'vendita')" icona="meno">Vendita</Pulsante>
          <button v-show="pos.fonte === 'manuale'" class="pulsante piccolo extra" @click="app.apriPrezzo()">Aggiorna prezzo</button>
          <button v-show="pos.quotazione !== 'percentuale'" class="pulsante piccolo extra" @click="app.apriFrazionamento()">Frazionamento</button>
          <button v-show="pos.classe === 'azione' && !pos.chiusa" class="pulsante piccolo extra" @click="app.apriControllo(pos.id)">Controllo</button>
          <button class="pulsante piccolo extra" @click="app.apriProfilo()">Profilo e nota</button>
          <span class="gruppo-icone extra">
            <button class="icona-btn" title="Modifica lo strumento" aria-label="Modifica lo strumento" @click="app.apriStrumento()"><Icona nome="matita" /></button>
            <button class="icona-btn pericolo" title="Elimina la posizione" aria-label="Elimina la posizione" @click="app.eliminaPosizione()"><Icona nome="cestino" /></button>
          </span>
          <button type="button" class="pulsante piccolo altre-tasto" :aria-expanded="altreAzioni" @click="altreAzioni = !altreAzioni">{{ altreAzioni ? 'Meno azioni' : 'Altre azioni' }}</button>
        </div>
      </div>
      <div v-show="!pos.chiusa && pos.stato === 'non_disponibile'" class="nota-modulo sotto-spazio">
        <span>{{ 'Prezzo non disponibile' + (pos.motivo ? ': ' + pos.motivo : '') + '. Questa posizione non è compresa nel totale.' }}</span>
        <button v-show="pos.fonte !== 'manuale'" class="pulsante piccolo a-lato" @click="app.passaAManuale()">Passa al prezzo manuale</button>
      </div>
      <div v-show="pos.paese || pos.settore || pos.nota_libera" class="nota-posizione">
        <span v-show="pos.paese" class="etichetta">{{ pos.paese }}</span>
        <span v-show="pos.settore" class="etichetta">{{ pos.settore }}</span>
        <span v-show="pos.nota_libera" class="tenue">{{ pos.nota_libera }}</span>
      </div>
      <div class="testata-griglia">
        <section class="riquadro">
          <h2 class="titoletto">Valore</h2>
          <div class="scheda-cifre testata-colonna">
            <div class="cifra principale">
              <span>Valore di adesso</span><strong>{{ euro(pos.valore_eur) }}</strong>
              <small v-show="dati.totale > 0 && pos.valore_eur != null">{{ num(pos.valore_eur / dati.totale * 100, 1, 1) + '% del patrimonio' }}</small>
            </div>
            <div class="cifra">
              <span>Guadagno o perdita</span>
              <strong :class="segno(pos.guadagno_eur)">{{ euroSegno(pos.guadagno_eur) }}</strong>
              <small :class="segno(pos.guadagno_eur)">{{ pct(pos.guadagno_pct) }}</small>
            </div>
            <div class="cifra">
              <span>Variazione giornaliera</span>
              <strong>{{ euroSegno(pos.var_giorno_eur) }}</strong>
              <small><span>{{ pct(pos.var_giorno_pct) }}</span> <span>{{ app.notaSeduta(pos) }}</span></small>
            </div>
          </div>
        </section>
        <section class="riquadro">
          <h2 class="titoletto">Prezzo</h2>
          <div class="scheda-cifre testata-colonna">
            <div class="cifra">
              <span>Prezzo attuale</span><strong>{{ app.prezzo(pos.prezzo, pos) }}</strong>
              <small><span v-show="app.statoTesto(pos)" class="etichetta" :class="'st-' + app.statoVista(pos)">{{ app.statoTesto(pos) }}</span> <span>{{ app.orarioPrezzo(pos) }}</span></small>
            </div>
            <div class="cifra"><span>Prezzo medio di carico</span><strong>{{ app.prezzo(pos.prezzo_medio, pos) }}</strong><small>commissioni comprese</small></div>
            <div v-show="pos.valuta !== 'EUR'" class="cifra">
              <span>{{ 'Cambio EUR/' + pos.valuta }}</span><strong>{{ pos.cambio == null ? '—' : num(pos.cambio, 4, 4) }}</strong><small>{{ app.notaCambio(pos) }}</small>
            </div>
          </div>
        </section>
        <section class="riquadro">
          <h2 class="titoletto">Posizione</h2>
          <div class="scheda-cifre testata-colonna">
            <div class="cifra"><span>{{ pos.quotazione === 'percentuale' ? 'Valore nominale' : 'Quantità' }}</span><strong>{{ quantita(pos.quantita, 8) }}</strong></div>
            <div class="cifra"><span>Costo di carico</span><strong>{{ euro(pos.costo_eur) }}</strong><small v-show="pos.valuta !== 'EUR'">al cambio di ogni acquisto</small></div>
            <div v-show="pos.realizzato_eur" class="cifra"><span>Già realizzato con le vendite</span><strong :class="segno(pos.realizzato_eur)">{{ euroSegno(pos.realizzato_eur) }}</strong></div>
          </div>
        </section>
      </div>
    </Carta>

    <!-- Rendimento della posizione e confronto con l'indice -->
    <Carta titolo="Rendimento e confronto" piatta v-if="stato.rendimentoPos">
      <div class="elenco-dati">
        <RigaDati>
          <template #sinistra><strong>Guadagno sugli importi messi</strong><span class="tenue">{{ app.rendimentoPosizione(stato.rendimentoPos) }}</span></template>
          <span class="num" :class="segno(stato.rendimentoPos.guadagno)">{{ euroSegno(stato.rendimentoPos.guadagno) }}</span>
        </RigaDati>
        <div v-show="pos.realizzato_eur" class="riga-dati"><div class="tenue">{{ 'Include ' + euroSegno(pos.realizzato_eur) + ' già realizzati con le vendite: sulla parte ancora in portafoglio il guadagno è ' + euroSegno(pos.guadagno_eur) + ' (costo di carico ' + euro(pos.costo_eur) + ')' }}</div></div>
        <div class="riga-dati"><div class="tenue">{{ app.nettoPosizione(stato.rendimentoPos) }}</div></div>
      </div>
      <p class="tenue piccolo sopra">Il confronto compra l'indice mondiale (MNDO) negli stessi giorni e per gli stessi importi delle tue operazioni. Dividendi non compresi: non è un consiglio di investimento.</p>
    </Carta>

    <!-- Andamento del prezzo con medie e livelli -->
    <Carta v-show="andamento.stato !== 'inattivo'"   :class="{ aperta: piegaAndamento }" aria-labelledby="andamento-titolo" class="piegabile">
      <div class="carta-testa" @click="tocca(piegaAndamento, $event)">
        <h2 id="andamento-titolo">Andamento del prezzo</h2>
        <button type="button" class="piega-tasto" :aria-expanded="piegaAndamento" :aria-label="(piegaAndamento ? 'Chiudi' : 'Apri') + ' la sezione'" @click.stop="piegaAndamento = !piegaAndamento"><span aria-hidden="true"></span></button>
        <Segmenti v-show="stato.andamentoGrafico" etichetta="Periodo del grafico" :opzioni="stato.periodiAndamento.map((p) => ({ valore: p.giorni, testo: p.nome }))" :model-value="andamento.giorni" @update:model-value="(v) => app.caricaAndamento(v)" />
      </div>
      <p v-show="stato.andamentoMessaggio" class="tenue" role="status">{{ stato.andamentoMessaggio }}</p>
      <div v-show="stato.andamentoGrafico" class="linea-contenitore alto">
        <GraficoPrezzo :dati="stato.datiPrezzo" :riservato="stato.riservato" />
      </div>
      <details v-show="stato.andamentoGrafico" class="nota-info"><summary>Come si legge</summary><p class="tenue piccolo sopra">Chiusure giornaliere (più il prezzo di adesso). La linea tratteggiata è il tuo prezzo medio di carico; le altre due sono le medie a 50 e 200 giorni. Sono prezzi passati, non una previsione né un consiglio di acquisto o vendita.</p></details>
    </Carta>

    <Carta :class="{ aperta: piegaOperazioni }" class="piegabile">
      <div class="carta-testa" @click="tocca(piegaOperazioni, $event)">
        <h2>Operazioni</h2>
        <button type="button" class="piega-tasto" :aria-expanded="piegaOperazioni" :aria-label="(piegaOperazioni ? 'Chiudi' : 'Apri') + ' la sezione'" @click.stop="piegaOperazioni = !piegaOperazioni"><span aria-hidden="true"></span></button>
      </div>
      <p v-show="!dettaglio.strumento" class="tenue" role="status"><span class="rotella" aria-hidden="true"></span> Carico le operazioni…</p>
      <div class="scorri">
        <table class="operazioni">
          <thead>
            <tr>
              <th>Data</th><th>Tipo</th><th class="num">{{ pos.quotazione === 'percentuale' ? 'Nominale' : 'Quantità' }}</th><th class="num">Prezzo</th><th class="num">Commissioni</th>
              <th v-show="pos.valuta !== 'EUR'" class="num">Cambio</th><th class="num">Controvalore</th><th></th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="o in dettaglio.operazioni" :key="o.id">
              <td class="op-data">{{ dataIt(o.data) }}</td>
              <td class="op-tipo">{{ o.tipo === 'acquisto' ? 'Acquisto' : 'Vendita' }}</td>
              <td class="num op-q">{{ quantita(o.quantita, 8) }}</td>
              <td class="num op-prezzo">{{ app.prezzo(o.prezzo, pos, o.valuta) }}</td>
              <td class="num op-comm" :class="{ nulla: !Number(o.commissioni) }">{{ Number(o.commissioni) ? num(o.commissioni, 2, 2) + ' ' + o.valuta : '—' }}</td>
              <td v-show="pos.valuta !== 'EUR'" class="num op-cambio"><span>{{ num(o.cambio, 4, 4) }}</span><span class="tenue piccolo">{{ o.cambio_manuale ? ' (tuo)' : '' }}</span></td>
              <td class="num op-totale">{{ euro(o.totale_eur) }}</td>
              <td class="stretta op-azioni">
                <button class="icona-btn" title="Modifica" aria-label="Modifica l'operazione" @click="app.apriOperazione(o)"><Icona nome="matita" /></button>
                <button class="icona-btn pericolo" title="Elimina" aria-label="Elimina l'operazione" @click="app.eliminaOperazione(o)"><Icona nome="cestino" /></button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </Carta>

    <Carta titolo="Frazionamenti registrati" v-show="dettaglio.frazionamenti && dettaglio.frazionamenti.length">
      <div v-for="f in (dettaglio.frazionamenti || [])" :key="f.id" class="mov">
        <div class="mov-desc">
          <strong>{{ dataIt(f.data) }}</strong>
          <span>{{ 'Per ogni ' + f.da + (f.da === 1 ? ' azione vecchia ne ricevi ' : ' vecchie ne ricevi ') + f.a + '. Operazioni rettificate: ' + f.operazioni + '.' }}</span>
        </div>
      </div>
    </Carta>

    <Carta titolo="Prezzi inseriti a mano" v-show="pos.fonte === 'manuale'"><template #azioni><Pulsante piccolo @click="app.apriPrezzo()">Aggiorna prezzo</Pulsante></template>
      <div v-show="!dettaglio.prezzi_manuali.length" class="vuoto"><p>Nessun prezzo inserito: la posizione non è compresa nel totale.</p></div>
      <div v-for="pm in dettaglio.prezzi_manuali" :key="pm.id" class="mov">
        <div class="mov-desc"><strong>{{ dataIt(pm.data) }}</strong></div>
        <div class="mov-importo num">{{ app.prezzo(pm.prezzo, pos) }}</div>
        <div class="mov-azioni"><button class="icona-btn pericolo" title="Elimina" aria-label="Elimina il prezzo" @click="app.eliminaPrezzo(pm)"><Icona nome="cestino" /></button></div>
      </div>
    </Carta>
  </div>
</template>
