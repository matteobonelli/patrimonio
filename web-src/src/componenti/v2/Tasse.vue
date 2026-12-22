<!-- Scheda «Tasse» della Dashboard: guadagni e perdite realizzati per anno e per comparto, zainetto delle
     minusvalenze con le scadenze, bollo dell'anno stimato, costi dell'anno (GET /api/v2/fisco; la carta dei costi
     resta nascosta con un server di prima del 2/12/2026). È una stima di controllo: in regime
     amministrato la cifra vera la calcola il broker. Con un server di prima (senza la rotta) chiede di riavviare.
     Dal 2/12/2026 la carta «Dichiarazione dei redditi» (GET /api/v2/dichiarazione): tre voci da segnare, con le fonti;
     nascosta con un server di prima. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, euroSegno, dataIt, num } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'
import Pulsante from '../base/Pulsante.vue'

const dati = ref(null)
const errore = ref('')
const vecchio = ref(false)

async function carica() {
  const perimetro = app.v2.perimetro
  errore.value = ''
  try {
    const r = await api('GET', '/v2/fisco?perimetro=' + encodeURIComponent(perimetro))
    if (app.v2.perimetro === perimetro) { dati.value = r; vecchio.value = false }
  } catch (e) {
    if (e.stato === 404) vecchio.value = true
    else errore.value = e.message
  }
}
watch(() => app.v2.perimetro, carica, { immediate: true })

const dichiarazione = ref(null)
api('GET', '/v2/dichiarazione').then(r => { dichiarazione.value = r }).catch(() => { dichiarazione.value = null })
async function segnaDichiarazione(v, fatto = true) {
  try {
    dichiarazione.value = await api('POST', '/v2/dichiarazione/segna', { voce: v.id, fatto })
  } catch (e) {
    app.avvisa(e.message, 'errore')
  }
}

const piuComparti = computed(() => dati.value && dati.value.comparti.length > 1)
const zainetto = computed(() => (dati.value ? dati.value.comparti : [])
  .flatMap(c => c.zainetto.map(z => ({ ...z, comparto: c.nome }))))
const inScadenza = computed(() => zainetto.value.filter(z => z.scade_quest_anno).reduce((s, z) => s + z.residuo, 0))
const NOMI_GRUPPO = { diversi: 'Titoli ed ETF', cripto: 'Cripto' }
/* Perdite di partenza: nate prima dei dati dell'app (per esempio dal resoconto fiscale del broker). */
const nuova = ref({ comparto_id: '', anno: '', gruppo: 'diversi', importo: '', nota: '' })
const apertoPartenza = ref(false)
const salvando = ref(false)
const partenzaDisponibile = computed(() => dati.value && 'perdite_di_partenza' in dati.value)
async function aggiungiPerdita() {
  if (salvando.value) return
  salvando.value = true
  try {
    const corpo = { ...nuova.value, comparto_id: nuova.value.comparto_id || (dati.value.comparti_perimetro[0] || {}).id }
    await api('POST', '/v2/fisco/perdite', corpo)
    nuova.value = { ...nuova.value, anno: '', importo: '', nota: '' }
    app.avvisa('Perdita di partenza aggiunta allo zainetto.')
    await carica()
  } catch (e) {
    app.avvisa(e.message, 'errore')
  } finally {
    salvando.value = false
  }
}
function eliminaPerdita(x) {
  app.chiedi('Togliere la perdita di partenza?', `${x.anno} · ${euro(x.importo)}${x.comparto ? ' · ' + x.comparto : ''}. Non si può annullare.`, async () => {
    await api('DELETE', '/v2/fisco/perdite/' + x.id)
    app.avvisa('Perdita di partenza tolta.')
    await carica()
  })
}
const tono = (v) => v > 0 ? 'su' : v < 0 ? 'giu' : ''
</script>

<template>
  <div v-if="vecchio" class="carta vuoto"><p>Riavvia l'app (chiudi la finestra nera e riapri <strong>avvia.bat</strong>) per vedere le tasse.</p></div>
  <div v-else-if="errore" class="carta vuoto"><p role="alert">{{ errore }}</p></div>
  <div v-else-if="!dati" class="carta vuoto"><p role="status"><span class="rotella" aria-hidden="true"></span> Calcolo le tasse…</p></div>
  <template v-else>
    <Carta titolo="Guadagni e perdite realizzati">
      <template #azioni><Aiuto>Le vendite, anno per anno, a costo medio ponderato. I guadagni di ETF e fondi si tassano sempre
        (sono redditi di capitale). Quelli di azioni, ETC, certificati e obbligazioni si compensano con le perdite dello stesso anno
        e con lo zainetto dei 4 anni prima. Le cripto hanno uno zainetto a parte. Lo zainetto vale presso un solo broker, quindi
        il conto è fatto per comparto. È una stima di controllo: la cifra vera è quella che calcola e trattiene il broker.</Aiuto></template>
      <p v-if="!dati.comparti.length" class="tenue">Nessuna vendita in questo perimetro.</p>
      <div v-for="c in dati.comparti" :key="c.id">
        <h3 v-if="piuComparti" class="titoletto">{{ c.nome }}</h3>
        <div class="v2-tabella-scorre">
          <table class="v2-tabella">
            <thead><tr>
              <th>Anno</th><th class="num">ETF e fondi</th><th class="num">Azioni ed ETC</th>
              <th class="num">Cripto</th><th class="num">Perdite</th><th class="num">Zainetto usato</th>
              <th class="num">Imposta stimata</th><th class="num">Registrate</th>
            </tr></thead>
            <tbody>
              <tr v-for="a in c.anni" :key="a.anno">
                <td><strong>{{ a.anno }}</strong></td>
                <td class="num" :class="tono(a.plus_capitale)">{{ euroSegno(a.plus_capitale) }}</td>
                <td class="num" :class="tono(a.plus_diversi)">{{ euroSegno(a.plus_diversi) }}</td>
                <td class="num" :class="tono(a.plus_cripto)">{{ euroSegno(a.plus_cripto) }}</td>
                <td class="num" :class="tono(a.minus + a.minus_cripto)">{{ euroSegno(a.minus + a.minus_cripto) }}</td>
                <td class="num">{{ euro(a.zainetto_usato) }}</td>
                <td class="num"><strong>{{ euro(a.imposta_stimata) }}</strong></td>
                <td class="num tenue">{{ euro(a.imposte_registrate) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
      <p v-if="dati.comparti.length" class="tenue piccolo">Le prime tre colonne sono guadagni. «Registrate» sono le imposte scritte nelle vendite: se sono a zero ma il broker
        ha trattenuto qualcosa, confronta con il suo resoconto fiscale.</p>
    </Carta>
    <div class="v2-griglia-2">
      <Carta titolo="Zainetto delle minusvalenze">
        <template #azioni><Aiuto>Le perdite non ancora usate: si sottraggono ai guadagni di azioni, ETC e obbligazioni
          (non a quelli degli ETF) fino al 31 dicembre del quarto anno dopo quello della perdita. Si usano prima le più vecchie.</Aiuto></template>
        <p v-if="!zainetto.length" class="tenue">Nessuna perdita da recuperare.</p>
        <template v-else>
          <p v-if="inScadenza > 0.005" class="piccolo"><span class="pastiglia stato-stimato">Scade quest'anno</span>
            {{ euro(inScadenza) }} di perdite non usate scadono il 31/12.</p>
          <div class="v2-tabella-scorre">
            <table class="v2-tabella">
              <thead><tr><th v-if="piuComparti">Comparto</th><th>Anno</th><th>Tipo</th><th class="num">Perdita</th><th class="num">Usata</th><th class="num">Resta</th><th>Scade</th></tr></thead>
              <tbody>
                <tr v-for="z in zainetto" :key="z.comparto + z.anno + z.gruppo">
                  <td v-if="piuComparti">{{ z.comparto }}</td><td class="una-riga">{{ z.anno }}<span v-if="z.partenza" class="tenue"> · di partenza</span></td><td class="una-riga">{{ NOMI_GRUPPO[z.gruppo] }}</td>
                  <td class="num">{{ euro(z.importo) }}</td><td class="num">{{ euro(z.usato) }}</td>
                  <td class="num"><strong>{{ euro(z.residuo) }}</strong></td>
                  <td class="una-riga">{{ dataIt(z.scade) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
        <template v-if="partenzaDisponibile">
          <p class="tenue piccolo">Conta le vendite registrate nell'app e le perdite di partenza qui sotto.
            <button type="button" class="collegamento" :aria-expanded="apertoPartenza" @click="apertoPartenza = !apertoPartenza">
              {{ apertoPartenza ? 'Chiudi' : 'Perdite di partenza' + (dati.perdite_di_partenza.length ? ' (' + dati.perdite_di_partenza.length + ')' : '') }}</button></p>
          <div v-if="apertoPartenza">
            <p class="tenue piccolo">Le perdite nate prima dei dati dell'app: le trovi nel resoconto fiscale del broker («minusvalenze» o «zainetto fiscale»), con l'anno in cui sono nate.</p>
            <table v-if="dati.perdite_di_partenza.length" class="v2-tabella">
              <tbody>
                <tr v-for="x in dati.perdite_di_partenza" :key="x.id">
                  <td v-if="piuComparti">{{ x.comparto }}</td><td>{{ x.anno }}</td><td class="una-riga">{{ NOMI_GRUPPO[x.gruppo] }}</td>
                  <td class="num">{{ euro(x.importo) }}</td><td class="tenue">{{ x.nota }}</td>
                  <td class="num"><Pulsante piccolo pericolo @click="eliminaPerdita(x)" :aria-label="'Togli la perdita del ' + x.anno">Togli</Pulsante></td>
                </tr>
              </tbody>
            </table>
            <form @submit.prevent="aggiungiPerdita">
              <div class="due">
                <label v-if="dati.comparti_perimetro.length > 1" class="campo"><span>Comparto</span>
                  <select v-model="nuova.comparto_id"><option value="">Scegli…</option>
                    <option v-for="c in dati.comparti_perimetro" :key="c.id" :value="c.id">{{ c.nome }}</option></select></label>
                <label class="campo"><span>Anno della perdita</span><input type="text" inputmode="numeric" v-model="nuova.anno" placeholder="2024"></label>
                <label class="campo"><span>Tipo</span><select v-model="nuova.gruppo"><option value="diversi">Titoli ed ETF</option><option value="cripto">Cripto</option></select></label>
                <label class="campo"><span>Importo ancora da usare (€)</span><input type="text" inputmode="decimal" v-model="nuova.importo" placeholder="0,00"></label>
                <label class="campo"><span>Nota (facoltativa)</span><input type="text" v-model="nuova.nota" maxlength="200"></label>
              </div>
              <div class="piede"><Pulsante primario type="submit" :disabled="salvando || !dati.comparti_perimetro.length">Aggiungi</Pulsante></div>
            </form>
          </div>
        </template>
        <p v-else class="tenue piccolo">Solo le perdite registrate nell'app: quelle di prima, o di altri broker, non ci sono.</p>
      </Carta>
      <Carta :titolo="'Bollo ' + dati.bollo.anno + ' stimato'">
        <template #azioni><Aiuto>0,2% l'anno sul valore di titoli, fondi e cripto (qui sul valore di oggi: il broker usa quello a fine periodo).
          Conti correnti: 34,20 € se la giacenza media supera 5.000 € (la soglia vale sommando i conti presso la stessa banca).
          Conti deposito: 0,2% della giacenza.</Aiuto></template>
        <table class="v2-tabella">
          <tbody>
            <tr><td>Titoli, fondi e cripto <span class="tenue">(0,2% di {{ euro(dati.bollo.base_titoli, 0) }})</span></td><td class="num">{{ euro(dati.bollo.titoli) }}</td></tr>
            <tr v-for="c in dati.bollo.conti" :key="c.conto_id">
              <td>{{ c.nome }} <span class="tenue">(giacenza media {{ euro(c.giacenza_media, 0) }})</span></td>
              <td class="num">{{ euro(c.importo) }}</td>
            </tr>
            <tr><td><strong>Totale</strong></td><td class="num"><strong>{{ euro(dati.bollo.totale) }}</strong></td></tr>
          </tbody>
        </table>
      </Carta>
    </div>
    <Carta v-if="dati.costi" :titolo="'Costi ' + dati.costi.anno">
      <template #azioni><Aiuto>Quanto ti costa l'anno il patrimonio investito. Costi dei fondi: valore di oggi × costo annuo (TER)
        di ogni ETF ed ETC. Il TER non lo paghi a parte: è già tolto, un po' ogni giorno, dal prezzo del fondo; la cifra serve
        a capire quanto pesa. Il bollo è la stima della carta qui sopra. Le commissioni sono quelle scritte nelle operazioni
        di quest'anno: sono un dato vero, non una stima. La percentuale è sul valore di titoli, fondi e cripto.</Aiuto></template>
      <table class="v2-tabella">
        <tbody>
          <tr v-for="f in dati.costi.fondi" :key="f.strumento_id">
            <td>{{ f.nome }} <span class="tenue">
              <template v-if="f.ter !== null">({{ num(f.ter, 2) }}% di {{ euro(f.valore, 0) }})</template>
              <template v-else>· TER non indicato</template></span></td>
            <td class="num">
              <template v-if="f.annuo !== null">{{ euro(f.annuo) }}</template>
              <Pulsante v-else piccolo @click="app.apriPosizione(f.strumento_id)" :aria-label="'Scrivi il TER di ' + f.nome">Scrivi il TER</Pulsante>
            </td>
          </tr>
          <tr><td>Bollo stimato</td><td class="num">{{ euro(dati.costi.bollo) }}</td></tr>
          <tr><td>Commissioni pagate <span class="tenue">({{ dati.costi.operazioni_con_commissioni === 1 ? '1 operazione' : dati.costi.operazioni_con_commissioni + ' operazioni' }})</span></td>
            <td class="num">{{ euro(dati.costi.commissioni) }}</td></tr>
          <tr><td><strong>Totale dell'anno</strong>
              <span class="tenue"> · {{ euro(dati.costi.al_mese) }} al mese<template v-if="dati.costi.percentuale !== null"> · {{ num(dati.costi.percentuale, 2) }}% dell'investito</template></span></td>
            <td class="num"><strong>{{ euro(dati.costi.totale) }}</strong></td></tr>
        </tbody>
      </table>
      <p v-if="dati.costi.ter_mancanti" class="tenue piccolo">
        {{ dati.costi.ter_mancanti === 1 ? 'Un fondo non ha' : dati.costi.ter_mancanti + ' fondi non hanno' }} il TER: il totale è più basso
        del vero. Lo trovi nella scheda ufficiale del fondo (KID); nella scheda della posizione si scrive con la matita.</p>
    </Carta>
    <Carta v-if="dichiarazione" :titolo="'Dichiarazione dei redditi ' + dichiarazione.anno">
      <template #azioni><Aiuto>Con un broker con IBAN italiano il broker fa da sostituto d'imposta (regime amministrato):
        calcola e trattiene le imposte, anche sulle cripto, e segnala i redditi all'Agenzia delle Entrate. Restano tre cose da controllare
        ogni anno. Da aprile a ottobre la lista compare anche in «Da fare». Regole verificate il 2/12/2026 su sito del broker e stampa
        fiscale, non sui testi di legge: non è una consulenza fiscale.</Aiuto></template>
      <ol class="v2-chiusura-voci">
        <li v-for="v in dichiarazione.voci" :key="v.id" :class="{ fatta: v.fatto }">
          <span class="v2-chiusura-segno" :class="v.fatto ? 'su' : 'tenue'" aria-hidden="true">{{ v.fatto ? '✓' : '○' }}</span>
          <div class="v2-dafare-testo"><span :class="{ tenue: v.fatto }">{{ v.titolo }}</span><span class="solo-lettori">{{ v.fatto ? ' (fatto)' : ' (da fare)' }}</span>
            <div class="tenue piccolo">{{ v.testo }}</div></div>
          <Pulsante v-if="!v.fatto" piccolo @click="segnaDichiarazione(v)" :aria-label="'Segna come fatta: ' + v.titolo">Fatto</Pulsante>
          <button v-else type="button" class="collegamento piccolo" @click="segnaDichiarazione(v, false)">annulla</button>
        </li>
      </ol>
      <p class="tenue piccolo">Fonti: quadro RW: <a href="https://infoprecompilata.agenziaentrate.gov.it/portale/quadro-rw" target="_blank" rel="noopener">Agenzia delle Entrate</a>;
        sul bisogno di compilarlo con un conto italiano le fonti non concordano.</p>
    </Carta>
  </template>
</template>
