"""Cambi di riferimento della BCE, letti tramite Frankfurter (nessuna chiave).

La BCE pubblica un cambio al giorno, nei giorni lavorativi, verso le 16:00.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import httpx

from . import Limitatore, numero, richiesta

BASE = "https://api.frankfurter.dev/v1"
NOME = "BCE"


class Bce:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http
        self._limite = Limitatore(20, 60)

    async def intervallo(self, dal: date, al: date, valute: list[str]) -> dict[str, dict[str, Decimal]]:
        """Cambi {aaaa-mm-gg: {VALUTA: unità per 1 euro}} per i giorni pubblicati nell'intervallo."""
        if not valute:
            return {}
        await self._limite.attendi()
        d = await richiesta(self.http, NOME, f"{BASE}/{dal.isoformat()}..{al.isoformat()}",
                            params={"base": "EUR", "symbols": ",".join(sorted(valute))})
        risultato: dict[str, dict[str, Decimal]] = {}
        for giorno, tassi in (d.get("rates") or {}).items() if isinstance(d, dict) else []:
            validi = {v: numero(t) for v, t in tassi.items()}
            validi = {v: t for v, t in validi.items() if t and t > 0}
            if validi:
                risultato[giorno] = validi
        return risultato
