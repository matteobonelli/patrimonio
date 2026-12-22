"""Dati inventati per provare l'app: `python avvia.py --demo`.

Passano dalle stesse richieste dell'interfaccia, quindi con gli stessi controlli. Il file dei
dati è in `dati/demo/`, in una cartella a parte: copie e cache non si mescolano con quelle vere.
"""
from __future__ import annotations

import shutil
import warnings
from datetime import date, timedelta

from .config import RADICE, cfg
from .db import apri
from .util import oggi

CARTELLA = RADICE / "dati" / "demo"
MESI = 12

#: Spese di ogni mese: (giorno, importo, descrizione, categoria).
SPESE = (
    (2, 650, "Affitto", "Casa"),
    (5, 64, "Luce e gas", "Bollette"),
    (7, 92, "Spesa al supermercato", "Spesa"),
    (10, 35, "Abbonamento treno", "Trasporti"),
    (12, 48, "Cena fuori", "Ristoranti"),
    (15, 87, "Spesa al supermercato", "Spesa"),
    (18, 13, "Abbonamento video", "Abbonamenti"),
    (21, 105, "Spesa al supermercato", "Spesa"),
    (24, 60, "Palestra e tempo libero", "Svago"),
)

#: (classe, nome, prezzo di un anno fa, prezzo di oggi, quantità comprata subito, ogni mese)
TITOLI = (
    ("etf", "ETF Azionario Mondo (demo)", 92.0, 106.5, 30, 2),
    ("etf", "ETF Obbligazionario Euro (demo)", 48.0, 49.4, 25, 1),
    ("azione", "Azienda Alfa (demo)", 37.0, 44.8, 20, 0),
    ("cripto", "Moneta digitale (demo)", 41000.0, 52000.0, 0.02, 0),
    ("obbligazione", "Titolo di Stato 2031 (demo)", 98.0, 101.2, 2000, 0),
)


def _mese(indietro: int, giorno: int) -> date:
    """Il `giorno` del mese di `indietro` mesi fa."""
    n = oggi().year * 12 + oggi().month - 1 - indietro
    return date(n // 12, n % 12 + 1, giorno)


def prepara() -> None:
    """Rifà da capo i dati dimostrativi e punta l'app su quelli, senza chiedere prezzi a nessuno."""
    cfg.percorso_db = CARTELLA / "demo.db"
    cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
    cfg.yahoo_attivo = False
    shutil.rmtree(CARTELLA, ignore_errors=True)
    _semina()


def _semina() -> None:
    with warnings.catch_warnings():      # avviso di libreria, inutile a chi prova l'app
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient
    from .main import app

    with TestClient(app, base_url="http://localhost", client=("127.0.0.1", 50000)) as client:
        def invia(percorso: str, corpo: dict, metodo: str = "POST") -> dict:
            risposta = client.request(metodo, percorso, json=corpo)
            if risposta.status_code >= 400:
                raise RuntimeError(f"Dati dimostrativi: {percorso} ha risposto {risposta.text}")
            return risposta.json()

        def movimento(conto: int, tipo: str, giorno: date, importo: float, descrizione: str, categoria: str) -> None:
            if giorno <= oggi():
                invia("/api/movimenti", {"conto_id": conto, "tipo": tipo, "data": giorno.isoformat(),
                                         "importo": str(importo), "descrizione": descrizione, "categoria": categoria})

        conti = {nome: invia("/api/conti", {"nome": nome, "tipo": tipo, "saldo": saldo, **altro})["id"]
                 for nome, tipo, saldo, altro in (
                     ("Conto corrente", "conto_corrente", "3200", {}),
                     ("Conto deposito", "conto_deposito", "6000", {"tasso": "2,5"}),
                     ("Contanti", "contanti", "120", {}))}
        corrente, deposito = conti["Conto corrente"], conti["Conto deposito"]
        for indietro in range(MESI, -1, -1):
            movimento(corrente, "entrata", _mese(indietro, 1), 2100, "Stipendio", "Stipendio")
            for giorno, importo, descrizione, categoria in SPESE:
                # un po' di differenza da un mese all'altro, sempre uguale a ogni avvio
                scarto = 0 if categoria in ("Casa", "Abbonamenti") else (indietro * 7 + giorno) % 23 - 11
                movimento(corrente, "uscita", _mese(indietro, giorno), importo + scarto, descrizione, categoria)

        strumenti = []
        for classe, nome, prima, adesso_, subito, ogni_mese in TITOLI:
            prezzi = [round(prima + (adesso_ - prima) * (MESI - i) / MESI + (adesso_ - prima) * (0.3 if i % 3 == 1 else 0), 2)
                      for i in range(MESI, 0, -1)]
            acquisto = {"data": _mese(MESI, 1).isoformat(), "quantita": str(subito or ogni_mese), "prezzo": str(prezzi[0]),
                        "commissioni": "2"}
            ident = invia("/api/posizioni", {
                "strumento": {"classe": classe, "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                "operazione": acquisto, "prezzo_manuale": {"prezzo": str(adesso_)}})["id"]
            strumenti.append(ident)
            for passo, prezzo in enumerate(prezzi):
                indietro = MESI - passo
                invia(f"/api/strumenti/{ident}/prezzi", {"prezzo": str(prezzo), "data": _mese(indietro, 1).isoformat()})
                if ogni_mese and passo:
                    invia("/api/operazioni", {"strumento_id": ident, "tipo": "acquisto", "quantita": str(ogni_mese),
                                              "data": _mese(indietro, 1).isoformat(), "prezzo": str(prezzo),
                                              "commissioni": "2"})

        invia("/api/v2/obiettivi", {"perimetro": "tutto", "pac_mensile": "300",
                                    "obiettivi": dict(zip(strumenti, ("55", "25", "8", "5", "7")))}, "PUT")
        tra_un_mese = _mese(-1, 1).isoformat()
        invia("/api/v2/ricorrenti", {"tipo": "entrata", "conto_id": corrente, "importo": "2100",
                                     "descrizione": "Stipendio", "prossima": tra_un_mese})
        invia("/api/v2/spese-previste", {"nome": "Assicurazione auto", "importo": "480", "gia_da_parte": "200",
                                         "data": _mese(-5, 15).isoformat(), "conto_id": deposito, "ripeti": "annuale"})
        invia("/api/v2/promemoria", {"titolo": "Controllare le bollette", "data": (oggi() + timedelta(days=3)).isoformat(),
                                     "ripeti": ""})

    with apri() as con:
        # I conti nascono «oggi»: il saldo di partenza va prima del primo movimento.
        con.execute("UPDATE movimenti SET data = ? WHERE tipo = 'saldo_iniziale'", (_mese(MESI, 1).isoformat(),))
        # Lo storico scritto durante il riempimento è parziale: lo ricostruisce l'app all'avvio.
        con.execute("DELETE FROM storico")
