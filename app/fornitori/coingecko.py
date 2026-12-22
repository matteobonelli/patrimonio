"""CoinGecko: ricerca delle criptovalute e prezzi di quelle non presenti su Kraken.

Piano Demo (gratuito): 10.000 chiamate al mese, storico limitato agli ultimi 365 giorni.
Per questo i prezzi da CoinGecko si aggiornano ogni 5 minuti e non ogni minuto.
"""
from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import httpx

from ..util import UTC, adesso
from . import Limitatore, Quotazione, numero, richiesta

BASE = "https://api.coingecko.com/api/v3"
NOME = "CoinGecko"
GIORNI_STORICO = 365


class CoinGecko:
    def __init__(self, http: httpx.AsyncClient, chiave: str = "") -> None:
        self.http = http
        self.chiave = chiave
        self._limite = Limitatore(10, 60)

    async def _get(self, percorso: str, **parametri):
        await self._limite.attendi()
        intestazioni = {"x-cg-demo-api-key": self.chiave} if self.chiave else None
        return await richiesta(self.http, NOME, BASE + percorso, params=parametri, headers=intestazioni)

    async def cerca(self, testo: str) -> list[dict]:
        d = await self._get("/search", query=testo)
        monete = d.get("coins") if isinstance(d, dict) else None
        return [
            {"id": m["id"], "nome": m.get("name") or m["id"],
             "sigla": str(m.get("symbol") or "").upper(), "rango": m.get("market_cap_rank")}
            for m in (monete or []) if isinstance(m, dict) and m.get("id")
        ]

    async def quotazioni(self, identificativi: list[str]) -> dict[str, Quotazione]:
        """Prezzo in euro; la "chiusura precedente" è il prezzo di 24 ore prima."""
        if not identificativi:
            return {}
        d = await self._get("/simple/price", ids=",".join(identificativi), vs_currencies="eur",
                            include_24hr_change="true", include_last_updated_at="true")
        quotazioni: dict[str, Quotazione] = {}
        for ident, v in (d or {}).items():
            prezzo = numero(v.get("eur")) if isinstance(v, dict) else None
            if not prezzo or prezzo <= 0:
                continue
            variazione = numero(v.get("eur_24h_change"))
            prec = None
            if variazione is not None and variazione > -100:
                prec = prezzo / (1 + variazione / 100)
            istante = v.get("last_updated_at")
            quotazioni[ident] = Quotazione(prezzo, prec, datetime.fromtimestamp(istante, UTC) if istante else adesso())
        return quotazioni

    async def chiusure(self, identificativo: str, giorni: int) -> dict[str, Decimal]:
        """Chiusure giornaliere (giorno UTC) degli ultimi `giorni` giorni, al massimo 365."""
        giorni = max(2, min(giorni, GIORNI_STORICO))
        d = await self._get(f"/coins/{identificativo}/market_chart", vs_currency="eur",
                            days=giorni, interval="daily")
        chiusure: dict[str, Decimal] = {}
        for istante, valore in (d.get("prices") or []) if isinstance(d, dict) else []:
            momento = datetime.fromtimestamp(istante / 1000, UTC)
            prezzo = numero(valore)
            # Il punto delle 00:00 UTC è la chiusura del giorno precedente; l'ultimo punto è "adesso".
            if (momento.hour, momento.minute) == (0, 0) and prezzo and prezzo > 0:
                chiusure[(momento.date() - timedelta(days=1)).isoformat()] = prezzo
        return chiusure
