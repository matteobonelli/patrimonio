"""La classe Mercato, composta dalle sei parti di questa cartella."""
from __future__ import annotations

import asyncio
from datetime import date, datetime

import httpx

from app.config import cfg
from app.fornitori.bce import Bce
from app.fornitori.cache import CacheDisco
from app.fornitori.coingecko import CoinGecko
from app.fornitori.finnhub import Finnhub
from app.fornitori.kraken import Kraken
from app.fornitori.sec import Sec
from app.fornitori.twelvedata import TwelveData
from app.fornitori.yahoo import Yahoo
from app.rischio_e_timing import timing
from app.util import mercato_usa_aperto
from .costanti import INTERVALLO, INTERVALLO_CAMBI_MINIMO
from .stato import StatoMercato
from .diffusione import DiffusioneMercato
from .ciclo import CicloMercato
from .prezzi import PrezziMercato
from .cambi import CambiMercato
from .ricerca import RicercaMercato


class Mercato(StatoMercato, DiffusioneMercato, CicloMercato, PrezziMercato, CambiMercato, RicercaMercato):
    """Il mercato: tiene insieme le fonti dei prezzi e, grazie alle sei parti sotto, sa aggiornare
    prezzi e cambi, cercare titoli e avvisare il browser. Qui c'è solo l'avvio: il resto sta nei file vicini."""

    def __init__(self, http: httpx.AsyncClient) -> None:
        self.finnhub = Finnhub(http, cfg.finnhub_key)
        cache = CacheDisco(cfg.percorso_db.parent / "cache-fornitori.db")     # accanto al database in uso (anche per una copia di prova)
        self.sec = Sec(http, cfg.sec_user_agent, cache)
        self.twelvedata = TwelveData(http, cfg.twelvedata_key)
        self.kraken = Kraken(http)
        self.coingecko = CoinGecko(http, cfg.coingecko_key)
        self.bce = Bce(http)
        self.yahoo = Yahoo(http, cfg.yahoo_attivo, cache)

        self.aperto = mercato_usa_aperto()
        self.sessione: str | None = None
        self.festivita: str | None = None
        self.stato_da = "orario"

        self.errori: dict[str, dict] = {}
        self._benchmark: dict | None = None
        self.archivio_timing = timing.Archivio()
        self._chiusure_in_corso: asyncio.Task | None = None
        self.ultimo_ok: dict[str, str] = {}
        self.ultimo_errore: dict[str, dict] = {}
        self.abbonati: set[asyncio.Queue] = set()
        self.in_chiusura = False
        self.revisione = 0
        self.ricostruzione: dict = {"stato": "in_attesa"}
        self.intervallo_azioni = INTERVALLO
        self.intervallo_cambi = INTERVALLO_CAMBI_MINIMO
        self.ultimo_aggiornamento: datetime | None = None

        self._prossimo: dict[str, datetime] = {}
        self._indice_azioni = 0
        self._sveglia = asyncio.Event()
        self._forzato = False
        self._ultima_forzatura = 0.0
        # Aggiornamento giornaliero del valore equo (stime, multipli, forchette): giorno dell'ultimo riuscito e prossimo tentativo.
        self._valore_equo_giorno: date | None = None
        self._valore_equo_riprova = 0.0
        self._valore_equo_compito: asyncio.Task | None = None
