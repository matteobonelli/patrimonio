<!-- Aiuto: icona «i» che apre una spiegazione in una nuvoletta sopra il contenuto. Va dentro l'intestazione di una carta
     (dopo il titolo, o nello slot «azioni» di <Carta>): <Aiuto>Testo della spiegazione.</Aiuto>
     Col mouse la nuvoletta compare già al passaggio; il clic (o il tocco) la tiene aperta. Si chiude con un altro clic
     sulla «i», con un clic fuori o con Esc. Se ne vede una sola alla volta. -->
<script>
import { ref } from 'vue'
// Condivisi da tutte le «i» della pagina: quale nuvoletta è aperta adesso.
const apertaOra = ref(null)
let contatore = 0
</script>

<script setup>
import { computed, nextTick, onBeforeUnmount, watch } from 'vue'

const id = 'aiuto-' + (++contatore)
const tasto = ref(null)
const nuvola = ref(null)
const fissata = ref(false)          // aperta col clic: resta finché non la chiudi
const aperto = computed(() => apertaOra.value === id)
const pos = ref({ top: 0, left: 0, punta: 0, sopra: false })
let timer = 0

function apri(fissa) {
  clearTimeout(timer)
  apertaOra.value = id
  if (fissa) fissata.value = true
  nextTick(posiziona)
}
function chiudi() {
  clearTimeout(timer)
  if (apertaOra.value === id) apertaOra.value = null
}
function clic() {
  if (aperto.value && fissata.value) chiudi()
  else apri(true)
}

// Passaggio del mouse (non del dito): anteprima che sparisce quando il mouse se ne va, se non è stata fissata.
function entra(e) {
  if (e.pointerType !== 'mouse') return
  clearTimeout(timer)
  if (!aperto.value) timer = setTimeout(() => apri(false), 120)
}
function esce(e) {
  if (e.pointerType !== 'mouse') return
  clearTimeout(timer)
  if (!fissata.value) timer = setTimeout(chiudi, 150)
}

function posiziona() {
  const t = tasto.value, n = nuvola.value
  if (!t || !n) return
  const b = t.getBoundingClientRect()
  // Sul telefono la barra di navigazione in basso copre il fondo dello schermo: la nuvoletta resta sopra di essa.
  const barra = document.querySelector('.barra-basso')?.getBoundingClientRect()
  const vh = barra && barra.height > 0 ? Math.min(barra.top, window.innerHeight) : window.innerHeight
  if (b.bottom < 0 || b.top > vh) { chiudi(); return }   // la «i» è uscita dalla parte visibile
  const vw = document.documentElement.clientWidth
  const larg = n.offsetWidth, alt = n.offsetHeight, margine = 8, stacco = 10
  const centro = b.left + b.width / 2
  const left = Math.min(Math.max(centro - larg / 2, margine), vw - larg - margine)
  const sotto = b.bottom + stacco + alt <= vh - margine || b.top - stacco - alt < margine
  pos.value = {
    top: sotto ? b.bottom + stacco : b.top - stacco - alt,
    left,
    punta: Math.min(Math.max(centro - left, 14), larg - 14),
    sopra: !sotto,
  }
}

function fuori(e) {
  if (tasto.value?.contains(e.target) || nuvola.value?.contains(e.target)) return
  chiudi()
}
function tastiera(e) {
  if (e.key !== 'Escape') return
  const fuocoDentro = nuvola.value?.contains(document.activeElement)
  chiudi()
  if (fuocoDentro || document.activeElement === tasto.value) tasto.value?.focus()
}

function ascolta(si) {
  const f = si ? 'addEventListener' : 'removeEventListener'
  document[f]('pointerdown', fuori, true)
  document[f]('keydown', tastiera)
  window[f]('scroll', posiziona, true)
  window[f]('resize', posiziona)
}
watch(aperto, (si) => {
  if (!si) fissata.value = false
  ascolta(si)
})
onBeforeUnmount(() => { clearTimeout(timer); ascolta(false); chiudi() })
</script>

<template>
  <span class="aiuto">
    <button ref="tasto" type="button" class="aiuto-tasto" :aria-expanded="aperto"
            :aria-describedby="aperto ? id : null" aria-label="Spiegazione"
            @click.stop="clic" @pointerenter="entra" @pointerleave="esce">i</button>
    <Teleport to="body">
      <div v-if="aperto" :id="id" ref="nuvola" role="tooltip" class="aiuto-nuvola" :class="{ sopra: pos.sopra }"
           :style="{ top: pos.top + 'px', left: pos.left + 'px', '--punta': pos.punta + 'px' }"
           @pointerenter="entra" @pointerleave="esce">
        <slot />
      </div>
    </Teleport>
  </span>
</template>
