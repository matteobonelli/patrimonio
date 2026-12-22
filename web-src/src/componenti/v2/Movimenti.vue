<!-- Movimenti: registro unico di operazioni, movimenti di cassa e dividendi del perimetro, con filtri e ricerca. -->
<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { app } from '../../logica/app.js'
import { euro, euroSegno, num, dataIt, quantita } from '../../logica/formati.js'
import { NOMI_NATURA } from '../../logica/contabilita.js'
import Carta from '../base/Carta.vue'
import Pulsante from '../base/Pulsante.vue'
import Icona from '../base/Icona.vue'
import SceltaPerimetro from './SceltaPerimetro.vue'
import Riavvia from './Riavvia.vue'
import CategorieRegole from './CategorieRegole.vue'

/** Solo entrate e uscite libere hanno una categoria (come sul server, app/contabilita/categorie.py). */
const conCategoria = (r) => ['entrata', 'uscita'].includes(r.tipo) && ['', 'versamento', 'prelievo'].includes(r.natura_salvata || '')
const nature = ['', 'versamento', 'prelievo', 'dividendo', 'cedola', 'interessi', 'commissione', 'imposta', 'rimborso']
/** Cassa su cui si regola un'operazione: quella del suo comparto. */
function cassaComparto(id) {
  const c = (app.compartiV2 || []).find(x => x.id === id)
  const k = c && c.cassa_id ? (app.casseV2 || []).find(x => x.id === c.cassa_id) : null
  return k ? k.nome : ''
}
/* Importi: le uscite sono normali spese, non perdite: testo normale con il segno meno; le entrate in verde. */

/** Menu «Altro»: si chiude con Esc (e il fuoco torna sul pulsante) o con un clic fuori. */
const menuAltro = ref(null)
function chiudiConEsc(e) {
  const m = menuAltro.value
  if (e.key === 'Escape' && m && m.open) { m.open = false; m.querySelector('summary').focus() }
}
function chiudiFuori(e) {
  const m = menuAltro.value
  if (m && m.open && !m.contains(e.target)) m.open = false
}
onMounted(() => { document.addEventListener('keydown', chiudiConEsc); document.addEventListener('click', chiudiFuori) })
onBeforeUnmount(() => { document.removeEventListener('keydown', chiudiConEsc); document.removeEventListener('click', chiudiFuori) })
</script>

<template>
  <div class="v2">
    <div class="v2-testa">
      <h1>Movimenti</h1>
      <SceltaPerimetro v-if="app.v2.attivo" />
    </div>
    <Riavvia v-if="app.v2.attivo === false" />
    <template v-else>
      <div class="v2-comandi">
      <div class="v2-filtri">
        <label class="campo compatto"><span>Cerca</span><input type="search" v-model="app.v2.filtri.testo" placeholder="Strumento, descrizione, ISIN…"></label>
        <label class="campo compatto"><span>Tipo</span>
          <select v-model="app.v2.filtri.genere"><option value="">Tutti</option><option value="operazione">Operazioni</option><option value="cassa">Movimenti di cassa</option><option value="dividendo">Dividendi fuori cassa</option></select></label>
        <label class="campo compatto"><span>Comparto</span>
          <select v-model="app.v2.filtri.comparto"><option value="">Tutti</option><template v-for="c in app.compartiV2" :key="c.id"><option :value="String(c.id)">{{ c.nome }}</option></template></select></label>
      </div>
      <div class="v2-azioni">
        <details ref="menuAltro" class="menu-altro giu">
          <summary class="pulsante">Altro</summary>
          <div class="menu-altro-voci" @click="$event.target.closest('details').open = false">
            <Pulsante piccolo @click="app.apriOperazioneV2(null, 'trasferimento')"><Icona nome="scambio" /> Trasferimento di titoli</Pulsante>
            <Pulsante piccolo @click="app.apriMovimento(null, 'entrata')"><Icona nome="conti" /> Movimento di cassa</Pulsante>
            <Pulsante piccolo @click="app.apriTrasferimento(null)"><Icona nome="scambio" /> Trasferimento tra casse</Pulsante>
            <Pulsante piccolo @click="app.apriNuova()"><Icona nome="grafico" /> Nuovo strumento</Pulsante>
            <Pulsante piccolo @click="app.vai('dati')"><Icona nome="carica" /> Importa estratto CSV</Pulsante>
          </div>
        </details>
        <Pulsante primario @click="app.apriOperazioneV2(null, 'acquisto')"><Icona nome="piu" /> Operazione</Pulsante>
      </div>
      </div>
      <Carta :titolo="app.movimentiV2.length + ' righe'">
        <div class="v2-tabella-scorre">
          <table class="v2-tabella tabella-movimenti">
            <thead><tr><th>Data</th><th>Tipo</th><th>Strumento / descrizione</th><th>Comparto</th><th>Cassa</th><th class="num">Quantità</th><th class="num">Prezzo</th><th class="num">Importo</th><th></th></tr></thead>
            <tbody>
              <template v-for="r in app.movimentiV2" :key="r.chiave">
                <tr class="cliccabile" @click="app.v2.aperta = app.v2.aperta === r.chiave ? null : r.chiave">
                  <td class="una-riga c-data">{{ dataIt(r.data) }}</td>
                  <td class="c-tipo"><span class="pastiglia" :class="'genere-' + r.genere">{{ app.descriviRigaV2(r) }}</span></td>
                  <td class="taglia c-desc" :title="r.strumento || r.descrizione"><button type="button" class="apri-riga" :aria-expanded="app.v2.aperta === r.chiave" :aria-label="'Dettaglio: ' + (r.strumento || r.descrizione || app.descriviRigaV2(r)) + ', ' + dataIt(r.data)" @click.stop="app.v2.aperta = app.v2.aperta === r.chiave ? null : r.chiave"><span aria-hidden="true"></span></button>{{ r.strumento || r.descrizione || '—' }}<span v-if="r.categoria" class="tenue"> · {{ r.categoria }}</span></td>
                  <td class="una-riga c-comparto">{{ r.comparto || '—' }}</td>
                  <td class="una-riga c-cassa"><template v-if="r.cassa">{{ r.cassa }}</template>
                    <template v-else-if="r.genere === 'operazione' && r.tipo !== 'trasferimento'"><template v-if="r.regolato">{{ cassaComparto(r.comparto_id) || '—' }}</template><span v-else class="pastiglia">non regolata</span></template>
                    <template v-else>—</template></td>
                  <td class="num c-qta">{{ r.quantita != null ? quantita(r.quantita) : '' }}</td>
                  <td class="num c-prezzo">{{ r.prezzo != null && r.tipo !== 'trasferimento' ? num(r.prezzo, 4) + ' ' + r.valuta : '' }}</td>
                  <td class="num c-importo" :class="{ su: r.importo > 0 }">{{ r.tipo === 'trasferimento' && r.genere === 'operazione' ? '' : euroSegno(r.importo) }}</td>
                  <td class="azioni-riga" @click.stop>
                    <template v-if="r.genere === 'operazione'">
                      <button class="icona-btn" title="Modifica" aria-label="Modifica" @click="app.apriOperazioneV2(r)"><Icona nome="matita" /></button>
                      <button class="icona-btn" title="Elimina" aria-label="Elimina" @click="app.eliminaOperazioneV2(r)"><Icona nome="cestino" /></button>
                    </template>
                  </td>
                </tr>
                <tr v-if="app.v2.aperta === r.chiave" class="dettaglio">
                  <td colspan="9">
                    <template v-if="r.genere === 'operazione'">
                      <span class="solo-tel">{{ r.comparto }}<template v-if="r.quantita != null"> · Quantità {{ quantita(r.quantita) }}</template><template v-if="r.prezzo != null && r.tipo !== 'trasferimento'"> a {{ num(r.prezzo, 4) }} {{ r.valuta }}</template> · </span>Controvalore {{ euro(r.controvalore) }} · Rateo {{ euro(r.rateo) }} · Commissioni {{ euro(r.commissioni) }} · Imposte {{ euro(r.imposte) }}
                      <template v-if="r.valuta !== 'EUR'"> · Cambio {{ num(r.cambio, 4) }}</template>
                      <template v-if="r.isin"> · {{ r.isin }}</template>
                      <template v-if="r.riferimento"> · da estratto</template>
                    </template>
                    <template v-else-if="r.genere === 'cassa'">
                      <div class="v2-classifica">
                        <label class="campo compatto"><span>Che cos'è</span>
                          <select :value="r.natura_salvata" @change="app.v2Natura(r, $event.target.value, r.comparto_id || '')">
                            <template v-for="n in nature" :key="n"><option :value="n">{{ n ? NOMI_NATURA[n] : 'Dedotto dal tipo (' + (NOMI_NATURA[r.natura] || r.tipo) + ')' }}</option></template>
                          </select></label>
                        <label class="campo compatto"><span>Attribuito al comparto</span>
                          <select :value="r.comparto_id || ''" @change="app.v2Natura(r, r.natura_salvata, $event.target.value ? Number($event.target.value) : '')">
                            <option value="">Nessuno</option><template v-for="c in app.compartiV2" :key="c.id"><option :value="c.id">{{ c.nome }}</option></template>
                          </select></label>
                        <label v-if="conCategoria(r)" class="campo compatto"><span>Categoria</span>
                          <input type="text" :value="r.categoria" maxlength="60" list="elenco-categorie-v2" placeholder="Nessuna"
                                 @change="app.v2Categoria(r, $event.target.value)"></label>
                        <span class="tenue">Per il perimetro: {{ r.flusso ? 'flusso di capitale ' + euroSegno(r.flusso) : 'movimento interno (non è un apporto)' }}</span>
                      </div>
                    </template>
                    <template v-else>Dividendo registrato senza movimento di cassa: esce dal perimetro come incasso.</template>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
          <p v-if="!app.movimentiV2.length" class="tenue">Nessun movimento con questi filtri.</p>
        </div>
      </Carta>
      <CategorieRegole />
    </template>
  </div>
</template>
