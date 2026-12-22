"""Paese e settore delle posizioni compilati da soli: dalle società (Yahoo) per le azioni, dal nome per ETF, ETC e cripto."""
from __future__ import annotations

import re

PAESI = {
    "United States": "Stati Uniti", "Canada": "Canada", "Australia": "Australia", "Japan": "Giappone", "China": "Cina",
    "Italy": "Italia", "Germany": "Germania", "France": "Francia", "United Kingdom": "Regno Unito",
    "Netherlands": "Paesi Bassi", "Switzerland": "Svizzera", "Spain": "Spagna", "Ireland": "Irlanda",
    "Taiwan": "Taiwan", "South Korea": "Corea del Sud", "India": "India", "Israel": "Israele", "Brazil": "Brasile",
    "Hong Kong": "Hong Kong", "Singapore": "Singapore", "Sweden": "Svezia", "Denmark": "Danimarca",
}
SETTORI = {
    "Technology": "Tecnologia", "Financial Services": "Finanza", "Healthcare": "Sanità", "Energy": "Energia",
    "Consumer Cyclical": "Beni di consumo", "Consumer Defensive": "Beni di consumo", "Industrials": "Industria",
    "Real Estate": "Immobiliare", "Basic Materials": "Materie prime", "Utilities": "Servizi di pubblica utilità",
    "Communication Services": "Comunicazioni",
}


def da_yahoo(paese: str, settore: str) -> tuple[str, str]:
    return PAESI.get(paese, paese), SETTORI.get(settore, settore)


def dal_nome(nome: str, classe: str) -> tuple[str, str]:
    """Paese e settore di un fondo, di un ETC o di una cripto, dedotti dal nome; ('', '') se non è chiaro."""
    n = nome.lower()
    if classe == "cripto":
        return "Mondo", "Criptovalute"
    if re.search(r"gold|silver|oro\b|physical", n):
        return "Mondo", "Materie prime"
    if re.search(r"overnight|money market|monetario|bond|govt|gov |aggregate|obblig|treasury", n):
        return ("Europa" if re.search(r"euro|€|eur\b|govt", n) else "Mondo"), "Obbligazioni"
    if re.search(r"s&p ?500", n):
        return "Stati Uniti", "Diversificato"
    if re.search(r"world|global|all-cap|acwi|msci", n):
        return "Mondo", "Diversificato"
    if re.search(r"emerging", n):
        return "Mercati emergenti", "Diversificato"
    if re.search(r"europe|stoxx", n):
        return "Europa", "Diversificato"
    return "", ""
