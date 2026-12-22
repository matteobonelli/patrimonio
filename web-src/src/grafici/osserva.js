// Aiuto per i componenti dei grafici: richiama `ridisegna` quando cambiano i dati e `daCapo` quando cambia il tema.
// Il tema è l'attributo data-tema di <html>: lo cambia l'app.
import { watch } from 'vue'

/** Restituisce la funzione che smette di osservare. `fonti` dà i valori da guardare. */
export function osservaCambi(fonti, ridisegna, daCapo) {
  const smettiDati = watch(fonti, () => requestAnimationFrame(ridisegna), { deep: true })
  const spia = new MutationObserver(() => requestAnimationFrame(daCapo))
  spia.observe(document.documentElement, { attributes: true, attributeFilter: ['data-tema'] })
  return () => { smettiDati(); spia.disconnect() }
}
