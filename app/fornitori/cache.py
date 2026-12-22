"""Cache su disco dei dati lenti dei fornitori (bilanci SEC e Yahoo, titoli simili, profili).

Sta in un file a parte (`cache-fornitori.db`, accanto al database dei dati) e non contiene niente del portafoglio: si può
cancellare in qualsiasi momento, l'app lo ricrea e rifà le richieste. Non deve mai rompere niente: ogni errore del file
vale come «non c'è in cache»."""
from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path


class CacheDisco:
    def __init__(self, percorso: Path | str) -> None:
        self.percorso = Path(percorso)
        self._pronta = False

    def _apri(self) -> sqlite3.Connection:
        self.percorso.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(self.percorso, timeout=5)
        if not self._pronta:
            try:
                con.execute("CREATE TABLE IF NOT EXISTS cache (chiave TEXT PRIMARY KEY, istante REAL NOT NULL, valore TEXT NOT NULL)")
                con.commit()
            except sqlite3.Error:
                con.close()                 # un file rotto non deve restare aperto
                raise
            self._pronta = True
        return con

    def leggi(self, chiave: str, durata: float) -> tuple[bool, object]:
        """(True, valore) se c'è un dato più recente di `durata` secondi, altrimenti (False, None). Il valore può essere None."""
        try:
            con = self._apri()
            try:
                r = con.execute("SELECT istante, valore FROM cache WHERE chiave = ?", (chiave,)).fetchone()
            finally:
                con.close()
            if r and time.time() - r[0] < durata:
                return True, json.loads(r[1])
        except (sqlite3.Error, OSError, ValueError):
            pass
        return False, None

    def scrivi(self, chiave: str, valore: object) -> None:
        try:
            testo = json.dumps(valore)
            con = self._apri()
            try:
                con.execute("INSERT OR REPLACE INTO cache (chiave, istante, valore) VALUES (?, ?, ?)", (chiave, time.time(), testo))
                con.commit()
            finally:
                con.close()
        except (sqlite3.Error, OSError, TypeError, ValueError):
            pass
