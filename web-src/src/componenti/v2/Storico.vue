<!-- Storico: gli strumenti venduti del tutto, con quanto investito, quanto incassato e il risultato realizzato; sotto,
     gli strumenti mai comprati (candidati). Al clic la riga mostra l'anagrafica. -->
<script setup>
import { computed, ref } from 'vue'
import { app } from '../../logica/app.js'
import { euro, euroSegno, num, dataIt } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Icona from '../base/Icona.vue'
import Riavvia from './Riavvia.vue'
import AnagraficaStrumento from './AnagraficaStrumento.vue'

const cerca = ref('')
const aperta = ref(null)
const pctS = (v) => v == null ? '—' : (v > 0 ? '+' : '') + num(v, 2) + ' %'
const tono = (v) => v == null || v === 0 ? '' : v > 0 ? 'su' : 'giu'
const trova = (x) => { const t = cerca.value.trim().toLowerCase(); return !t || [x.nome, x.isin, x.ticker, x.simbolo].some(y => y && y.toLowerCase().includes(t)) }
const venduti = computed(() => ((app.v2.andamento && app.v2.andamento.storico) || []).filter(trova))
const totali = computed(() => {
  const r = venduti.value
  const investito = r.reduce((s, x) => s + (x.investito || 0), 0)
  const realizzato = r.reduce((s, x) => s + (x.realizzato || 0), 0)
  return { investito, incassato: r.reduce((s, x) => s + (x.incassato || 0), 0), realizzato, pct: investito > 0 ? realizzato / investito * 100 : null }
})
// mai comprati: i candidati e gli strumenti registrati senza operazioni
const maiComprati = computed(() => {
  const a = app.v2.andamento || {}
  const usati = new Set([...(a.attuali || []), ...(a.storico || [])].map(x => x.strumento_id))
  return app.strumentiV2.filter(s => !usati.has(s.id)).filter(trova)
})
const apri = (id) => { aperta.value = aperta.value === id ? null : id }
</script>

<template>
  <div class="v2">
    <div class="v2-testa"><h1>Storico degli strumenti</h1></div>
    <Riavvia v-if="app.v2.attivo === false" />
    <div v-else-if="!app.v2.andamento" class="carta vuoto"><p role="status"><span class="rotella" aria-hidden="true"></span> Carico lo storico…</p></div>
    <div v-else-if="app.v2.andamento.assente" class="carta v2-riavvia">
      <h2>Riavvia l'app per vedere lo storico</h2>
      <p>L'interfaccia è già aggiornata, ma il programma sul computer è ancora quello di prima. Chiudi la finestra nera dell'app e riaprila con <strong>avvia.bat</strong>.</p>
    </div>
    <template v-else>
      <div class="v2-filtri">
        <label class="campo compatto"><span>Cerca</span><input type="search" v-model="cerca" placeholder="Nome, ISIN, ticker…"></label>
      </div>
      <Carta :titolo="'Venduti · ' + venduti.length">
        <template #azioni><Aiuto>Gli strumenti che hai venduto del tutto. Investito = quanto hai speso negli acquisti, commissioni comprese; incassato = quanto ti è entrato dalle vendite, al netto di commissioni e imposte. Risultato = guadagno o perdita realizzati (gli stessi numeri del «Realizzato» della Dashboard); la percentuale è sul totale investito. Clic sulla riga per l'anagrafica.</Aiuto></template>
        <div class="v2-tabella-scorre">
          <table class="v2-tabella tabella-storico">
            <thead><tr><th>Nome</th><th>Comprato</th><th>Venduto</th><th class="num">Investito</th><th class="num">Incassato</th><th class="num">Risultato</th><th class="num">%</th></tr></thead>
            <tbody>
              <template v-for="r in venduti" :key="r.strumento_id">
                <tr class="cliccabile" @click="apri(r.strumento_id)">
                  <td class="una-riga"><button type="button" class="apri-riga" :aria-expanded="aperta === r.strumento_id" :aria-label="'Dettaglio di ' + r.nome" @click.stop="apri(r.strumento_id)"><span aria-hidden="true"></span></button><strong>{{ r.nome }}</strong>
                    <span class="tenue piccolo sigla">{{ r.ticker }}</span></td>
                  <td>{{ r.primo_acquisto ? dataIt(r.primo_acquisto) : '—' }}</td>
                  <td>{{ r.ultima_vendita ? dataIt(r.ultima_vendita) : '—' }}</td>
                  <td class="num">{{ euro(r.investito) }}</td>
                  <td class="num">{{ euro(r.incassato) }}</td>
                  <td class="num" :class="tono(r.realizzato)"><strong>{{ euroSegno(r.realizzato) }}</strong></td>
                  <td class="num" :class="tono(r.realizzato)">{{ pctS(r.realizzato_pct) }}</td>
                </tr>
                <tr v-if="aperta === r.strumento_id" class="dettaglio">
                  <td colspan="7">
                    <div class="tenue piccolo">{{ r.comparti.length > 1 ? 'Comparti' : 'Comparto' }}: {{ r.comparti.join(', ') }}</div>
                    <AnagraficaStrumento :id="r.strumento_id" />
                  </td>
                </tr>
              </template>
              <tr v-if="!venduti.length"><td colspan="7" class="tenue">{{ cerca ? 'Nessuno strumento venduto corrisponde alla ricerca.' : 'Non hai ancora venduto del tutto nessuno strumento.' }}</td></tr>
            </tbody>
            <tfoot v-if="venduti.length > 1"><tr>
              <th>Totale</th><td></td><td></td><td class="num">{{ euro(totali.investito) }}</td><td class="num">{{ euro(totali.incassato) }}</td>
              <td class="num" :class="tono(totali.realizzato)"><strong>{{ euroSegno(totali.realizzato) }}</strong></td><td class="num" :class="tono(totali.realizzato)">{{ pctS(totali.pct) }}</td>
            </tr></tfoot>
          </table>
        </div>
      </Carta>
      <Carta v-if="maiComprati.length" :titolo="'Mai comprati · ' + maiComprati.length">
        <template #azioni><Aiuto>Strumenti registrati ma senza acquisti: i candidati che stai seguendo, o quelli aggiunti e non ancora comprati.</Aiuto></template>
        <ul class="elenco-mai-comprati">
          <li v-for="s in maiComprati" :key="s.id">
            <strong>{{ s.nome }}</strong> <span class="tenue piccolo">{{ s.ticker || s.simbolo }}<template v-if="s.isin"> · {{ s.isin }}</template></span>
            <span v-if="s.candidato" class="pastiglia">candidato</span>
            <button class="icona-btn a-lato" title="Modifica" :aria-label="'Modifica ' + s.nome" @click="app.apriStrumentoV2(s)"><Icona nome="matita" /></button>
          </li>
        </ul>
      </Carta>
    </template>
  </div>
</template>
