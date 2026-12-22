"""Valori fissi del mercato: ogni quanto aggiornare, elenco delle borse, soglie dei prezzi fermi."""
from __future__ import annotations

import re
from datetime import datetime

from app.util import UTC


MAI = datetime.min.replace(tzinfo=UTC)
ISIN = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")
INTERVALLO = 60                 # secondi tra un aggiornamento e l'altro
LOTTO_AZIONI = 45               # titoli per minuto: lascia margine sul limite di 60 chiamate
INTERVALLO_COINGECKO = 300
INTERVALLO_CAMBI_MINIMO = 300
RICHIESTE_CAMBI_AL_GIORNO = 600  # su 800 disponibili: il resto serve per lo storico
INTERVALLO_YAHOO = 300          # Yahoo non è ufficiale: al massimo un prezzo ogni 5 minuti per titolo
# Borse non coperte dai piani gratuiti ufficiali: suffisso del simbolo -> (nome, valuta).
# Per quelle europee il prezzo arriva da Yahoo Finance (se attivo), per le altre è manuale.
BORSE = {
    "MI": ("Borsa Italiana", "EUR"), "DE": ("Xetra", "EUR"), "F": ("Francoforte", "EUR"),
    "DU": ("Düsseldorf", "EUR"), "HM": ("Amburgo", "EUR"), "MU": ("Monaco di Baviera", "EUR"),
    "SG": ("Stoccarda", "EUR"), "BE": ("Berlino", "EUR"), "HA": ("Hannover", "EUR"),
    "PA": ("Euronext Parigi", "EUR"), "AS": ("Euronext Amsterdam", "EUR"),
    "BR": ("Euronext Bruxelles", "EUR"), "LS": ("Euronext Lisbona", "EUR"),
    "MC": ("Madrid", "EUR"), "VI": ("Vienna", "EUR"), "HE": ("Helsinki", "EUR"),
    "IR": ("Dublino", "EUR"), "L": ("Londra", "GBP"), "SW": ("SIX Zurigo", "CHF"),
    "ST": ("Stoccolma", "SEK"), "CO": ("Copenaghen", "DKK"), "OL": ("Oslo", "NOK"),
    "WA": ("Varsavia", "PLN"), "TO": ("Toronto", "CAD"), "V": ("Toronto Venture", "CAD"),
    "NE": ("Cboe Canada", "CAD"), "AX": ("Sydney", "AUD"), "T": ("Tokyo", "JPY"),
    "HK": ("Hong Kong", ""), "SI": ("Singapore", ""), "KS": ("Seul", ""), "TW": ("Taiwan", ""),
    "TWO": ("Taiwan", ""), "SS": ("Shanghai", ""), "SZ": ("Shenzhen", ""), "MX": ("Messico", ""),
    "SA": ("San Paolo", ""), "RO": ("Bucarest", ""),
}
EUROPEE = {"MI", "DE", "F", "DU", "HM", "MU", "SG", "BE", "HA", "PA", "AS", "BR", "LS", "MC", "VI",
           "HE", "IR", "L", "SW", "ST", "CO", "OL", "WA"}
NOTA_YAHOO = "Prezzo da Yahoo Finance, ogni 5 minuti a borsa aperta"
GIORNI_PREZZO_FERMO = 2         # prezzo di una fonte automatica non aggiornato da più di così
GIORNI_PREZZO_MANUALE = 30      # prezzo inserito a mano non ricontrollato da più di così


def suffisso(simbolo: str) -> str:
    return simbolo.rsplit(".", 1)[1].upper() if "." in simbolo else ""

