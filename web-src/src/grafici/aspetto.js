import { dataIt } from '../logica/formati.js'

// Pezzi in comune a tutti i grafici (Chart.js): colori del tema, stile dei suggerimenti, linea verticale del puntatore.
// Chart.js e i formati (euro, num, dataIt…) arrivano ancora dalla pagina (web/vendor/chart.umd.min.js e web/js/formati.js).

/** Colore di una variabile CSS del tema in uso (es. «--serie-1»). Si rilegge a ogni disegno, così segue il tema. */
export function colore(nome) {
  return getComputedStyle(document.documentElement).getPropertyValue(nome).trim()
}

/** Sfumatura sotto la linea: dal colore della serie (in alto) alla trasparenza (in basso). `tinta` è un esadecimale a 6 cifre. */
export function sfumatura(grafico, tinta) {
  const area = grafico.chartArea
  if (!area) return 'transparent'
  const g = grafico.ctx.createLinearGradient(0, area.top, 0, area.bottom)
  g.addColorStop(0, tinta + '55')
  g.addColorStop(1, tinta + '00')
  return g
}

export function stileSuggerimento() {
  return {
    backgroundColor: colore('--superficie-2'), titleColor: colore('--testo'), bodyColor: colore('--testo'),
    footerColor: colore('--testo-2'), borderColor: colore('--bordo-forte'), borderWidth: 1,
    padding: 10, cornerRadius: 10, displayColors: false,
    titleFont: { weight: '600' }, footerFont: { weight: '400' },
  }
}

/** Plugin: linea verticale sul giorno indicato dal puntatore, con la data in una pastiglia sull'asse. */
export const mirino = {
  id: 'mirino',
  afterDatasetsDraw(grafico) {
    const attivi = grafico.tooltip && grafico.tooltip.getActiveElements ? grafico.tooltip.getActiveElements() : []
    if (!attivi.length) return
    const { ctx, chartArea } = grafico
    const x = attivi[0].element.x
    ctx.save()
    ctx.strokeStyle = colore('--asse')
    ctx.lineWidth = 1
    ctx.setLineDash([4, 3])
    ctx.beginPath()
    ctx.moveTo(x, chartArea.top)
    ctx.lineTo(x, chartArea.bottom)
    ctx.stroke()
    ctx.setLineDash([])
    const giorno = grafico.data.labels[attivi[0].index]
    if (giorno) {
      const testo = dataIt(giorno)
      ctx.font = '600 11px ' + getComputedStyle(document.body).fontFamily
      const larg = ctx.measureText(testo).width + 14, alt = 20
      const px = Math.min(Math.max(x - larg / 2, chartArea.left), chartArea.right - larg)
      ctx.fillStyle = colore('--testo')
      ctx.beginPath(); ctx.roundRect(px, chartArea.bottom + 4, larg, alt, 10); ctx.fill()
      ctx.fillStyle = colore('--superficie'); ctx.textBaseline = 'middle'
      ctx.fillText(testo, px + 7, chartArea.bottom + 4 + alt / 2 + 0.5)
    }
    ctx.restore()
  },
}

/** Opzioni dei punti sotto il puntatore: più grandi, con il colore pieno della serie e un anello del colore dello sfondo. */
export function puntoAttivo(tinta, raggio = 6) {
  return { pointHoverRadius: raggio, pointHoverBackgroundColor: tinta, pointHoverBorderColor: colore('--superficie'), pointHoverBorderWidth: 2 }
}

/** Asse orizzontale dei grafici a giorni: «gg/mm», oppure «mm/aa» se il periodo supera i 300 giorni (180 per il prezzo). */
export function assiGiorni(lungo) {
  return {
    grid: { display: false }, border: { color: colore('--asse') },
    ticks: {
      color: colore('--tenue'), maxTicksLimit: 6, maxRotation: 0, autoSkipPadding: 16,
      callback(valore) {
        const etichetta = String(this.getLabelForValue(valore))
        if (!etichetta.includes('-')) return etichetta          // etichette che non sono giorni (per esempio anni)
        const [a, m, g] = etichetta.split('-')
        return lungo ? `${m}/${a.slice(2)}` : `${g}/${m}`
      },
    },
  }
}
