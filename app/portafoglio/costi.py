"""Lettura del costo annuo dei fondi (TER) scritto nella modifica dello strumento.

Il riepilogo dei costi e delle commissioni pagate è stato tolto il 30/11/2026 (nessuna schermata lo mostrava)."""
from __future__ import annotations

from decimal import Decimal

from app.util import ErroreDati, dec, testo_dec

TER_MASSIMO = Decimal("10")      # oltre il 10% l'anno è quasi certamente un errore di battitura


def leggi_ter(dati: dict) -> str:
    """Il TER scritto dall'utente (in %, per esempio «0,19»); stringa vuota se non indicato."""
    ter = dec(dati.get("ter"), "Costo annuo (TER)", obbligatorio=False, non_negativo=True)
    if ter is None:
        return ""
    if ter > TER_MASSIMO:
        raise ErroreDati("Costo annuo (TER): di solito è sotto l'1%; scrivilo in percentuale, per esempio 0,19")
    return testo_dec(ter)

