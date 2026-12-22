"""Stato di salute delle fonti: errori, avvisi e istantanea da mandare al browser."""
from __future__ import annotations

import logging

from app.config import cfg
from app.db import apri
from app.fornitori import ErroreFornitore
from app.portafoglio import calcoli, extra, regole, storico
from app.sicurezza import accesso, copie
from app.util import (adesso, cambi_aperti, D, da_iso, iso, oggi, ROMA, ultima_chiusura_cambi, ultima_chiusura_usa)
from .costanti import INTERVALLO, INTERVALLO_COINGECKO, INTERVALLO_YAHOO
from .funzioni import prezzi_fermi


log = logging.getLogger("patrimonio")


class StatoMercato:
    """Stato di salute delle fonti: errori, avvisi e istantanea da mandare al browser."""

    def _errore(self, nome: str, e: ErroreFornitore) -> None:
        precedente = self.errori.get(nome)
        self.errori[nome] = {
            "dal": precedente["dal"] if precedente else iso(adesso()),
            "chiave": e.chiave, "limite": e.limite, "messaggio": str(e),
        }
        self.ultimo_errore[nome] = {"quando": iso(adesso()), "messaggio": str(e)}
        if not precedente:
            log.warning("%s", e)

    def _ok(self, nome: str) -> None:
        self.ultimo_ok[nome] = iso(adesso())
        if self.errori.pop(nome, None):
            log.warning("%s di nuovo raggiungibile", nome)

    def salute(self, posizioni: list[dict], cambi: dict) -> list[dict]:
        """Per ogni fonte in uso: se è attiva, quando ha risposto l'ultima volta e l'ultimo errore.
        Sono dati in memoria: dopo un riavvio si riempiono al primo aggiornamento."""
        aperte = [p for p in posizioni if not p["chiusa"]]
        usate = {p["fonte"] for p in aperte}
        estere = bool(cambi)
        fonti = [("Finnhub", self.finnhub.attivo, "finnhub" in usate, "Azioni ed ETF USA"),
                 ("Yahoo Finance", self.yahoo.attivo, "yahoo" in usate, "ETF e azioni europee"),
                 ("Kraken", True, "kraken" in usate, "Criptovalute"),
                 ("CoinGecko", True, "coingecko" in usate, "Criptovalute minori"),
                 ("Twelve Data", self.twelvedata.attivo, estere, "Cambi in tempo reale"),
                 ("BCE", True, estere, "Cambio giornaliero")]
        esito = []
        for nome, attiva, usata, uso in fonti:
            if not usata and not self.errori.get(nome):
                continue
            esito.append({"nome": nome, "uso": uso, "attiva": bool(attiva),
                          "ultimo_ok": self.ultimo_ok.get(nome), "errore": self.errori.get(nome),
                          "ultimo_errore": self.ultimo_errore.get(nome)})
        return esito

    def avvisi(self) -> list[dict]:
        avvisi = []
        for nome, e in self.errori.items():
            ora = da_iso(e["dal"]).astimezone(ROMA).strftime("%H:%M")
            if e["chiave"]:
                testo = f"{nome}: chiave API non valida. Controlla il file .env e riavvia l'app."
            elif e["limite"]:
                testo = f"{nome}: raggiunto il limite di richieste del piano gratuito alle {ora}. Riprovo più tardi."
            else:
                testo = f"{nome} non raggiungibile dalle {ora}. Riprovo da solo; intanto vedi l'ultimo dato con il suo orario."
            avvisi.append({"fonte": nome, "testo": testo})
        return avvisi

    def contesto(self) -> calcoli.Contesto:
        ora = adesso()
        return calcoli.Contesto(
            ora=ora, oggi=oggi(), aperto=bool(self.aperto),
            ultima_chiusura=ultima_chiusura_usa(ora),
            soglia_azioni=max(calcoli.SOGLIA_RITARDO, 2 * self.intervallo_azioni + 30),
            cambi_aperti=cambi_aperti(ora), ultima_chiusura_cambi=ultima_chiusura_cambi(ora),
            soglia_cambi=2 * self.intervallo_cambi + 60, cambi_live=self.twelvedata.attivo,
        )

    def istantanea(self) -> dict:
        with apri() as con:
            ctx = self.contesto()
            dati = calcoli.panoramica(con, ctx)
            dati["password_impostata"] = accesso.impostata(con)
            dati["copia_esterna"] = copie.stato_esterna(con)
            # Dal 29/11/2026 la panoramica non calcola più allocazione per ruolo, obiettivi di risparmio, costi, imposte,
            # liquidità ferma, proiezione, prova di stress, ribilanciamento vecchio e promemoria: nessuna schermata li mostrava.
            # Degli avvisi resta quello di pareggio delle azioni singole (stop e target non si usano più).
            dati["avvisi_prezzo"] = regole.avvisi_pareggio(con, dati["posizioni"], regole.leggi_impostazioni(con))
            extra.aggiungi_alla_panoramica(con, dati, ctx.oggi)
            # Con un totale parziale il confronto con i giorni passati non avrebbe senso.
            dati["variazioni_periodo"] = [] if dati["parziale"] else storico.variazioni(con, D(dati["totale"]), ctx.oggi)
        fonti ={p["fonte"] for p in dati["posizioni"] if not p["chiusa"]}
        avvisi = self.avvisi()
        fermi = prezzi_fermi(dati["posizioni"], ora_attuale := adesso())
        if fermi:
            nomi = ", ".join(f"{f['nome']}" + (f" ({f['giorni']} giorni)" if f["giorni"] else "") for f in fermi)
            avvisi.append({"fonte": "Prezzi fermi", "testo": f"Prezzo non aggiornato: {nomi}. "
                           "Controlla la sezione Dati → Salute delle fonti."})
        dati["salute"] = {"fonti": self.salute(dati["posizioni"], dati.get("cambi") or {}), "prezzi_fermi": fermi,
                          "ora": iso(ora_attuale)}
        if "finnhub" in fonti and not self.finnhub.attivo:
            avvisi.append({"fonte": "Finnhub", "testo": "Manca la chiave Finnhub nel file .env: "
                           "i prezzi di azioni ed ETF non possono essere aggiornati."})
        if "yahoo" in fonti and not self.yahoo.attivo:
            avvisi.append({"fonte": "Yahoo Finance", "testo": "Yahoo Finance è disattivato nel file .env "
                           "(YAHOO_ATTIVO): i prezzi dei titoli europei non vengono aggiornati."})
        dati.update(
            revisione=self.revisione,
            mercato={"aperto": bool(self.aperto), "sessione": self.sessione,
                     "festivita": self.festivita, "stato_da": self.stato_da},
            avvisi=avvisi,
            chiavi={"finnhub": self.finnhub.attivo, "twelvedata": self.twelvedata.attivo,
                    "coingecko": bool(cfg.coingecko_key), "yahoo": self.yahoo.attivo},
            frequenze={"azioni": self.intervallo_azioni, "europa": INTERVALLO_YAHOO, "cripto": INTERVALLO,
                       "cripto_coingecko": INTERVALLO_COINGECKO, "cambi": self.intervallo_cambi},
            ricostruzione=self.ricostruzione,
            copie=copie.stato(),
            annulla_eliminazioni=True,     # il server sa rimettere le righe eliminate

            ultimo_aggiornamento=iso(self.ultimo_aggiornamento),
            rete_locale=cfg.rete_locale,
        )
        return dati

