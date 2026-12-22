"""Invio dei dati al browser: chi è collegato e come si avvisa che qualcosa è cambiato."""
from __future__ import annotations

import logging

import asyncio
import json



log = logging.getLogger("patrimonio")


class DiffusioneMercato:
    """Invio dei dati al browser: chi è collegato e come si avvisa che qualcosa è cambiato."""

    def abbona(self) -> asyncio.Queue:
        coda: asyncio.Queue = asyncio.Queue(maxsize=1)
        self.abbonati.add(coda)
        return coda

    def ferma_flussi(self) -> None:
        """Alla chiusura dell'app: fa terminare subito i flussi verso i browser collegati."""
        self.in_chiusura = True
        for coda in list(self.abbonati):
            if coda.full():
                try:
                    coda.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            coda.put_nowait(None)

    def disabbona(self, coda: asyncio.Queue) -> None:
        self.abbonati.discard(coda)

    async def pubblica(self) -> None:
        """Invia la fotografia aggiornata a tutti i browser collegati."""
        if not self.abbonati or self.in_chiusura:
            return
        try:
            testo = json.dumps(self.istantanea(), ensure_ascii=False)
        except Exception:
            log.exception("Impossibile preparare i dati per il browser")
            return
        for coda in list(self.abbonati):
            if coda.full():
                try:
                    coda.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            coda.put_nowait(testo)

