<!-- Comparti, casse e aggregazioni: la struttura patrimoniale. -->
<script setup>
import { app } from '../../logica/app.js'
import { euro, num } from '../../logica/formati.js'
import { NOMI_USO } from '../../logica/contabilita.js'
import Carta from '../base/Carta.vue'
import Pulsante from '../base/Pulsante.vue'
import Icona from '../base/Icona.vue'
import Riavvia from './Riavvia.vue'
</script>

<template>
  <div class="v2">
    <div class="v2-testa"><h1>Comparti</h1></div>
    <Riavvia v-if="app.v2.attivo === false" />
    <template v-else>
      <Carta titolo="Comparti">
        <template #azioni><Pulsante primario @click="app.apriCompartoV2(null)"><Icona nome="piu" /> Comparto</Pulsante></template>
        <p class="tenue piccolo">Suddivisioni per strategia, intermediario o obiettivo. Uno stesso strumento può stare in più comparti con posizioni separate; le operazioni si regolano sulla cassa del comparto.</p>
        <table class="v2-tabella">
          <thead><tr><th>Nome</th><th>Cassa di regolamento</th><th>Altre casse</th><th class="num">Posizioni</th><th class="num">Operazioni</th><th></th></tr></thead>
          <tbody>
            <tr v-for="c in app.compartiV2" :key="c.id">
              <td><strong>{{ c.nome }}</strong><div class="tenue piccolo" v-if="c.descrizione">{{ c.descrizione }}</div></td>
              <td>{{ c.cassa_id ? app.nomeCassa(c.cassa_id) : 'nessuna' }}</td>
              <td>{{ c.casse.filter(k => k !== c.cassa_id).map(k => app.nomeCassa(k)).join(', ') || '—' }}</td>
              <td class="num">{{ c.posizioni }}</td><td class="num">{{ c.operazioni }}</td>
              <td class="azioni-riga">
                <button class="icona-btn" title="Modifica" aria-label="Modifica" @click="app.apriCompartoV2(c)"><Icona nome="matita" /></button>
                <button class="icona-btn" title="Elimina" aria-label="Elimina" @click="app.eliminaCompartoV2(c)"><Icona nome="cestino" /></button>
              </td>
            </tr>
          </tbody>
        </table>
      </Carta>
      <Carta titolo="Casse">
        <template #azioni><Pulsante @click="app.apriConto()"><Icona nome="piu" /> Cassa</Pulsante></template>
        <p class="tenue piccolo">Una cassa usata da un solo comparto è esclusiva, da più comparti è condivisa (la liquidità non si duplica), da nessuno è indipendente.</p>
        <table class="v2-tabella">
          <thead><tr><th>Cassa</th><th>Uso</th><th>Comparti</th><th class="num">Saldo</th></tr></thead>
          <tbody>
            <tr v-for="k in app.casseV2" :key="k.id">
              <td><strong>{{ k.nome }}</strong></td><td><span class="pastiglia">{{ NOMI_USO[k.uso] }}</span></td>
              <td>{{ k.comparti.map(c => app.nomeComparto(c)).join(', ') || '—' }}</td>
              <td class="num" :class="k.saldo < 0 ? 'giu' : ''">{{ euro(k.saldo) }}</td>
            </tr>
          </tbody>
        </table>
      </Carta>
      <Carta titolo="Aggregazioni">
        <template #azioni><Pulsante @click="app.apriAggregazioneV2(null)"><Icona nome="piu" /> Aggregazione</Pulsante></template>
        <p class="tenue piccolo">Perimetri di analisi che combinano comparti e casse. I trasferimenti interni non sono apporti di capitale; quelli che attraversano il perimetro sono flussi in entrata o uscita.</p>
        <table class="v2-tabella">
          <thead><tr><th>Nome</th><th>Comparti</th><th>Casse</th><th class="num">Riserva</th><th></th></tr></thead>
          <tbody>
            <tr v-for="a in (app.v2.struttura ? app.v2.struttura.aggregazioni : [])" :key="a.id">
              <td><strong>{{ a.nome }}</strong></td>
              <td>{{ a.comparti.map(c => app.nomeComparto(c)).join(', ') || '—' }}</td>
              <td>{{ a.casse.map(k => app.nomeCassa(k)).join(', ') || '—' }}</td>
              <td class="num">{{ num(Number(a.riserva_pct), 2) }} %</td>
              <td class="azioni-riga">
                <button class="icona-btn" title="Modifica" aria-label="Modifica" @click="app.apriAggregazioneV2(a)"><Icona nome="matita" /></button>
                <button class="icona-btn" title="Elimina" aria-label="Elimina" @click="app.eliminaAggregazioneV2(a)"><Icona nome="cestino" /></button>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="app.v2.struttura && !app.v2.struttura.aggregazioni.length" class="tenue">Nessuna aggregazione: «Tutto il patrimonio» e i singoli comparti sono sempre disponibili.</p>
      </Carta>
    </template>
  </div>
</template>
