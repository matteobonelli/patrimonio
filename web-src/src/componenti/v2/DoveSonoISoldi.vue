<!-- Carta «Dove sono i tuoi soldi» della Dashboard (2/12/2026): collega i soldi versati a quello che c'è oggi.
     Versati = titoli al prezzo pagato + liquidità + perdite delle vendite − guadagni delle vendite − redditi + imposte
     (+ «altro»: commissioni e spese sui conti, rettifiche, ratei, cioè la parte che resta perché la somma torni).
     Conta sempre dall'inizio, qualunque sia il periodo scelto: se il periodo è un altro chiede al server gli indicatori
     «dall'inizio» del perimetro. Solo interfaccia: usa GET /api/v2/indicatori, che c'era già. -->
<script setup>
import { computed, ref, watch } from 'vue'
import { app } from '../../logica/app.js'
import { api } from '../../logica/server.js'
import { euro, euroSegno } from '../../logica/formati.js'
import Carta from '../base/Carta.vue'
import Aiuto from '../base/Aiuto.vue'

const propri = ref(null)
async function carica() {
  if (app.v2.periodo === 'inizio') { propri.value = null; return }
  const perimetro = app.v2.perimetro
  const q = new URLSearchParams({ perimetro, periodo: 'inizio', telquel: app.v2.telquel ? '1' : '0' })
  try {
    const r = await api('GET', '/v2/indicatori?' + q)
    if (app.v2.perimetro === perimetro) propri.value = r
  } catch (e) { propri.value = null }
}
watch([() => app.v2.perimetro, () => app.v2.periodo, () => app.v2.telquel, () => app.dati.revisione], carica, { immediate: true })

const x = computed(() => {
  const fonte = app.v2.periodo === 'inizio' ? app.v2.indicatori : propri.value
  return fonte && fonte.indicatori && fonte.indicatori.valore ? fonte.indicatori : null
})
const c = computed(() => {
  const i = x.value
  if (!i) return null
  const versati = i.capitale_netto.valore, carico = i.carico.valore, liquidita = i.liquidita.valore
  const vendite = i.realizzato.valore, redditi = i.redditi.valore, imposte = i.imposte.valore
  const oggi = carico + liquidita
  const altro = oggi - versati - vendite - redditi + imposte
  const prezzi = i.plusvalenze.valore            // lo stesso numero della casella «Plus/minusvalenze»
  return { versati, carico, liquidita, oggi, vendite, redditi, imposte, altro: Math.abs(altro) >= 0.01 ? altro : 0,
           differenza: oggi - versati, titoli: carico + prezzi, prezzi, valore: i.valore.valore, profitto: i.profitto.valore }
})
</script>

<template>
  <Carta v-if="c" titolo="Dove sono i tuoi soldi" piegabile chiave="dashboard-soldi">
    <template #azioni><Aiuto>Collega i soldi che hai versato (versamenti meno prelievi, dall'inizio dei dati) a quello che hai oggi. Conta sempre dall'inizio, anche se in alto hai scelto un altro periodo. «Al prezzo pagato» vuol dire quanto hai speso per i titoli che possiedi ancora, commissioni comprese: è il «carico». Quello che hai venduto non c'è più: il suo guadagno o la sua perdita è nella riga delle vendite.</Aiuto></template>
    <table class="v2-tabella v2-soldi">
      <tbody>
        <tr class="v2-soldi-totale"><th scope="row">Soldi che hai versato</th><td class="num">{{ euro(c.versati) }}</td></tr>
        <tr><td>Oggi in titoli, al prezzo pagato</td><td class="num">{{ euro(c.carico) }}</td></tr>
        <tr><td>Oggi in liquidità sui conti</td><td class="num">{{ euro(c.liquidita) }}</td></tr>
        <tr class="v2-soldi-totale"><th scope="row">Totale al prezzo pagato</th><td class="num">{{ euro(c.oggi) }}</td></tr>
        <tr v-if="c.vendite || c.redditi || c.imposte || c.altro"><td colspan="2" class="tenue piccolo">La differenza con i soldi versati ({{ euroSegno(c.differenza) }}) viene da:</td></tr>
        <tr v-if="c.vendite"><td>{{ c.vendite < 0 ? 'Perso con le vendite' : 'Guadagnato con le vendite' }}</td><td class="num">{{ euroSegno(c.vendite) }}</td></tr>
        <tr v-if="c.redditi"><td>Interessi, dividendi e cedole incassati</td><td class="num">{{ euroSegno(c.redditi) }}</td></tr>
        <tr v-if="c.imposte"><td>Imposte pagate</td><td class="num">{{ euroSegno(-c.imposte) }}</td></tr>
        <tr v-if="c.altro"><td>Altro (commissioni e spese sui conti, rettifiche)</td><td class="num">{{ euroSegno(c.altro) }}</td></tr>
        <tr v-if="!c.vendite && !c.redditi && !c.imposte && !c.altro"><td colspan="2" class="tenue piccolo">Coincide con i soldi versati.</td></tr>
      </tbody>
    </table>
    <p class="piccolo">
      I titoli oggi valgono <strong>{{ euro(c.titoli) }}</strong>,
      cioè <strong :class="c.prezzi < 0 ? 'giu' : c.prezzi > 0 ? 'su' : ''">{{ euroSegno(c.prezzi) }}</strong> rispetto al prezzo pagato.
      Con la liquidità fanno il patrimonio di oggi: {{ euro(c.valore) }}.
    </p>
    <p class="tenue piccolo">In tutto, dall'inizio: {{ euroSegno(c.profitto) }} (vendite, redditi e prezzi di oggi insieme).</p>
  </Carta>
</template>
