"""Configurazione letta dal file .env (mai inviata al browser)."""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

RADICE = Path(__file__).resolve().parent.parent
load_dotenv(RADICE / ".env")


def _vero(nome: str) -> bool:
    return os.getenv(nome, "").strip().lower() in ("1", "true", "vero", "si", "sì", "yes", "on")


def _intero(nome: str, predefinito: int) -> int:
    try:
        return int(os.getenv(nome, "").strip() or predefinito)
    except ValueError:
        return predefinito


class _Config:
    def __init__(self) -> None:
        self.finnhub_key = os.getenv("FINNHUB_API_KEY", "").strip()
        self.twelvedata_key = os.getenv("TWELVEDATA_API_KEY", "").strip()
        self.coingecko_key = os.getenv("COINGECKO_API_KEY", "").strip()
        # SEC EDGAR non vuole una chiave ma un User-Agent che dichiari chi chiede i dati; vuoto = nome generico dell'app.
        self.sec_user_agent = os.getenv("SEC_USER_AGENT", "").strip()
        # Yahoo Finance (titoli europei) è acceso salvo YAHOO_ATTIVO=0 nel file .env.
        self.yahoo_attivo = os.getenv("YAHOO_ATTIVO", "1").strip().lower() not in ("0", "false", "falso", "no", "off")
        self.porta = _intero("PORTA", 8000)
        self.rete_locale = _vero("CONSENTI_RETE_LOCALE")
        self.percorso_db = RADICE / "dati" / "patrimonio.db"
        self.cartella_web = RADICE / "web"


cfg = _Config()
