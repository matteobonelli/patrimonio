"""Database SQLite: un unico file dentro la cartella `dati`.

  schema.py       la struttura delle tabelle (versione più recente)
  migrazioni.py   gli aggiornamenti dai file di dati vecchi
  connessione.py  apertura, creazione all'avvio, letture comode
"""
from .connessione import apri, inizializza, tutte, una
from .migrazioni import MIGRAZIONI
from .schema import SCHEMA
