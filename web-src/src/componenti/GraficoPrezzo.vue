<!-- Prezzo di una posizione (Chart.js): chiusure, medie a 50 e 200 giorni e il prezzo medio di carico.
     Riceve `dati` = risposta di /strumenti/{id}/grafico (null o con `disponibile: false` = niente da disegnare).
     Le linee dei livelli sono tratteggiate e di colori diversi dal prezzo. -->
<script setup>
import { onMounted, onBeforeUnmount, ref } from 'vue'
import { colore, stileSuggerimento, mirino, assiGiorni, puntoAttivo } from '../grafici/aspetto.js'
import { osservaCambi } from '../grafici/osserva.js'
import { dataIt, num, prezzoTesto } from '../logica/formati.js'

const props = defineProps({ dati: { type: Object, default: null }, riservato: Boolean })
const tela = ref(null)
let chart = null

function distruggi() { if (chart) { chart.destroy(); chart = null } }

function disegna() {
  distruggi()
  const d = props.dati
  if (!tela.value || !window.Chart || !d || !d.disponibile) return
  const fisso = (valore) => d.giorni.map(() => valore)
  const arrotonda = (valore) => Math.round(valore * 100) / 100               // nelle etichette: 271,30 e non 271,3045
  const linea = (etichetta, valori, colorePenna, spessore, tratteggio) => ({
    label: etichetta, data: valori, borderColor: colorePenna, backgroundColor: colorePenna, borderWidth: spessore,
    borderDash: tratteggio, fill: false, tension: 0, pointRadius: 0, pointHitRadius: 12, spanGaps: false,
    ...(tratteggio.length ? { pointHoverRadius: 0 } : puntoAttivo(colorePenna, 5)),
  })
  const l = d.livelli || {}
  const unita = { valuta: d.valuta, quotazione: d.quotazione }
  const prezzo = (v) => prezzoTesto(arrotonda(v), unita)
  const serie = [
    linea('Prezzo', d.prezzi, colore('--serie-1'), 2, []),
    linea('Media 50 giorni', d.media_50, colore('--serie-4'), 1.5, []),
    linea('Media 200 giorni', d.media_200, colore('--serie-5'), 1.5, []),
  ]
  if (l.carico != null) serie.push(linea('Prezzo medio di carico ' + prezzo(l.carico), fisso(l.carico), colore('--tenue'), 1.5, [6, 4]))
  const tutti = serie.flatMap((s) => s.data).filter((v) => v != null)
  const ampiezza = tutti.length ? Math.max(...tutti) - Math.min(...tutti) : 0
  chart = new window.Chart(tela.value, {
    type: 'line', data: { labels: d.giorni, datasets: serie }, plugins: [mirino],
    options: {
      responsive: true, maintainAspectRatio: false, animation: false,
      interaction: { mode: 'index', intersect: false },
      scales: {
        x: assiGiorni(d.giorni_richiesti > 180),                  // da un anno in su l'asse mostra mese/anno
        y: { grid: { color: colore('--griglia') }, border: { display: false },
             ticks: { color: colore('--tenue'), maxTicksLimit: 6, callback: (v) => num(v, ampiezza < 5 ? 2 : 0) } },
      },
      plugins: {
        legend: { display: true, position: 'bottom', labels: { color: colore('--tenue'), boxWidth: 22, padding: 12 } },
        tooltip: {
          ...stileSuggerimento(), displayColors: false,
          // Nel suggerimento solo prezzo e medie: i livelli fissi sono già nella legenda.
          filter: (voce) => voce.datasetIndex < 3 && voce.parsed.y != null,
          callbacks: {
            title: (voci) => dataIt(voci[0].label),
            label: (voce) => voce.dataset.label + ': ' + prezzoTesto(voce.parsed.y, unita),
          },
        },
      },
    },
  })
}

const smetti = osservaCambi(() => [props.dati, props.riservato], disegna, disegna)
onMounted(disegna)
onBeforeUnmount(() => { smetti(); distruggi() })
</script>

<template>
  <canvas ref="tela" role="img" aria-label="Andamento del prezzo con le medie a 50 e 200 giorni e il livello di carico"></canvas>
</template>
