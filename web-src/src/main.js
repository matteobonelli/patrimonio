// Punto d'ingresso: crea la pagina (App.vue) e fa partire l'app.
import { createApp } from 'vue'
import App from './App.vue'
import { app } from './logica/app.js'

window.app = app        // comodo per provare l'app dalla console del browser e per i test automatici

createApp(App).mount('#app')
app.avvia()
