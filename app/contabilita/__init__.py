"""Contabilità per comparti e casse (versione 27 dei dati).

  classi.py         asset class e composizione predefinita degli strumenti
  obbligazioni.py   rateo, convenzioni dei giorni, date delle cedole
  struttura.py      comparti, casse, aggregazioni e perimetri di analisi
  motore.py         ricostruzione cronologica di posizioni, casse e flussi; valorizzazione giornaliera
  indicatori.py     TWRR, MWRR, profitto/perdita, carico, plusvalenze, allocazione per periodo
  qualita.py        controlli sulla qualità dei dati e segnalazioni
  fisco.py          tasse stimate: plus/minus per anno e comparto, zainetto, bollo
  ribilancia.py     motore di ribilanciamento sugli obiettivi per strumento
"""
