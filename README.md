# Patrimonio

[![test](https://github.com/matteobonelli/patrimonio/actions/workflows/test.yml/badge.svg)](https://github.com/matteobonelli/patrimonio/actions/workflows/test.yml)

Applicazione web **locale** per tenere sotto controllo il proprio patrimonio: conti, contanti,
conti deposito, azioni, ETF, criptovalute e obbligazioni. Gira solo sul tuo computer, per un
unico utente; gli unici servizi online usati sono quelli dei prezzi di mercato.

Progetto personale.

![La dashboard: valore complessivo, andamento e cose da fare](docs/immagini/panoramica.png)

*Le schermate usano i dati inventati della modalità dimostrativa.*

## Cosa fa

- Panoramica del patrimonio e andamento nel tempo, con la data e la fonte di ogni numero.
- Operazioni, movimenti e importazione degli estratti conto (CSV di un broker, xlsx di una banca) con anteprima.
- Rendimenti (TWRR, XIRR), confronto con gli obiettivi, ribilanciamento e piano di accumulo.
- Spese previste, resoconto mensile, proiezioni a scenari.
- Controllo di qualità dei dati, copie di sicurezza e ripristino.

| Ribilanciamento e piano di accumulo | Movimenti | Tema scuro |
|---|---|---|
| ![Ribilanciamento](docs/immagini/ribilanciamento.png) | ![Elenco dei movimenti](docs/immagini/spese.png) | ![Dashboard con il tema scuro](docs/immagini/tema-scuro.png) |

## Com'è fatta

| Parte | Tecnologie |
|---|---|
| Backend | Python, FastAPI, SQLite con migrazioni proprie |
| Interfaccia | Vue 3 (Vite), Chart.js, tema chiaro e scuro |
| Prezzi e cambi | Finnhub, Twelve Data, Yahoo Finance, BCE, CoinGecko, Kraken |
| Test | `unittest`, senza rete e senza dati veri |

```
app/        logica: api, contabilità, fornitori dei prezzi, sicurezza, database
web-src/    sorgenti dell'interfaccia (Vue)
web/        interfaccia già compilata: per usare l'app non serve Node.js
tests/      test automatici
docs/       manuale e guide
```

## Provarla

Serve Python 3.10 o successivo.

```bash
python avvia.py --demo   # con dati inventati, per guardarla subito
```

Crea l'ambiente, installa le librerie e apre http://localhost:8000. I dati dimostrativi stanno
in `dati/demo/`, vengono rifatti a ogni avvio e non toccano quelli veri. Per usarla davvero:

```bash
python avvia.py      # crea l'ambiente, installa le librerie e apre http://localhost:8000
python prova.py      # esegue i test
```

L'app parte vuota e funziona anche senza chiavi API. Per prezzi di azioni, ETF e cambi copia
`.env.example` in `.env` (lo fa già `avvia.py`) e inserisci le chiavi gratuite.

L'accesso dal telefono sulla stessa rete è disattivato: leggi il manuale prima di attivarlo
con `CONSENTI_RETE_LOCALE`.

## Scelte tecniche

- **Tutto locale:** un solo file SQLite, nessun account, nessun servizio proprio online.
- **Importi in centesimi interi** e calcoli con `Decimal`: niente errori di arrotondamento dei numeri binari.
- **Nessun valore inventato:** se manca un prezzo, il dato resta vuoto o segnato come stimato.
- **Test senza rete**, eseguiti su GitHub a ogni modifica.

## Documentazione

- [Manuale completo](docs/manuale.md)
- [Guida all'interfaccia](docs/guida-interfaccia.md)
- [Guida per principianti al codice](docs/GUIDA-PER-PRINCIPIANTI.md)

Non è uno strumento di consulenza finanziaria: numeri e proiezioni sono informativi.
