<!-- Finestra «Modifica strumento»: nome, sigla, ISIN, tipo, TER, ruolo, avvisi di prezzo. -->
<script setup>
import FinestraModulo from './FinestraModulo.vue'
import { app } from '../../logica/app.js'
</script>

<template>
    <FinestraModulo titolo="Modifica strumento" @invia="app.salvaStrumento()">
      <label class="campo"><span>Nome</span><input autocomplete="off" type="text" v-model="app.modale.f.nome" maxlength="120" required></label>
      <div class="due">
        <label class="campo"><span>Sigla</span><input autocomplete="off" class="maiuscolo" type="text" v-model="app.modale.f.sigla" maxlength="20"></label>
        <label class="campo"><span>ISIN</span><input autocomplete="off" class="maiuscolo" type="text" v-model="app.modale.f.isin" maxlength="12"></label>
      </div>
      <label class="campo" v-show="!(app.modale.s.classe === 'cripto' && app.modale.s.fonte !== 'manuale')"><span>Tipo</span><select v-model="app.modale.f.classe"><template v-for="(nome, codice) in app.classi" :key="codice"><option :value="codice" :selected="codice === app.modale.f.classe">{{ nome }}</option></template></select></label>
      <label class="campo" v-show="app.modale.s.classe === 'etf' || app.modale.s.classe === 'obbligazione'"><span>Costo annuo del fondo (TER, %)</span><input autocomplete="off" type="text" inputmode="decimal" v-model="app.modale.f.ter" placeholder="per esempio 0,19">
        <small>Lo trovi nel KID o sul sito del gestore. Serve alla carta «Costi» in Panoramica.</small></label>
      <div class="campo" v-show="app.modale.s.fonte === 'finnhub'">
        <label for="campo-eu"><span>Quotazione europea (facoltativa)</span></label>
        <div class="due"><input autocomplete="off" id="campo-eu" class="maiuscolo" type="text" v-model="app.modale.f.simbolo_eu" maxlength="30" placeholder="per esempio 9FS.F">
          <button type="button" class="pulsante piccolo" @click="app.cercaEuropea()">Cerca la migliore</button></div>
        <small v-show="app.modale.euMsg">{{ app.modale.euMsg }}</small>
        <small>Sigla Yahoo del titolo su una borsa tedesca o austriaca, in euro. A mercato USA chiuso l'app usa il suo prezzo, se più recente.</small>
      </div>
      <label class="campo"><span>Ruolo nel portafoglio</span><select v-model="app.modale.f.ruolo"><option value="" :selected="!app.modale.f.ruolo">Non indicato</option><template v-for="(nome, codice) in app.ruoli" :key="codice"><option :value="codice" :selected="codice === app.modale.f.ruolo">{{ nome }}</option></template></select>
</label>
    </FinestraModulo>
</template>
