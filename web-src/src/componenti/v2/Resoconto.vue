<!-- Scheda «Resoconto» della Dashboard (GET /api/v2/resoconto, 2/12/2026): com'è andato un mese nel perimetro scelto.
     Di base l'ultimo mese chiuso; le frecce passano agli altri mesi con dati. Variazione del patrimonio scomposta,
     rendimento e riferimento, operazioni e PAC, entrate e uscite dei conti, interessi, strumenti migliori e peggiori,
     peso delle asset class a fine mese, spese previste e «Da fare» (solo mesi recenti), affidabilità dei prezzi. Accanto alle cifre principali, quelle del mese prima (mese_prima).
     «Stampa» stampa solo il resoconto (dal browser si può salvare come PDF). Con un server di prima chiede di riavviare. -->
<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { dataIt, euro, euroSegno, num, pct, segno } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
const errore = ref('')
const vecchio = ref(false)
const mese = ref('')               // vuoto = ultimo mese chiuso (lo sceglie il server)
const tuttiMovimenti = ref(false)

async function carica() {
  const perimetro = app.v2.perimetro
  const q = new URLSearchParams({ perimetro })
  if (mese.value) q.set('mese', mese.value)
  try {
    const r = await api('GET', '/v2/resoconto?' + q)
    if (app.v2.perimetro !== perimetro) return
    dati.value = r
    errore.value = ''
    vecchio.value = false
  } catch (e) {
    if (e.stato === 404) vecchio.value = true
    else errore.value = e.message
  }
}
watch([() => app.v2.perimetro, mese], carica, { immediate: true })

const elenco = computed(() => (dati.value && dati.value.mesi) || [])
const posizione = computed(() => elenco.value.findIndex(m => m.mese === (dati.value && dati.value.mese)))
const piuVecchio = computed(() => posizione.value >= 0 && posizione.value < elenco.value.length - 1 ? elenco.value[posizione.value + 1].mese : null)
const piuNuovo = computed(() => posizione.value > 0 ? elenco.value[posizione.value - 1].mese : null)

const NATURE = { versamento: 'Entrate (stipendio, bonifici in arrivo)', prelievo: 'Uscite (spese, bonifici fatti)', interessi: 'Interessi',
  dividendo: 'Dividendi', cedola: 'Cedole', commissione: 'Commissioni', imposta: 'Imposte', rimborso: 'Rimborsi',
  trasferimento: 'Trasferimenti con conti fuori dal perimetro', rettifica: 'Rettifiche di saldo' }
const nomeNatura = (n) => NATURE[n] || n
const ZONE = { verde: 'verde', gialla: 'gialla', rossa: 'rossa' }
const zonaTesto = (c) => !c.zona ? 'senza fasce' : 'zona ' + ZONE[c.zona] + (c.lato ? (c.lato === 'sotto' ? ' (sotto)' : ' (sopra)') : '')

const v = computed(() => dati.value && dati.value.variazione)
/** Cifre del mese precedente, per il confronto (null se in quel mese l'app non ha dati). */
const mp = computed(() => dati.value && dati.value.mese_prima)
const pv = computed(() => mp.value && mp.value.variazione)
const soloMese = (nome) => (nome || '').split(' ')[0]
const maiuscola = (s) => s ? s[0].toUpperCase() + s.slice(1) : s
/** Il giorno prima dell'inizio del mese: il valore iniziale è quello di fine giornata. */
const giornoPrima = computed(() => {
  if (!dati.value || !dati.value.dal) return ''
  const g = new Date(dati.value.dal + 'T12:00:00')
  g.setDate(g.getDate() - 1)
  return dataIt(g.toISOString().slice(0, 10))
})
const cat = computed(() => dati.value && dati.value.conti && dati.value.conti.categorie)
/** Mesi di autonomia (assente con il server di prima: la carta non compare). */
const au = computed(() => dati.value && dati.value.autonomia)
/** Obiettivo del fondo di emergenza (au.obiettivo: null se non scritto, assente con il server di prima). */
const ob = computed(() => au.value && au.value.obiettivo)
const conObiettivo = computed(() => !!au.value && 'obiettivo' in au.value)
const scriviObiettivo = ref(false)
const mesiObiettivo = ref('')
const salvandoObiettivo = ref(false)
const campoObiettivo = ref(null)
function apriObiettivo() {
  mesiObiettivo.value = ob.value ? String(ob.value.mesi).replace('.', ',') : '6'
  scriviObiettivo.value = true
  nextTick(() => { if (campoObiettivo.value) { campoObiettivo.value.focus(); campoObiettivo.value.select() } })
}
async function salvaObiettivo(togli = false) {
  salvandoObiettivo.value = true
  try {
    await api('POST', '/v2/autonomia/obiettivo', { mesi: togli ? '' : mesiObiettivo.value })
    scriviObiettivo.value = false
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvandoObiettivo.value = false
  }
}
const movimenti = computed(() => {
  const m = (dati.value && dati.value.conti.movimenti) || []
  return tuttiMovimenti.value ? m : m.slice(0, 8)
})

function stampa() {
  document.body.classList.add('stampa-resoconto')
  const togli = () => { document.body.classList.remove('stampa-resoconto'); window.removeEventListener('afterprint', togli) }
  window.addEventListener('afterprint', togli)
  window.print()
}
</script>

<template>
  <div v-if="vecchio" class="carta vuoto"><p>Riavvia l'app (chiudi la finestra nera e riapri <strong>avvia.bat</strong>) per vedere il resoconto.</p></div>
  <div v-else-if="dati" class="v2-resoconto">
    <Carta :titolo="'Resoconto di ' + dati.nome">
      <template #azioni>
        <Pulsante piccolo :disabled="!piuVecchio" @click="mese = piuVecchio" aria-label="Mese prima">‹</Pulsante>
        <Pulsante piccolo :disabled="!piuNuovo" @click="mese = piuNuovo" aria-label="Mese dopo">›</Pulsante>
        <Pulsante piccolo @click="stampa">Stampa</Pulsante>
        <Aiuto>Il resoconto si ricalcola ogni volta dai dati: se correggi un movimento o un prezzo, cambia anche il resoconto. Vale per il perimetro scelto in alto ({{ dati.perimetro }}).</Aiuto>
      </template>
      <p v-if="dati.in_corso" class="avviso piccolo">Mese in corso: i numeri arrivano fino a oggi ({{ dataIt(dati.al) }}) e cambieranno.</p>
      <p v-if="dati.dati_dal" class="tenue piccolo">I dati dell'app partono dal {{ dataIt(dati.dati_dal) }}: questo mese è contato da lì.</p>
      <p v-if="dati.senza_dati" class="tenue">In questo mese l'app non ha ancora dati.</p>
      <template v-else>
        <div class="v2-resoconto-cifre">
          <div><div class="tenue piccolo">{{ dati.dati_dal ? 'Patrimonio di partenza' : 'Patrimonio al ' + giornoPrima }}</div><div class="v2-resoconto-grande">{{ euro(v.iniziale, 0) }}</div></div>
          <div><div class="tenue piccolo">Patrimonio al {{ dataIt(dati.al) }}</div><div class="v2-resoconto-grande">{{ euro(v.finale, 0) }}</div></div>
          <div><div class="tenue piccolo">Differenza</div><div class="v2-resoconto-grande" :class="segno(v.differenza)">{{ euroSegno(v.differenza) }}</div></div>
        </div>
        <table class="v2-tabella v2-resoconto-scomposta">
          <caption class="tenue piccolo">Da dove viene la differenza<template v-if="pv">, confrontata con {{ mp.nome }}</template></caption>
          <thead v-if="pv"><tr><th></th><th class="num">{{ soloMese(dati.nome) }}</th><th class="num">{{ soloMese(mp.nome) }}</th></tr></thead>
          <tbody>
            <tr v-if="pv"><td>Differenza del patrimonio</td><td class="num" :class="segno(v.differenza)">{{ euroSegno(v.differenza) }}</td><td class="num" :class="segno(pv.differenza)">{{ euroSegno(pv.differenza) }}</td></tr>
            <tr><td>Soldi versati meno soldi tolti</td><td class="num">{{ euroSegno(v.versati) }}</td><td v-if="pv" class="num">{{ euroSegno(pv.versati) }}</td></tr>
            <tr><td>Guadagno o perdita del mercato</td><td class="num" :class="segno(v.mercato)">{{ euroSegno(v.mercato) }}</td><td v-if="pv" class="num" :class="segno(pv.mercato)">{{ euroSegno(pv.mercato) }}</td></tr>
            <tr class="tenue"><td>· di cui prezzi</td><td class="num">{{ euroSegno(v.prezzi) }}</td><td v-if="pv" class="num">{{ euroSegno(pv.prezzi) }}</td></tr>
            <tr class="tenue"><td>· di cui interessi, dividendi e cedole</td><td class="num">{{ euroSegno(v.redditi) }}</td><td v-if="pv" class="num">{{ euroSegno(pv.redditi) }}</td></tr>
            <tr v-if="v.imposte || (pv && pv.imposte)" class="tenue"><td>· di cui imposte pagate</td><td class="num">{{ euroSegno(-v.imposte) }}</td><td v-if="pv" class="num">{{ euroSegno(-pv.imposte) }}</td></tr>
          </tbody>
        </table>
        <p v-if="mp && mp.parziale" class="tenue piccolo">{{ maiuscola(mp.nome) }} è parziale: i dati dell'app partono a metà mese.</p>
      </template>
    </Carta>

    <template v-if="!dati.senza_dati">
      <div class="v2-griglia-2">
        <Carta titolo="Rendimento del mese">
          <template #azioni><Aiuto>Rendimento ponderato per il tempo (TWRR): misura come sono andati gli investimenti, senza farsi ingannare da quando hai versato. Il riferimento è il portafoglio con i tuoi obiettivi del ribilanciamento, comprato con gli stessi soldi negli stessi giorni (solo la parte investita, senza la liquidità).</Aiuto></template>
          <div class="v2-resoconto-grande" :class="segno(dati.rendimento.twrr)">{{ dati.rendimento.twrr == null ? '—' : pct(dati.rendimento.twrr) }}</div>
          <p v-if="dati.rendimento.stato === 'stimato'" class="tenue piccolo">Stimato: alcuni giorni hanno prezzi ricostruiti.</p>
          <p v-if="dati.rendimento.confronto" class="piccolo">
            Rispetto al riferimento: <strong :class="segno(dati.rendimento.confronto.differenza)">{{ euroSegno(dati.rendimento.confronto.differenza) }}</strong>
            ({{ pct(dati.rendimento.confronto.differenza_pct) }}) a fine mese sulla parte investita.
          </p>
          <p v-else class="tenue piccolo">Senza obiettivi nel ribilanciamento non c'è un riferimento da confrontare.</p>
          <p v-if="mp" class="piccolo">{{ maiuscola(mp.nome) }}: <strong :class="segno(mp.twrr)">{{ mp.twrr == null ? '—' : pct(mp.twrr) }}</strong></p>
        </Carta>
        <Carta titolo="Acquisti e vendite" piegabile chiave="resoconto-operazioni">
          <p v-if="!dati.operazioni.elenco.length" class="tenue">Nessun acquisto o vendita nel mese.</p>
          <template v-else>
            <p>Acquisti {{ euro(dati.operazioni.acquisti) }}<template v-if="dati.operazioni.vendite"> · vendite {{ euro(dati.operazioni.vendite) }}</template></p>
            <ul class="v2-resoconto-lista piccolo">
              <li v-for="(o, i) in dati.operazioni.elenco" :key="i">{{ dataIt(o.data) }} · {{ o.tipo === 'acquisto' ? 'Comprato' : 'Venduto' }} {{ num(o.quantita, 6) }} {{ o.nome }} · {{ euro(o.importo) }}</li>
            </ul>
          </template>
          <p v-if="dati.operazioni.pac" class="piccolo">
            PAC: <strong>{{ dati.operazioni.pac.fatto ? 'eseguito' : 'mancano ' + euro(dati.operazioni.pac.mancante) }}</strong>&nbsp;<span class="tenue">(PAC salvato oggi: {{ euro(dati.operazioni.pac.importo, 0) }} al mese)</span>
          </p>
          <p v-if="mp" class="tenue piccolo">{{ maiuscola(mp.nome) }}: acquisti {{ euro(mp.acquisti) }}<template v-if="mp.vendite"> · vendite {{ euro(mp.vendite) }}</template></p>
        </Carta>
      </div>

      <Carta v-if="dati.conti.categorie" titolo="Spese e risparmio" piegabile chiave="resoconto-spese">
        <template #azioni><Aiuto>Entrate: le entrate dei conti (stipendio e altre), più interessi, dividendi e cedole. Spese: le uscite, più imposte e commissioni. Le entrate e le uscite si sommano per categoria col loro segno, così un rimborso riduce la spesa della sua categoria. Risparmio = entrate meno spese; la percentuale è sulle entrate. Non contano gli acquisti e le vendite di titoli, i giroconti fra conti e le rettifiche di saldo. Le categorie si danno in Movimenti, a mano o con le regole.</Aiuto></template>
        <div class="v2-resoconto-cifre">
          <div><div class="tenue piccolo">Entrate</div><div class="v2-resoconto-grande su">{{ euroSegno(cat.entrate) }}</div></div>
          <div><div class="tenue piccolo">Spese</div><div class="v2-resoconto-grande">{{ euroSegno(cat.spese) }}</div></div>
          <div><div class="tenue piccolo">Risparmio<template v-if="cat.risparmio_pct != null"> ({{ num(cat.risparmio_pct, 1) }}% delle entrate)</template></div><div class="v2-resoconto-grande" :class="segno(cat.risparmio)">{{ euroSegno(cat.risparmio) }}</div></div>
        </div>
        <div class="v2-griglia-2">
          <div>
            <p v-if="!cat.per_spesa.length" class="tenue">Nessuna spesa nel mese.</p>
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
        <p v-if="cat.trasferimenti" class="tenue piccolo">Trasferimenti con conti fuori dal perimetro, non contati né come entrate né come spese: {{ euroSegno(cat.trasferimenti) }}.</p>
      </Carta>

      <Carta v-if="au" titolo="Mesi di autonomia" piegabile chiave="resoconto-autonomia">
        <template #azioni><Aiuto>Per quanti mesi la liquidità dei conti del perimetro coprirebbe le tue spese, senza vendere titoli: liquidità diviso spesa media al mese. La spesa media è quella degli ultimi {{ au.quanti }} mesi chiusi che l'app ha per intero (un mese a metà abbasserebbe la media); per il mese in corso si guardano i mesi prima. Contano le uscite, anche quelle senza categoria, meno i rimborsi; non contano imposte e commissioni (riguardano gli investimenti), gli acquisti di titoli e i giroconti. L'obiettivo (fondo di emergenza) è quanti mesi di spese vuoi avere in liquidità: l'app lo traduce in euro con la stessa spesa media e dice quanto manca o quanto c'è in più. È solo una misura: non sposta soldi e non dà consigli. Vale per tutti i perimetri.</Aiuto></template>
        <div class="v2-resoconto-cifre">
          <div><div class="tenue piccolo">Mesi di autonomia</div><div class="v2-resoconto-grande">{{ au.mesi == null ? '—' : num(au.mesi, 1) }}</div></div>
          <div><div class="tenue piccolo">Liquidità al {{ dataIt(dati.al) }}</div><div class="v2-resoconto-grande">{{ euro(au.liquidita, 0) }}</div></div>
          <div><div class="tenue piccolo">Spesa media al mese</div><div class="v2-resoconto-grande">{{ euro(au.spesa_media, 0) }}</div></div>
        </div>
        <p v-if="au.mesi == null" class="tenue piccolo">Nei mesi guardati non ci sono spese: non si può calcolare.</p>
        <p class="tenue piccolo">Media su {{ au.mesi_usati.length === 1 ? au.mesi_usati[0] : au.mesi_usati.length + ' mesi (' + au.mesi_usati.join(', ') + ')' }}<template v-if="au.mesi_usati.length < au.quanti">: l'app non ha ancora {{ au.quanti }} mesi interi di dati, la cifra diventerà più solida</template>.</p>
        <div v-if="conObiettivo" class="v2-obiettivo">
          <template v-if="ob && ob.importo != null">
            <div class="v2-barra-testa"><span>Obiettivo: <strong>{{ num(ob.mesi, 1) }} mesi</strong> di spese, cioè {{ euro(ob.importo, 0) }}</span><span><strong>{{ num(Math.min(ob.pct, 999), 0) }} %</strong></span></div>
            <div class="barra-limite"><span :style="{ width: Math.min(100, Math.max(0, ob.pct)) + '%' }"></span></div>
            <p class="piccolo">{{ ob.raggiunto ? 'Obiettivo raggiunto: la liquidità lo supera di ' : 'Per arrivarci mancano ' }}<strong>{{ euro(Math.abs(ob.differenza), 0) }}</strong>.</p>
          </template>
          <p v-else-if="ob" class="piccolo">Obiettivo: <strong>{{ num(ob.mesi, 1) }} mesi</strong> di spese. Senza spese nei mesi guardati non si può tradurre in euro.</p>
          <div v-if="scriviObiettivo" class="v2-azioni">
            <label class="piccolo">Mesi da tenere da parte <input ref="campoObiettivo" v-model="mesiObiettivo" type="text" inputmode="decimal" maxlength="5" class="v2-obiettivo-campo" @keydown.enter.prevent="salvaObiettivo()"></label>
            <Pulsante piccolo primario :disabled="salvandoObiettivo" @click="salvaObiettivo()">Salva</Pulsante>
            <Pulsante v-if="ob" piccolo :disabled="salvandoObiettivo" @click="salvaObiettivo(true)">Togli l'obiettivo</Pulsante>
            <Pulsante piccolo :disabled="salvandoObiettivo" @click="scriviObiettivo = false">Annulla</Pulsante>
          </div>
          <Pulsante v-else piccolo @click="apriObiettivo">{{ ob ? "Cambia l'obiettivo" : "Scrivi un obiettivo" }}</Pulsante>
        </div>
        <p v-if="au.senza_categoria > 0" class="tenue piccolo">Di cui senza categoria: {{ euro(au.senza_categoria, 0) }} al mese (bonifici, pagamenti a persone...). Se qualcuna non è una spesa vera, i mesi sono di più.</p>
      </Carta>

      <div class="v2-griglia-2">
        <Carta titolo="Entrate e uscite dei conti" piegabile chiave="resoconto-conti">
          <template #azioni><Aiuto>I movimenti delle casse del perimetro, senza gli acquisti e le vendite (sono a fianco) e senza i giroconti fra due conti del perimetro. Le rettifiche (allineamenti al saldo della banca) sono contate a parte.</Aiuto></template>
          <p>Entrate <strong class="su">{{ euroSegno(dati.conti.entrate) }}</strong> · uscite <strong class="giu">{{ euroSegno(dati.conti.uscite) }}</strong></p>
          <p v-if="mp" class="tenue piccolo">{{ maiuscola(mp.nome) }}: entrate {{ euroSegno(mp.entrate) }} · uscite {{ euroSegno(mp.uscite) }}</p>
          <p v-if="dati.conti.rettifiche" class="tenue piccolo">Rettifiche di saldo: {{ euroSegno(dati.conti.rettifiche) }}</p>
          <table v-if="dati.conti.per_natura.length" class="v2-tabella">
            <tbody><tr v-for="n in dati.conti.per_natura" :key="n.natura"><td>{{ nomeNatura(n.natura) }}</td><td class="num">{{ euroSegno(n.importo) }}</td></tr></tbody>
          </table>
          <details v-if="dati.conti.movimenti.length" class="piccolo">
            <summary>Tutti i movimenti ({{ dati.conti.movimenti.length }})</summary>
            <ul class="v2-resoconto-lista">
              <li v-for="(m, i) in movimenti" :key="i">{{ dataIt(m.data) }} · {{ m.descrizione || nomeNatura(m.natura) }} <span class="tenue">({{ m.conto }})</span> · <span :class="segno(m.importo)">{{ euroSegno(m.importo) }}</span></li>
            </ul>
            <Pulsante v-if="!tuttiMovimenti && dati.conti.movimenti.length > 8" piccolo @click="tuttiMovimenti = true">Mostra tutti</Pulsante>
          </details>
        </Carta>
        <Carta titolo="Interessi dei conti" piegabile chiave="resoconto-interessi">
          <p v-if="!dati.interessi.length" class="tenue">Nessun conto del perimetro ha un tasso.</p>
          <table v-else class="v2-tabella">
            <thead><tr><th>Conto</th><th class="num">Attesi</th><th class="num">Incassati</th></tr></thead>
            <tbody>
              <tr v-for="r in dati.interessi" :key="r.conto">
                <td>{{ r.conto }}</td>
                <td class="num">{{ r.attesi == null ? '—' : euro(r.attesi) }}</td>
                <td class="num">{{ r.incassati == null ? (r.accredito ? 'in arrivo il ' + dataIt(r.accredito) : '—') : euro(r.incassati) }}</td>
              </tr>
            </tbody>
          </table>
          <p class="tenue piccolo">Attesi = calcolati dai saldi giorno per giorno e dal tasso, netti della ritenuta se il conto è segnato così.</p>
        </Carta>
      </div>

      <div class="v2-griglia-2">
        <Carta titolo="Strumenti del mese" piegabile chiave="resoconto-strumenti">
          <template #azioni><Aiuto>Guadagno o perdita in euro di ogni strumento nel mese (valore a fine mese meno valore a inizio mese, meno gli acquisti, più vendite e dividendi). La percentuale è quanto si è mosso il prezzo in euro, solo per gli strumenti che c'erano già a inizio mese.</Aiuto></template>
          <p v-if="!dati.strumenti.migliori.length && !dati.strumenti.peggiori.length" class="tenue">Nessuno strumento nel mese.</p>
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
        <Carta :titolo="'Asset class al ' + dataIt(dati.al)" piegabile chiave="resoconto-classi">
          <template #azioni><Aiuto>Peso di ogni asset class sulla parte investita (senza la liquidità dei conti) ai prezzi di quel giorno, con obiettivo e zona delle fasce del ribilanciamento di oggi.</Aiuto></template>
          <p v-if="!dati.fasce" class="tenue">Niente di investito a fine mese.</p>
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
      </div>

      <Carta v-if="dati.recente" :titolo="'Da qui al ' + dataIt(dati.fino_al)">
        <div class="v2-griglia-2">
          <div>
            <div class="tenue piccolo">Spese previste</div>
            <p>Da parte al {{ dataIt(dati.al) }}: <strong>{{ euro(dati.spese.da_parte) }}</strong></p>
            <ul v-if="dati.spese.in_arrivo.length" class="v2-resoconto-lista piccolo">
              <li v-for="(s, i) in dati.spese.in_arrivo" :key="i">{{ dataIt(s.data) }} · {{ s.nome }} · {{ euro(s.importo) }} <span class="tenue">({{ s.conto }})</span></li>
            </ul>
            <p v-else class="tenue piccolo">Nessuna spesa prevista entro questa data.</p>
          </div>
          <div>
            <div class="tenue piccolo">Da fare</div>
            <ul v-if="dati.da_fare.length" class="v2-resoconto-lista piccolo">
              <li v-for="(d, i) in dati.da_fare" :key="i">{{ dataIt(d.data) }} · {{ d.titolo }}<span v-if="d.ricorrente" class="tenue">&nbsp;(si ripete)</span></li>
            </ul>
            <p v-else class="tenue piccolo">Niente entro questa data.</p>
          </div>
        </div>
      </Carta>
      <p v-else class="tenue piccolo">Spese previste e «Da fare» compaiono solo nel resoconto dell'ultimo mese chiuso e in quello del mese in corso.</p>

      <p class="tenue piccolo">
        Affidabilità: {{ dati.affidabilita.giorni }} giorni,
        <template v-if="!dati.affidabilita.stimati && !dati.affidabilita.mancanti">tutti con prezzi veri.</template>
        <template v-else>{{ dati.affidabilita.stimati }} con prezzi stimati e {{ dati.affidabilita.mancanti }} con prezzi mancanti
          ({{ dati.affidabilita.strumenti.join(', ') }}).</template>
      </p>
    </template>
    <p v-if="errore" class="avviso">{{ errore }}</p>
  </div>
  <p v-else-if="errore" class="avviso">{{ errore }}</p>
</template>
