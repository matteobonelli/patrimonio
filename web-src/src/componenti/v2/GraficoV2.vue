<!-- GraficoV2: un grafico Chart.js per le schermate della contabilità per comparti.
     tipo «linee»: etichette = giorni, serie = [{ nome, valori, colore, tratteggio, area }]
     tipo «aree»: come «linee» ma impilate (allocazione storica); percentuale = valori già in %
     tipo «anello»: doppio anello, serie = [{ nome, voci: [{ nome, valore, colore }] }] (esterno = prima serie)
     formato: 'euro' o 'pct' per assi e suggerimenti. -->
<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { colore, sfumatura, stileSuggerimento, mirino, assiGiorni } from '../../grafici/aspetto.js'
import { osservaCambi } from '../../grafici/osserva.js'
import { dataIt, euro, num } from '../../logica/formati.js'

const props = defineProps({
  tipo: { type: String, default: 'linee' },
  etichette: { type: Array, default: () => [] },
  serie: { type: Array, default: () => [] },
  formato: { type: String, default: 'euro' },
  percentuale: Boolean,
  descrizione: { type: String, default: 'Grafico' },
  riservato: Boolean,
})
const tela = ref(null)
let chart = null

const tinta = (c) => (c && c.startsWith('--') ? colore(c) : c)
const testo = (v) => v == null ? '—' : props.formato === 'pct' ? num(v, 2) + ' %' : euro(v, Math.abs(v) < 100 ? 2 : 0)

function distruggi() { if (chart) { chart.destroy(); chart = null } }

function configLinee() {
  const impilato = props.tipo === 'aree'
  return {
    type: 'line',
    data: {
      labels: props.etichette,
      datasets: props.serie.map((s) => {
        const c = tinta(s.colore)
        return {
          label: s.nome, data: s.valori, borderColor: c, borderWidth: impilato ? 1 : 1.75, tension: 0.2, spanGaps: true,
          borderDash: s.tratteggio ? [5, 4] : [], pointRadius: 0, pointHitRadius: 10,
          fill: impilato ? (s === props.serie[0] ? 'origin' : '-1') : (s.area ? 'start' : false),
          backgroundColor: impilato ? c + 'cc' : (s.area ? (ctx) => sfumatura(ctx.chart, c) : c),
        }
      }),
    },
    plugins: [mirino],
    options: {
      responsive: true, maintainAspectRatio: false, animation: false, interaction: { mode: 'index', intersect: false },
      scales: {
        x: assiGiorni(props.etichette.length > 300),
        y: { stacked: impilato, min: impilato && props.percentuale ? 0 : undefined, max: impilato && props.percentuale ? 100 : undefined,
             grid: { color: colore('--griglia') }, border: { display: false },
             ticks: { color: colore('--tenue'), maxTicksLimit: 5, callback: (v) => props.riservato && props.formato === 'euro' ? '' : testo(v) } },
      },
      plugins: {
        legend: { display: props.serie.length > 1, position: 'bottom', labels: { color: colore('--tenue'), usePointStyle: true, boxWidth: 7, boxHeight: 7, padding: 14 } },
        tooltip: { ...stileSuggerimento(), displayColors: true,
          filter: (v) => v.parsed.y != null,
          callbacks: { title: (voci) => String(voci[0].label).includes('-') ? dataIt(voci[0].label) : voci[0].label,
                       label: (v) => v.dataset.label + ': ' + (props.riservato && props.formato === 'euro' ? '••••' : testo(v.parsed.y)) } },
      },
    },
  }
}

function configAnello() {
  const anelli = props.serie
  return {
    type: 'doughnut',
    data: {
      labels: anelli.length ? anelli[0].voci.map((v) => v.nome) : [],
      datasets: anelli.map((a, i) => ({
        label: a.nome, data: a.voci.map((v) => v.valore), backgroundColor: a.voci.map((v) => tinta(v.colore)),
        borderColor: colore('--superficie'), borderWidth: 2, weight: i === 0 ? 1 : 1.3,
        nomi: a.voci.map((v) => v.nome),
      })),
    },
    options: {
      responsive: true, maintainAspectRatio: false, animation: false, cutout: '42%',
      plugins: {
        legend: { display: false },
        tooltip: { ...stileSuggerimento(), callbacks: {
          title: (voci) => voci[0].dataset.label,
          label: (v) => {
            const totale = v.dataset.data.reduce((t, x) => t + x, 0)
            const quota = totale ? (v.parsed / totale) * 100 : 0
            return v.dataset.nomi[v.dataIndex] + ': ' + num(quota, 1) + ' %' + (props.riservato ? '' : ' · ' + euro(v.parsed, 0))
          } } },
      },
    },
  }
}

function disegna() {
  distruggi()
  if (!tela.value || !window.Chart || !props.serie.length) return
  chart = new window.Chart(tela.value, props.tipo === 'anello' ? configAnello() : configLinee())
}

const smetti = osservaCambi(() => [props.serie, props.etichette, props.riservato, props.tipo], disegna, disegna)
onMounted(disegna)
onBeforeUnmount(() => { smetti(); distruggi() })
</script>

<template>
  <canvas ref="tela" role="img" :aria-label="descrizione"></canvas>
</template>
