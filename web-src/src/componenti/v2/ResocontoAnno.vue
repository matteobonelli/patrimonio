<!-- Resoconto dell'anno (GET /api/v2/resoconto-anno, 2/12/2026), nella scheda «Resoconto» della Dashboard con la scelta «Anno».
     Di base l'anno in corso; le frecce passano agli altri anni con dati. Variazione del patrimonio scomposta e rendimento
     del periodo, una riga per mese, spese per categoria, redditi e costi, strumenti migliori e peggiori, asset class a fine
     anno. Se l'anno è in corso o i dati partono a metà, lo dice. «Stampa» stampa solo il resoconto (stessa classe
     v2-resoconto del resoconto mensile). Con un server di prima chiede di riavviare. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { dataIt, euro, euroSegno, num, pct, segno } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
const errore = ref('')
const vecchio = ref(false)
const anno = ref('')               // vuoto = anno in corso (lo sceglie il server)

async function carica() {
  const perimetro = app.v2.perimetro
  const q = new URLSearchParams({ perimetro })
  if (anno.value) q.set('anno', anno.value)
  try {
    const r = await api('GET', '/v2/resoconto-anno?' + q)
    if (app.v2.perimetro !== perimetro) return
    dati.value = r
    errore.value = ''
    vecchio.value = false
  } catch (e) {
    if (e.stato === 404) vecchio.value = true
    else errore.value = e.message
  }
}
watch([() => app.v2.perimetro, anno], carica, { immediate: true })

const anni = computed(() => (dati.value && dati.value.anni) || [])
const piuVecchio = computed(() => dati.value && anni.value.includes(dati.value.anno - 1) ? String(dati.value.anno - 1) : null)
const piuNuovo = computed(() => dati.value && anni.value.includes(dati.value.anno + 1) ? String(dati.value.anno + 1) : null)

const v = computed(() => dati.value && dati.value.variazione)
const cat = computed(() => dati.value && dati.value.categorie)
const ZONE = { verde: 'verde', gialla: 'gialla', rossa: 'rossa' }
const zonaTesto = (c) => !c.zona ? 'senza fasce' : 'zona ' + ZONE[c.zona] + (c.lato ? (c.lato === 'sotto' ? ' (sotto)' : ' (sopra)') : '')

function stampa() {
  document.body.classList.add('stampa-resoconto')
  const togli = () => { document.body.classList.remove('stampa-resoconto'); window.removeEventListener('afterprint', togli) }
  window.addEventListener('afterprint', togli)
  window.print()
}
</script>

<template>
  <div v-if="vecchio" class="carta vuoto"><p>Riavvia l'app (chiudi la finestra nera e riapri <strong>avvia.bat</strong>) per vedere il resoconto dell'anno.</p></div>
  <div v-else-if="dati" class="v2-resoconto">
    <Carta :titolo="'Resoconto del ' + dati.anno">
      <template #azioni>
        <Pulsante piccolo :disabled="!piuVecchio" @click="anno = piuVecchio" aria-label="Anno prima">‹</Pulsante>
        <Pulsante piccolo :disabled="!piuNuovo" @click="anno = piuNuovo" aria-label="Anno dopo">›</Pulsante>
        <Pulsante piccolo @click="stampa">Stampa</Pulsante>
        <Aiuto>Il resoconto si ricalcola ogni volta dai dati: se correggi un movimento o un prezzo, cambia anche il resoconto. Vale per il perimetro scelto in alto ({{ dati.perimetro }}).</Aiuto>
      </template>
      <p v-if="dati.senza_dati" class="tenue">In questo anno l'app non ha dati.</p>
      <template v-else>
        <p v-if="dati.parziale" class="avviso piccolo">
          Anno parziale: i numeri vanno dal {{ dataIt(dati.dal) }} al {{ dataIt(dati.al) }}<template v-if="dati.dati_dal"> (i dati dell'app partono da lì)</template><template v-if="dati.in_corso">, e cambieranno fino a fine anno</template>.
        </p>
        <div class="v2-resoconto-cifre">
          <div><div class="tenue piccolo">{{ dati.dati_dal ? 'Patrimonio di partenza' : 'Patrimonio a inizio anno' }}</div><div class="v2-resoconto-grande">{{ euro(v.iniziale, 0) }}</div></div>
          <div><div class="tenue piccolo">Patrimonio al {{ dataIt(dati.al) }}</div><div class="v2-resoconto-grande">{{ euro(v.finale, 0) }}</div></div>
          <div><div class="tenue piccolo">Differenza</div><div class="v2-resoconto-grande" :class="segno(v.differenza)">{{ euroSegno(v.differenza) }}</div></div>
          <div><div class="tenue piccolo">Rendimento (TWRR) del periodo</div><div class="v2-resoconto-grande" :class="segno(dati.rendimento.twrr)">{{ dati.rendimento.twrr == null ? '—' : pct(dati.rendimento.twrr) }}</div></div>
        </div>
        <table class="v2-tabella v2-resoconto-scomposta">
          <caption class="tenue piccolo">Da dove viene la differenza</caption>
          <tbody>
            <tr><td>Soldi versati meno soldi tolti</td><td class="num">{{ euroSegno(v.versati) }}</td></tr>
            <tr><td>Guadagno o perdita del mercato</td><td class="num" :class="segno(v.mercato)">{{ euroSegno(v.mercato) }}</td></tr>
            <tr class="tenue"><td>· di cui prezzi</td><td class="num">{{ euroSegno(v.prezzi) }}</td></tr>
            <tr class="tenue"><td>· di cui interessi, dividendi e cedole</td><td class="num">{{ euroSegno(v.redditi) }}</td></tr>
            <tr v-if="v.imposte" class="tenue"><td>· di cui imposte pagate</td><td class="num">{{ euroSegno(-v.imposte) }}</td></tr>
          </tbody>
        </table>
        <p v-if="dati.rendimento.stato === 'stimato'" class="tenue piccolo">Rendimento stimato: alcuni giorni hanno prezzi ricostruiti.</p>
        <p v-if="dati.parziale" class="tenue piccolo">Il rendimento è quello del periodo, non un rendimento annuo.</p>
      </template>
    </Carta>

    <template v-if="!dati.senza_dati">
      <Carta titolo="Mese per mese" piegabile chiave="resoconto-anno-mesi">
        <template #azioni><Aiuto>Per ogni mese: patrimonio a fine mese, soldi versati meno tolti, guadagno o perdita del mercato, rendimento (TWRR) del mese, e dai conti entrate, spese e risparmio (come nella carta «Spese e risparmio» del resoconto del mese). Il primo e l'ultimo mese possono essere parziali.</Aiuto></template>
        <div class="v2-tabella-scorre">
          <table class="v2-tabella">
            <thead><tr><th>Mese</th><th class="num">Patrimonio a fine mese</th><th class="num">Versati</th><th class="num">Mercato</th><th class="num">Rendimento</th><th class="num">Entrate</th><th class="num">Spese</th><th class="num">Risparmio</th></tr></thead>
            <tbody>
              <tr v-for="m in dati.mesi" :key="m.mese">
                <td>{{ m.nome }}<span v-if="m.parziale" class="tenue"> (parziale)</span></td>
                <td class="num">{{ euro(m.finale, 0) }}</td>
                <td class="num">{{ euroSegno(m.versati) }}</td>
                <td class="num" :class="segno(m.mercato)">{{ euroSegno(m.mercato) }}</td>
                <td class="num" :class="segno(m.twrr)">{{ m.twrr == null ? '—' : pct(m.twrr) }}</td>
                <td class="num">{{ euroSegno(m.entrate) }}</td>
                <td class="num">{{ euroSegno(m.spese) }}</td>
                <td class="num" :class="segno(m.risparmio)">{{ euroSegno(m.risparmio) }}<span v-if="m.risparmio_pct != null" class="tenue"> ({{ num(m.risparmio_pct, 0) }}%)</span></td>
              </tr>
            </tbody>
            <tfoot>
              <tr>
                <th>Totale</th><td class="num">{{ euro(v.finale, 0) }}</td>
                <td class="num">{{ euroSegno(v.versati) }}</td>
                <td class="num" :class="segno(v.mercato)">{{ euroSegno(v.mercato) }}</td>
                <td class="num" :class="segno(dati.rendimento.twrr)">{{ dati.rendimento.twrr == null ? '—' : pct(dati.rendimento.twrr) }}</td>
                <td class="num">{{ euroSegno(cat.entrate) }}</td>
                <td class="num">{{ euroSegno(cat.spese) }}</td>
                <td class="num" :class="segno(cat.risparmio)">{{ euroSegno(cat.risparmio) }}</td>
              </tr>
            </tfoot>
          </table>
        </div>
        <p class="tenue piccolo">Acquisti dell'anno {{ euro(dati.operazioni.acquisti) }}<template v-if="dati.operazioni.vendite"> · vendite {{ euro(dati.operazioni.vendite) }}</template> ({{ dati.operazioni.quante }} operazioni).</p>
      </Carta>

      <Carta titolo="Spese e risparmio dell'anno" piegabile chiave="resoconto-anno-spese">
        <template #azioni><Aiuto>Come nel resoconto del mese, ma sull'anno intero: entrate dei conti più interessi, dividendi e cedole; spese per categoria, più imposte e commissioni; risparmio = entrate meno spese. Non contano acquisti e vendite di titoli, giroconti e rettifiche di saldo.</Aiuto></template>
        <div class="v2-resoconto-cifre">
          <div><div class="tenue piccolo">Entrate</div><div class="v2-resoconto-grande su">{{ euroSegno(cat.entrate) }}</div></div>
          <div><div class="tenue piccolo">Spese</div><div class="v2-resoconto-grande">{{ euroSegno(cat.spese) }}</div></div>
          <div><div class="tenue piccolo">Risparmio<template v-if="cat.risparmio_pct != null"> ({{ num(cat.risparmio_pct, 1) }}% delle entrate)</template></div><div class="v2-resoconto-grande" :class="segno(cat.risparmio)">{{ euroSegno(cat.risparmio) }}</div></div>
        </div>
        <div class="v2-griglia-2">
          <div>
            <p v-if="!cat.per_spesa.length" class="tenue">Nessuna spesa nell'anno.</p>
            <table v-else class="v2-tabella">
              <caption class="tenue piccolo">Spese per categoria</caption>
              <tbody><tr v-for="c in cat.per_spesa" :key="c.categoria"><td :class="{ tenue: c.categoria === 'Senza categoria' }">{{ c.categoria }}</td><td class="num">{{ euroSegno(c.importo) }}</td><td class="num tenue">{{ c.pct == null ? '' : num(c.pct, 0) + '%' }}</td></tr></tbody>
            </table>
          </div>
          <div>
            <table v-if="cat.per_entrata.length" class="v2-tabella">
              <caption class="tenue piccolo">Entrate</caption>
              <tbody><tr v-for="c in cat.per_entrata" :key="c.categoria"><td :class="{ tenue: c.categoria === 'Senza categoria' }">{{ c.categoria }}</td><td class="num su">{{ euroSegno(c.importo) }}</td></tr></tbody>
            </table>
          </div>
        </div>
        <p v-if="cat.senza_categoria" class="tenue piccolo">{{ cat.senza_categoria }} {{ cat.senza_categoria === 1 ? 'movimento è' : 'movimenti sono' }} senza categoria: <button class="collegamento" @click="app.vai('movimenti')">dagli una categoria in Movimenti</button>.</p>
        <p v-if="dati.rettifiche" class="tenue piccolo">Rettifiche di saldo, non contate: {{ euroSegno(dati.rettifiche) }}.</p>
      </Carta>

      <div class="v2-griglia-2">
        <Carta titolo="Redditi e costi" piegabile chiave="resoconto-anno-costi">
          <template #azioni><Aiuto>Redditi: interessi, dividendi e cedole incassati nel periodo. Imposte: quelle pagate (bollo, ritenute, imposte sulle operazioni). Commissioni: quelle pagate su acquisti e vendite. Il dettaglio fiscale è nella scheda Tasse.</Aiuto></template>
          <table class="v2-tabella">
            <tbody>
              <tr><td>Interessi, dividendi e cedole</td><td class="num su">{{ euroSegno(dati.costi.redditi) }}</td></tr>
              <tr><td>Imposte pagate</td><td class="num">{{ euroSegno(-dati.costi.imposte) }}</td></tr>
              <tr><td>Commissioni su acquisti e vendite</td><td class="num">{{ euroSegno(-dati.costi.commissioni) }}</td></tr>
            </tbody>
          </table>
        </Carta>
        <Carta titolo="Strumenti dell'anno" piegabile chiave="resoconto-anno-strumenti">
          <template #azioni><Aiuto>Guadagno o perdita in euro di ogni strumento nel periodo (valore finale meno valore iniziale, meno gli acquisti, più vendite e dividendi). La percentuale è quanto si è mosso il prezzo in euro, solo per gli strumenti che c'erano già all'inizio.</Aiuto></template>
          <p v-if="!dati.strumenti.migliori.length && !dati.strumenti.peggiori.length" class="tenue">Nessuno strumento nell'anno.</p>
          <div v-else class="v2-resoconto-strumenti">
            <div>
              <div class="tenue piccolo">Meglio</div>
              <ul class="v2-resoconto-lista"><li v-for="s in dati.strumenti.migliori" :key="s.strumento_id">{{ s.nome }}<span v-if="s.venduto" class="tenue"> (venduto)</span> · <span class="su">{{ euroSegno(s.euro) }}</span><span v-if="s.pct != null" class="tenue">&nbsp;({{ pct(s.pct) }})</span></li></ul>
              <p v-if="!dati.strumenti.migliori.length" class="tenue piccolo">Nessuno in guadagno.</p>
            </div>
            <div>
              <div class="tenue piccolo">Peggio</div>
              <ul class="v2-resoconto-lista"><li v-for="s in dati.strumenti.peggiori" :key="s.strumento_id">{{ s.nome }}<span v-if="s.venduto" class="tenue"> (venduto)</span> · <span class="giu">{{ euroSegno(s.euro) }}</span><span v-if="s.pct != null" class="tenue">&nbsp;({{ pct(s.pct) }})</span></li></ul>
              <p v-if="!dati.strumenti.peggiori.length" class="tenue piccolo">Nessuno in perdita.</p>
            </div>
          </div>
        </Carta>
      </div>

      <Carta :titolo="'Asset class al ' + dataIt(dati.al)" piegabile chiave="resoconto-anno-classi">
        <template #azioni><Aiuto>Peso di ogni asset class sulla parte investita (senza la liquidità dei conti) ai prezzi di quel giorno, con obiettivo e zona delle fasce del ribilanciamento di oggi.</Aiuto></template>
        <p v-if="!dati.fasce" class="tenue">Niente di investito a fine periodo.</p>
        <template v-else>
          <table class="v2-tabella">
            <thead><tr><th>Classe</th><th class="num">Peso</th><th class="num">Obiettivo</th><th>Zona</th></tr></thead>
            <tbody>
              <tr v-for="c in dati.fasce.classi" :key="c.classe">
                <td>{{ c.nome }}</td><td class="num">{{ num(c.pct, 1) }} %</td>
                <td class="num">{{ c.obiettivo == null ? '—' : num(c.obiettivo, 1) + ' %' }}</td>
                <td><span v-if="c.zona" class="v2-resoconto-zona" :class="'zona-' + c.zona">{{ zonaTesto(c) }}</span><span v-else class="tenue">{{ zonaTesto(c) }}</span></td>
              </tr>
            </tbody>
          </table>
          <p v-if="dati.fasce.di_tutto" class="tenue piccolo">Obiettivi e fasce di «Tutto»: questo perimetro non ne ha di suoi.</p>
        </template>
      </Carta>

      <p class="tenue piccolo">
        Affidabilità: {{ dati.affidabilita.giorni }} giorni,
        <template v-if="!dati.affidabilita.stimati && !dati.affidabilita.mancanti">tutti con prezzi veri.</template>
        <template v-else>{{ dati.affidabilita.stimati }} con prezzi stimati e {{ dati.affidabilita.mancanti }} con prezzi mancanti.</template>
      </p>
    </template>
    <p v-if="errore" class="avviso">{{ errore }}</p>
  </div>
  <p v-else-if="errore" class="avviso">{{ errore }}</p>
</template>
