<!-- Quotazioni: ultimo prezzo e sua provenienza, ultima chiusura, copertura storica nei periodi di detenzione. -->
<script setup>
import { app } from '../../logica/app.js'
import { num, dataIt, dataOra } from '../../logica/formati.js'
import { NOMI_STATO } from '../../logica/contabilita.js'
import Carta from '../base/Carta.vue'
import Pulsante from '../base/Pulsante.vue'
import Riavvia from './Riavvia.vue'

const COPERTURA = { completa: 'Completa', parziale: 'Parziale', manuale: 'Prezzi manuali' }
</script>

<template>
  <div class="v2">
    <div class="v2-testa"><h1>Quotazioni</h1>
      <Pulsante v-if="app.v2.attivo" @click="app.aggiornaOra()">Aggiorna i prezzi adesso</Pulsante></div>
    <Riavvia v-if="app.v2.attivo === false" />
    <Carta v-else-if="app.v2.quotazioni" titolo="Strumenti e prezzi">
      <div class="v2-tabella-scorre">
        <table class="v2-tabella">
          <thead><tr><th>Strumento</th><th>Fonte</th><th class="num">Ultimo prezzo</th><th>Stato</th><th>Provenienza</th><th class="num">Ultima chiusura</th><th>Storico</th><th>Copertura</th><th></th></tr></thead>
          <tbody>
            <tr v-for="r in app.v2.quotazioni.righe.filter(x => x.detenuto || x.prezzo != null)" :key="r.strumento_id">
              <td><strong>{{ r.nome }}</strong> <span class="tenue piccolo">{{ r.ticker }}</span><span v-if="!r.detenuto" class="pastiglia">non posseduto</span></td>
              <td>{{ r.fonte_configurata }}</td>
              <td class="num">{{ r.prezzo != null ? num(r.prezzo, 4) + ' ' + r.valuta : '—' }}</td>
              <td><span class="pastiglia" :class="'stato-' + r.stato">{{ NOMI_STATO[r.stato] }}</span><span v-if="r.errore" class="giu piccolo" :title="r.errore"> errore fonte</span></td>
              <td class="tenue piccolo">{{ r.provenienza || '—' }}<template v-if="r.ora_quotazione"> · {{ dataOra(r.ora_quotazione) }}</template></td>
              <td class="num">{{ r.ultima_chiusura != null ? num(r.ultima_chiusura, 4) : '—' }}<div class="tenue piccolo" v-if="r.ultima_data_chiusura">{{ dataIt(r.ultima_data_chiusura) }}</div></td>
              <td class="tenue piccolo">{{ r.chiusure }} chiusure<template v-if="r.prima_chiusura"> dal {{ dataIt(r.prima_chiusura) }}</template><template v-if="r.prezzi_manuali"> · {{ r.prezzi_manuali }} manuali</template></td>
              <td><span v-if="r.copertura" class="pastiglia" :class="r.copertura === 'completa' ? 'stato-disponibile' : 'stato-stimato'">{{ COPERTURA[r.copertura] }}</span><div class="tenue piccolo" v-if="r.primo_possesso">posseduto dal {{ dataIt(r.primo_possesso) }}</div></td>
              <td><button v-if="r.fonte_configurata === 'manuale'" class="pulsante piccolo" @click="app.apriPrezzoV2(r)">Prezzo</button></td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="tenue piccolo">Ultimi prezzi ogni pochi minuti a mercato aperto; lo storico delle chiusure si completa da solo all'avvio dell'app, con limiti alle richieste verso le fonti e nuovi tentativi in caso di errore. Una quotazione stimata viene da una chiusura vecchia, da un prezzo manuale non recente o dal prezzo dell'ultima operazione.</p>
    </Carta>
    <div v-else class="carta vuoto"><p role="status"><span class="rotella" aria-hidden="true"></span> Carico le quotazioni…</p></div>
  </div>
</template>
