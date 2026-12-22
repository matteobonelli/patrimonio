<!-- Finestre della contabilità per comparti: operazione (con comparto, rateo, imposte, trasferimenti), comparto,
     aggregazione, anagrafica dello strumento e prezzo manuale. Una sola finestra per file sarebbe più ordinato, ma
     queste sono piccole e condividono lo stato in app.modale (tipo che inizia per «v2»). -->
<script setup>
import { computed } from 'vue'
import { app } from '../../logica/app.js'
import { euro, num } from '../../logica/formati.js'
import { NOMI_OPERAZIONE, NOMI_USO } from '../../logica/contabilita.js'
import FinestraModulo from './FinestraModulo.vue'
import FinestraPac from './FinestraPac.vue'
import Segmenti from '../base/Segmenti.vue'

const m = computed(() => app.modale)
const f = computed(() => app.modale.f)
const s = computed(() => app.strumentoOperazioneV2)
const opzioniTipo = Object.entries(NOMI_OPERAZIONE).map(([valore, testo]) => ({ valore, testo }))
function alterna(elenco, id) {
  const i = elenco.indexOf(String(id))
  if (i >= 0) elenco.splice(i, 1); else elenco.push(String(id))
}
const totaleOperazione = computed(() => {
  const x = f.value
  const n = (v) => Number(String(v || '0').replace(/\./g, '').replace(',', '.')) || 0
  if (!x || !s.value || x.tipo === 'trasferimento') return null
  const lordo = n(x.quantita) * n(x.prezzo) * (s.value.fattore || 1) + n(x.rateo)
  const costi = n(x.commissioni) + n(x.imposte)
  return x.tipo === 'acquisto' ? lordo + costi : lordo - costi
})
</script>

<template>
  <!-- operazione -->
  <FinestraModulo v-if="m.tipo === 'v2operazione'" :titolo="m.id ? 'Modifica operazione' : 'Nuova operazione'" @invia="app.salvaOperazioneV2()">
    <Segmenti larghi etichetta="Tipo di operazione" :opzioni="opzioniTipo" v-model="f.tipo" />
    <label class="campo"><span>Strumento</span>
      <select v-model="f.strumento_id" required :disabled="!!m.id" @change="f.valuta = s ? (f.valuta === 'EUR' ? 'EUR' : s.valuta) : 'EUR'">
        <option value="">Scegli…</option><template v-for="x in app.strumentiV2" :key="x.id"><option :value="String(x.id)">{{ x.nome }}{{ x.isin ? ' · ' + x.isin : '' }}</option></template>
      </select></label>
    <div class="due">
      <label class="campo"><span>{{ f.tipo === 'trasferimento' ? 'Dal comparto' : 'Comparto' }}</span>
        <select v-model="f.comparto_id" required><template v-for="c in app.compartiV2" :key="c.id"><option :value="String(c.id)">{{ c.nome }}</option></template></select></label>
      <label v-if="f.tipo === 'trasferimento'" class="campo"><span>Al comparto</span>
        <select v-model="f.comparto_dest_id" required><option value="">Scegli…</option><template v-for="c in app.compartiV2.filter(c => String(c.id) !== f.comparto_id)" :key="c.id"><option :value="String(c.id)">{{ c.nome }}</option></template></select></label>
      <label v-else class="campo"><span>Data</span><input type="date" v-model="f.data" :max="app.dati.oggi" required @change="app.rateoV2()"></label>
    </div>
    <div class="due">
      <label v-if="f.tipo === 'trasferimento'" class="campo"><span>Data</span><input type="date" v-model="f.data" :max="app.dati.oggi" required></label>
      <label class="campo"><span>{{ s && s.quotazione === 'percentuale' ? 'Valore nominale' : 'Quantità' }}</span><input type="text" inputmode="decimal" v-model="f.quantita" required @blur="app.rateoV2()"></label>
      <label v-if="f.tipo !== 'trasferimento'" class="campo"><span>Prezzo{{ s && s.quotazione === 'percentuale' ? ' (corso secco, %)' : '' }} in {{ f.valuta }}</span><input type="text" inputmode="decimal" v-model="f.prezzo" required></label>
    </div>
    <template v-if="f.tipo !== 'trasferimento'">
      <div class="due">
        <label class="campo"><span>Commissioni</span><input type="text" inputmode="decimal" v-model="f.commissioni" placeholder="0,00"></label>
        <label class="campo"><span>Imposte (negative se accredito)</span><input type="text" inputmode="decimal" v-model="f.imposte" placeholder="0,00"></label>
      </div>
      <div class="due">
        <label class="campo"><span>Rateo</span><input type="text" inputmode="decimal" v-model="f.rateo" :placeholder="s && s.cedola_pct ? 'calcolato se vuoto' : '0,00'"></label>
        <label v-if="s && s.valuta !== 'EUR'" class="campo"><span>Valuta pagata</span>
          <select v-model="f.valuta"><option :value="s.valuta">{{ s.valuta }}</option><option value="EUR">EUR</option></select></label>
      </div>
      <label v-if="s && s.valuta !== 'EUR'" class="campo"><span>Cambio {{ s.valuta }} per 1 € (vuoto = BCE del giorno)</span><input type="text" inputmode="decimal" v-model="f.cambio"></label>
      <div v-if="m.rateoAuto" class="nota-modulo">{{ m.rateoAuto }}</div>
      <label class="campo"><span>Regola sulla cassa</span>
        <select v-model="f.conto">
          <option v-if="m.id" value="conserva">Lascia com'è</option>
          <option value="">Nessuna cassa (non muove liquidità)</option>
          <template v-for="k in app.casseV2" :key="k.id"><option :value="String(k.id)">{{ k.nome }} · {{ euro(k.saldo) }}</option></template>
        </select></label>
      <div v-if="totaleOperazione != null" class="nota-modulo">
        {{ f.tipo === 'acquisto' ? 'Addebito' : 'Accredito' }} di circa {{ euro(totaleOperazione) }} {{ f.valuta === 'EUR' ? '' : '(in ' + f.valuta + ')' }}:
        {{ f.tipo === 'acquisto' ? 'controvalore + rateo + commissioni + imposte' : 'controvalore + rateo − commissioni − imposte' }}.
      </div>
    </template>
    <div v-else class="nota-modulo">Il trasferimento sposta le quote con il loro costo di carico e non muove liquidità.</div>
  </FinestraModulo>

  <!-- comparto -->
  <FinestraModulo v-else-if="m.tipo === 'v2comparto'" :titolo="m.id ? 'Modifica comparto' : 'Nuovo comparto'" @invia="app.salvaCompartoV2()">
    <label class="campo"><span>Nome</span><input type="text" v-model="f.nome" maxlength="80" required></label>
    <label class="campo"><span>Descrizione (facoltativa)</span><input type="text" v-model="f.descrizione" maxlength="300"></label>
    <label class="campo"><span>Cassa di regolamento (acquisti e vendite)</span>
      <select v-model="f.cassa_id"><option value="">Nessuna</option><template v-for="k in app.casseV2" :key="k.id"><option :value="String(k.id)">{{ k.nome }} ({{ NOMI_USO[k.uso].toLowerCase() }})</option></template></select></label>
    <fieldset class="v2-spunte"><legend>Altre casse del comparto</legend>
      <label v-for="k in app.casseV2" :key="k.id" class="interruttore"><input type="checkbox" :checked="f.casse.includes(String(k.id)) || f.cassa_id === String(k.id)" :disabled="f.cassa_id === String(k.id)" @change="alterna(f.casse, k.id)"><span>{{ k.nome }}</span></label>
    </fieldset>
  </FinestraModulo>

  <!-- aggregazione -->
  <FinestraModulo v-else-if="m.tipo === 'v2aggregazione'" :titolo="m.id ? 'Modifica aggregazione' : 'Nuova aggregazione'" @invia="app.salvaAggregazioneV2()">
    <label class="campo"><span>Nome</span><input type="text" v-model="f.nome" maxlength="80" required></label>
    <fieldset class="v2-spunte"><legend>Comparti</legend>
      <label v-for="c in app.compartiV2" :key="c.id" class="interruttore"><input type="checkbox" :checked="f.comparti.includes(String(c.id))" @change="alterna(f.comparti, c.id)"><span>{{ c.nome }}</span></label>
    </fieldset>
    <fieldset class="v2-spunte"><legend>Casse</legend>
      <label v-for="k in app.casseV2" :key="k.id" class="interruttore"><input type="checkbox" :checked="f.casse.includes(String(k.id))" @change="alterna(f.casse, k.id)"><span>{{ k.nome }}</span></label>
    </fieldset>
    <label class="campo"><span>Riserva di liquidità per il ribilanciamento (%)</span><input type="text" inputmode="decimal" v-model="f.riserva_pct"></label>
  </FinestraModulo>

  <!-- strumento -->
  <FinestraModulo v-else-if="m.tipo === 'v2strumento'" titolo="Anagrafica dello strumento" :sottotitolo="m.s.nome" @invia="app.salvaStrumentoV2()">
    <label class="campo"><span>Nome</span><input type="text" v-model="f.nome" maxlength="120" required></label>
    <div class="due">
      <label class="campo"><span>ISIN</span><input type="text" v-model="f.isin" maxlength="12"></label>
      <label class="campo"><span>Ticker</span><input type="text" v-model="f.sigla" maxlength="20"></label>
    </div>
    <div class="due">
      <label class="campo"><span>Mercato</span><input type="text" v-model="f.borsa" maxlength="60" placeholder="es. Xetra"></label>
      <label class="campo"><span>Moltiplicatore del prezzo</span><input type="text" inputmode="decimal" v-model="f.moltiplicatore" :placeholder="m.s.quotazione === 'percentuale' ? '0,01 (in % del nominale)' : '1'"></label>
    </div>
    <label class="campo"><span>Lotto minimo negoziabile (vuoto = frazionabile)</span><input type="text" inputmode="decimal" v-model="f.lotto" placeholder="es. 1"></label>
    <fieldset class="v2-spunte"><legend>Composizione per asset class (totale {{ num(app.sommaClassiV2, 2) }} %)</legend>
      <div class="v2-classi-modulo">
        <label v-for="c in app.v2.struttura.asset_class" :key="c.id" class="campo compatto"><span><span class="campione" :style="{ background: 'var(--classe-' + c.id + ')' }"></span>{{ c.nome }} %</span><input type="text" inputmode="decimal" v-model="f.classi[c.id]" placeholder="0"></label>
      </div>
    </fieldset>
    <fieldset v-if="m.s.classe === 'obbligazione'" class="v2-spunte"><legend>Obbligazione (per il rateo)</legend>
      <div class="due">
        <label class="campo"><span>Cedola annua lorda (%)</span><input type="text" inputmode="decimal" v-model="f.cedola_pct"></label>
        <label class="campo"><span>Scadenza</span><input type="date" v-model="f.scadenza"></label>
      </div>
      <div class="due">
        <label class="campo"><span>Cedole all'anno</span><select v-model="f.frequenza"><option value="">—</option><option value="1">1 (annuale)</option><option value="2">2 (semestrale)</option><option value="4">4 (trimestrale)</option><option value="12">12 (mensile)</option></select></label>
        <label class="campo"><span>Convenzione dei giorni</span><select v-model="f.convenzione"><option value="">—</option><template v-for="c in app.v2.struttura.convenzioni" :key="c"><option :value="c">{{ c }}</option></template></select></label>
      </div>
      <div class="nota-modulo">Calcolo automatico per obbligazioni in euro a tasso fisso con periodi cedolari regolari. Negli altri casi scrivi il rateo in ogni operazione.</div>
    </fieldset>
  </FinestraModulo>

  <!-- prezzo manuale -->
  <FinestraModulo v-else-if="m.tipo === 'v2prezzo'" titolo="Prezzo manuale" :sottotitolo="m.nome" @invia="app.salvaPrezzoV2()">
    <div class="due">
      <label class="campo"><span>Prezzo</span><input type="text" inputmode="decimal" v-model="f.prezzo" required></label>
      <label class="campo"><span>Data</span><input type="date" v-model="f.data" :max="app.dati.oggi" required></label>
    </div>
  </FinestraModulo>

  <!-- «Registra il PAC»: gli acquisti del mese tutti insieme -->
  <FinestraPac v-else-if="m.tipo === 'v2pac'" />
</template>
