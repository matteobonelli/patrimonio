// Service worker minimo: rende l'app installabile (PWA) senza conservare copie delle pagine o dei dati.
// Ogni richiesta va sempre al server, così si vedono solo dati aggiornati; se il server non risponde
// la pagina lo dice da sola (avviso di collegamento interrotto).
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (evento) => evento.waitUntil(self.clients.claim()));
// Nessun gestore «fetch»: il browser chiede tutto al server come se il service worker non ci fosse.
