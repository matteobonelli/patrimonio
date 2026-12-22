"""Asset class: l'elenco, i colori e la composizione predefinita di uno strumento.

Ogni strumento può appartenere a più asset class con percentuali (tabella strumenti_classi). Uno strumento
senza righe in quella tabella vale per il 100% nella classe dedotta da `predefinita`.
"""
from __future__ import annotations

ASSET_CLASS = {
    "azioni": "Azioni",
    "obbligazioni": "Obbligazioni",
    "materie_prime": "Materie prime",
    "cripto": "Criptovalute",
    "liquidita": "Liquidità",
}

# Parole nel nome che indicano la classe di un ETF/ETC (in minuscolo).
_PAROLE = (
    (("gold", "oro ", "silver", "argento", "commodit", "physical", "brent", "wti"), "materie_prime"),
    (("overnight", "money market", "€str", "estr", "monetario", "cash"), "liquidita"),
    (("bond", "govt", "treasury", "obblig", "aggregate", "btp", "bund", "corporate"), "obbligazioni"),
)


def predefinita(strumento: dict) -> str:
    """La classe in cui mettere uno strumento quando l'utente non ha indicato la composizione."""
    classe, ruolo = strumento.get("classe") or "", strumento.get("ruolo") or ""
    if classe == "cripto" or ruolo == "cripto":
        return "cripto"
    if classe == "obbligazione" or ruolo == "obbligazioni":
        return "obbligazioni"
    nome = " " + (strumento.get("nome") or "").lower() + " "
    if classe in ("etf", "etc", "etn", "fondo", "materia_prima", "altro") or ruolo in ("emergenza", "lungo_termine"):
        for parole, risultato in _PAROLE:
            if any(p in nome for p in parole):
                return risultato
    if classe == "materia_prima":
        return "materie_prime"
    if classe == "conto_deposito":
        return "liquidita"
    return "azioni"
