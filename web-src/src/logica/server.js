/* Chiamate al server: `api('GET', '/percorso')` restituisce i dati già letti, oppure lancia un ErroreApi. */

/* ====================================================================== server */

export class ErroreApi extends Error {
  constructor(messaggio, codice, stato) {
    super(messaggio);
    this.codice = codice;
    this.stato = stato;
  }
}

export async function api(metodo, percorso, corpo, segnale) {
  let risposta;
  try {
    risposta = await fetch('/api' + percorso, {
      method: metodo,
      headers: { 'Content-Type': 'application/json' },
      body: corpo === undefined ? undefined : JSON.stringify(corpo),
      signal: segnale,
    });
  } catch (e) {
    if (e && e.name === 'AbortError') throw new ErroreApi('Il server non ha risposto in tempo. Riprova tra poco.', 'timeout', 0);
    throw new ErroreApi('L\'app non risponde: controlla che sia ancora in esecuzione sul computer.', 'rete', 0);
  }
  let dati = null;
  try { dati = await risposta.json(); } catch (e) { /* risposta senza corpo */ }
  if (risposta.status === 401 && dati && dati.codice === 'accesso') window.dispatchEvent(new Event('accesso-richiesto'));
  if (!risposta.ok) {
    throw new ErroreApi((dati && dati.errore) || `Errore ${risposta.status}`, dati && dati.codice, risposta.status);
  }
  return dati;
}
