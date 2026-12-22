"""Mercato: aggiornamento periodico di prezzi e cambi, ricerca degli strumenti, invio al browser.

Com'è fatta questa cartella (da leggere in quest'ordine):
  costanti.py    valori fissi (intervalli, elenco delle borse)
  funzioni.py    funzioni semplici sui prezzi, senza rete
  stato.py       salute delle fonti ed errori
  diffusione.py  invio dei dati al browser
  ciclo.py       il ciclo che decide cosa aggiornare e quando
  prezzi.py      scaricamento dei prezzi dalle fonti
  cambi.py       cambi tra valute e indice di confronto
  ricerca.py     ricerca di titoli e cripto
  centrale.py    la classe Mercato, che mette insieme tutte le parti
"""
from .centrale import Mercato
from .costanti import BORSE, EUROPEE, ISIN, suffisso
from .funzioni import prezzi_fermi, salva_errore_prezzo, salva_prezzo
