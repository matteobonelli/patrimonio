<!-- Finestra «Importa estratto» conto con anteprima di cosa verrà scritto. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Importa estratto" testo-salva="Importa" :disattiva-salva="!!(app.modale.lavoro || !app.estrattoPuoImportare)" @invia="app.importaEstratto()">
      <p class="tenue piccolo">{{ 'File: ' + app.modale.nome }}</p>
      <p class="tenue" v-show="app.modale.lavoro"><span class="rotella" aria-hidden="true"></span> Controllo l'estratto…</p>
      <template v-if="app.modale.anteprima">
        <div class="modulo">
          <label class="campo"><span>Conto</span>
            <select v-model="app.modale.conto_id" @change="app.anteprimaEstratto()"><template v-for="c in app.dati.conti" :key="c.id"><option :value="c.id" :selected="String(c.id) === String(app.modale.conto_id)">{{ c.nome }}</option></template></select></label>
          <label class="campo" v-show="app.modale.anteprima.tipo === 'tr'"><span>Saldo che vedi su Broker Demo adesso (€, facoltativo)</span>
            <input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.saldo_reale" @blur="app.modale && (app.modale.saldo_reale = app.sistema(app.modale.saldo_reale, 2), app.anteprimaEstratto())" placeholder="per allineare il saldo">
            <small>Il file di Broker Demo non contiene il saldo: scrivilo per far tornare il conto.</small></label>
          <div class="elenco-dati">
            <div class="riga-dati" v-show="app.modale.anteprima.operazioni_nuove || app.modale.anteprima.operazioni_sostituite">
              <div><strong>Operazioni sui titoli</strong><span class="tenue">{{ app.modale.anteprima.operazioni_nuove + ' da registrare' + (app.modale.anteprima.operazioni_sostituite ? ' · ' + app.modale.anteprima.operazioni_sostituite + ' registrate a mano vengono sostituite da quelle vere' : '') + (app.modale.anteprima.operazioni_collegate ? ' · ' + app.modale.anteprima.operazioni_collegate + ' già presenti, solo collegate' : '') }}</span></div></div>
            <div class="riga-dati" v-show="(app.modale.anteprima.operazioni_corrette || []).length">
              <div><strong>Acquisti scritti a mano, corretti</strong><span class="tenue">{{ (app.modale.anteprima.operazioni_corrette || []).map((c) => c.nome + ' del ' + app.dataIt(c.data) + ': quantità ' + app.num(c.quantita_prima, 8) + ' → ' + app.num(c.quantita, 8) + ', ' + app.euro(c.importo_prima) + ' → ' + app.euro(c.importo)).join(' · ') + ". Prendono data, quantità, prezzo e commissioni dell'estratto." }}</span></div></div>
            <template v-for="s in app.modale.anteprima.strumenti" :key="s.nome">
              <div class="riga-dati"><div class="tenue">{{ s.nome + ' · ' + s.azione }}</div></div>
            </template>
            <div class="riga-dati" v-show="app.modale.anteprima.movimenti.length">
              <div><strong>Movimenti del conto</strong><span class="tenue">{{ app.modale.anteprima.movimenti.length + ' da registrare' }}</span></div></div>
            <div class="riga-dati" v-show="(app.modale.anteprima.movimenti_collegati || []).length">
              <div><strong>Già registrati a mano</strong><span class="tenue">{{ (app.modale.anteprima.movimenti_collegati || []).map((m) => app.euroSegno(m.importo) + ' del ' + app.dataIt(m.data) + (m.importo_banca != null ? ' (corretto a ' + app.euroSegno(m.importo_banca) + ')' : '')).join(', ') + ': non si aggiungono di nuovo, ricevono il riferimento della banca' }}</span></div></div>
            <div class="riga-dati" v-show="app.modale.anteprima.movimenti_sostituiti.length">
              <div><strong>Aggiornamenti di saldo fatti a mano</strong><span class="tenue">{{ app.modale.anteprima.movimenti_sostituiti.map((m) => app.euroSegno(m.importo) + ' del ' + app.dataIt(m.data)).join(', ') + ': vengono sostituiti dai movimenti veri' }}</span></div></div>
            <div class="riga-dati" v-show="app.modale.anteprima.dividendi.length">
              <div><strong>Dividendi</strong><span class="tenue">{{ app.modale.anteprima.dividendi.length + ' da registrare' }}</span></div></div>
            <div class="riga-dati" v-show="app.modale.anteprima.saldo">
              <div><strong>{{ 'Saldo di ' + (app.modale.anteprima.saldo ? app.modale.anteprima.saldo.conto : '') }}</strong>
                <span class="tenue">{{ app.modale.anteprima.saldo ? 'Adesso ' + app.euro(app.modale.anteprima.saldo.attuale) + ' → dopo ' + app.euro(app.modale.anteprima.saldo.dopo) + (app.modale.anteprima.saldo_banca != null ? ' (la banca dice ' + app.euro(app.modale.anteprima.saldo_banca) + ')' : '') : '' }}</span></div></div>
          </div>
          <div class="nota-modulo" v-show="!app.estrattoPuoImportare && !app.modale.anteprima.problemi.length">Non c'è niente di nuovo da importare.</div>
          <template v-for="p in app.modale.anteprima.problemi" :key="p"><div class="errore-modulo">{{ p }}</div></template>
          <p class="tenue piccolo">Prima di scrivere l'app salva una copia dei dati, da cui puoi tornare indietro da «Ripristina». Un estratto già importato non crea doppioni.</p>
        </div>
      </template>
    </FinestraModulo>
</template>
