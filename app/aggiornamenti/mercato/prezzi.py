"""Scarica i prezzi dalle varie fonti: azioni USA, Yahoo, borse europee, Kraken e CoinGecko."""
from __future__ import annotations

import math
from datetime import datetime, timedelta

from app.db import apri, tutte
from app.fornitori import ErroreFornitore
from app.util import (adesso, borsa_aperta, da_iso, ErroreDati, iso, testo_dec, ultima_chiusura_borsa, ultima_chiusura_usa)
from .costanti import INTERVALLO, INTERVALLO_COINGECKO, INTERVALLO_YAHOO, LOTTO_AZIONI, MAI, suffisso
from .funzioni import salva_errore_prezzo, salva_prezzo


class PrezziMercato:
    """Scarica i prezzi dalle varie fonti: azioni USA, Yahoo, borse europee, Kraken e CoinGecko."""

    async def _aggiorna_azioni(self, ora: datetime, strumenti: list[dict], forzato: bool) -> None:
        self.intervallo_azioni = INTERVALLO * max(1, math.ceil(len(strumenti) / LOTTO_AZIONI))
        if not strumenti or not self.finnhub.attivo:
            return
        if self.aperto:
            # A rotazione: con più di 45 titoli l'intervallo si allunga da solo.
            n = len(strumenti)
            inizio = self._indice_azioni % n
            lotto = [strumenti[(inizio + i) % n] for i in range(min(n, LOTTO_AZIONI))]
            self._indice_azioni = (inizio + len(lotto)) % n
        else:
            # A mercato chiuso serve la chiusura definitiva: si scarica una volta dopo la
            # chiusura (con qualche minuto di margine) e poi ogni mezz'ora.
            definitiva = ultima_chiusura_usa(ora) + timedelta(minutes=10)
            with apri() as con:
                scaricati = {r["strumento_id"]: da_iso(r["ora_scaricamento"]) for r in tutte(
                    con, "SELECT strumento_id, ora_scaricamento FROM prezzi_attuali WHERE prezzo IS NOT NULL")}
            limite = min(definitiva, ora - timedelta(seconds=90))
            lotto = [s for s in strumenti if scaricati.get(s["id"], MAI) < limite]
            if not lotto and (forzato or ora >= self._prossimo.get("azioni_chiuso", MAI)):
                lotto = list(strumenti)
            if lotto and all(s["id"] in scaricati for s in lotto):
                self._prossimo["azioni_chiuso"] = ora + timedelta(minutes=30)
            lotto = lotto[:LOTTO_AZIONI]
        for s in lotto:
            try:
                q = await self.finnhub.quotazione(s["simbolo"])
            except ErroreFornitore as e:
                self._errore("Finnhub", e)
                return
            self._ok("Finnhub")
            with apri() as con:
                if q:
                    salva_prezzo(con, s["id"], q, bool(self.aperto))
                else:
                    salva_errore_prezzo(con, s["id"], "Finnhub non fornisce un prezzo per questo simbolo")

    async def _aggiorna_yahoo(self, ora: datetime, strumenti: list[dict], forzato: bool) -> None:
        """Titoli europei: ogni 5 minuti a borsa aperta, poi una volta dopo la chiusura."""
        if not strumenti or not self.yahoo.attivo:
            return
        with apri() as con:
            scaricati = {r["strumento_id"]: da_iso(r["ora_scaricamento"]) for r in tutte(
                con, "SELECT strumento_id, ora_scaricamento FROM prezzi_attuali WHERE prezzo IS NOT NULL")}
        lotto = []
        for s in strumenti:
            ultimo = scaricati.get(s["id"], MAI)
            if forzato or ultimo == MAI:
                lotto.append(s)
            elif borsa_aperta(s["simbolo"], ora):
                if ora - ultimo >= timedelta(seconds=INTERVALLO_YAHOO - 5):
                    lotto.append(s)
            else:
                # Chiusura definitiva: scaricata una volta qualche minuto dopo la fine della seduta.
                definitiva = ultima_chiusura_borsa(s["simbolo"], ora) + timedelta(minutes=10)
                if ultimo < min(definitiva, ora - timedelta(seconds=INTERVALLO_YAHOO - 5)):
                    lotto.append(s)
        for s in lotto:
            try:
                d = await self.yahoo.dettagli(s["simbolo"])
            except ErroreFornitore as e:
                if e.non_trovato:
                    with apri() as con:
                        salva_errore_prezzo(con, s["id"], "Yahoo Finance non ha un prezzo per questo simbolo")
                    continue
                self._errore("Yahoo Finance", e)
                return
            self._ok("Yahoo Finance")
            with apri() as con:
                if d.valuta != s["valuta"]:
                    # Mai mescolare valute: un prezzo in un'altra valuta darebbe un valore sbagliato.
                    salva_errore_prezzo(con, s["id"], f"Yahoo Finance quota questo simbolo in {d.valuta}, "
                                                      f"non in {s['valuta']}")
                else:
                    salva_prezzo(con, s["id"], d.quotazione, borsa_aperta(s["simbolo"], ora))

    async def _aggiorna_europei(self, ora: datetime, strumenti: list[dict], forzato: bool) -> None:
        """Quotazione europea dei titoli USA (es. Francoforte): serve a mercato USA chiuso, quindi si
        scarica solo allora, con la stessa cadenza dei titoli europei."""
        strumenti = [s for s in strumenti if s.get("simbolo_eu")]
        if not strumenti or not self.yahoo.attivo or (self.aperto and not forzato):
            return
        with apri() as con:
            scaricati = {r["strumento_id"]: da_iso(r["ora_scaricamento"]) for r in tutte(
                con, "SELECT strumento_id, ora_scaricamento FROM prezzi_europei WHERE prezzo IS NOT NULL")}
        lotto = []
        for s in strumenti:
            ultimo, sim = scaricati.get(s["id"], MAI), s["simbolo_eu"]
            if forzato or ultimo == MAI:
                lotto.append(s)
            elif borsa_aperta(sim, ora):
                if ora - ultimo >= timedelta(seconds=INTERVALLO_YAHOO - 5):
                    lotto.append(s)
            elif ultimo < min(ultima_chiusura_borsa(sim, ora) + timedelta(minutes=10),
                              ora - timedelta(seconds=INTERVALLO_YAHOO - 5)):
                lotto.append(s)
        for s in lotto:
            try:
                d = await self.yahoo.dettagli(s["simbolo_eu"])
            except ErroreFornitore as e:
                if e.non_trovato:
                    with apri() as con:
                        con.execute("""INSERT INTO prezzi_europei (strumento_id, errore) VALUES (?, ?)
                                       ON CONFLICT(strumento_id) DO UPDATE SET errore = excluded.errore""",
                                    (s["id"], "Yahoo Finance non ha un prezzo per questa quotazione europea"))
                    continue
                self._errore("Yahoo Finance", e)
                return
            self._ok("Yahoo Finance")
            with apri() as con:
                if d.valuta != "EUR":
                    con.execute("""INSERT INTO prezzi_europei (strumento_id, errore) VALUES (?, ?)
                                   ON CONFLICT(strumento_id) DO UPDATE SET errore = excluded.errore""",
                                (s["id"], f"La quotazione europea è in {d.valuta}, non in EUR"))
                else:
                    con.execute("""
                        INSERT INTO prezzi_europei (strumento_id, prezzo, ora_quotazione, ora_scaricamento, errore)
                        VALUES (?, ?, ?, ?, NULL)
                        ON CONFLICT(strumento_id) DO UPDATE SET prezzo = excluded.prezzo,
                            ora_quotazione = excluded.ora_quotazione, ora_scaricamento = excluded.ora_scaricamento,
                            errore = NULL""",
                        (s["id"], testo_dec(d.quotazione.prezzo), iso(d.quotazione.ora), iso(adesso())))

    async def scegli_quotazione_europea(self, nome: str, simbolo: str = "") -> dict | None:
        """La borsa tedesca o austriaca (in euro) con lo scambio più recente per un titolo USA.
        Restituisce {simbolo, borsa, ora} oppure None se nessuna ha scambiato negli ultimi 7 giorni."""
        if not self.yahoo.attivo:
            raise ErroreDati("Yahoo Finance è disattivato nel file .env (YAHOO_ATTIVO).", "yahoo_spento")
        try:
            trovati = await self.yahoo.cerca(nome)
            if simbolo:
                trovati += [r for r in await self.yahoo.cerca(simbolo) if r not in trovati]
            if not any(suffisso(r["simbolo"]) in ("DE", "F", "MU", "SG", "DU", "BE", "HM", "HA") for r in trovati):
                # Le borse tedesche spesso chiamano il titolo «Nome Ltd/Inc/Corp»: un nome corto non basta.
                for forma in ("Limited", "Inc", "Corp"):
                    trovati += [r for r in await self.yahoo.cerca(f"{nome} {forma}") if r not in trovati]
        except ErroreFornitore as e:
            raise ErroreDati(f"Ricerca non riuscita: {e}. Riprova tra poco.", "ricerca_non_riuscita") from e
        ordine = ["DE", "F", "MU", "SG", "DU", "BE", "HM", "HA", "VI"]
        candidati = sorted({r["simbolo"] for r in trovati if suffisso(r["simbolo"]) in ordine},
                           key=lambda x: ordine.index(suffisso(x)))[:10]
        migliore = None
        for sim in candidati:
            try:
                d = await self.yahoo.dettagli(sim)
            except ErroreFornitore as e:
                if e.non_trovato:
                    continue
                raise ErroreDati(f"Ricerca non riuscita: {e}. Riprova tra poco.", "ricerca_non_riuscita") from e
            if d.valuta != "EUR" or not d.quotazione.ora or adesso() - d.quotazione.ora > timedelta(days=7):
                continue
            if migliore is None or d.quotazione.ora > migliore["_ora"]:       # a parità vince la prima della lista
                migliore = {"simbolo": sim, "borsa": d.borsa, "ora": iso(d.quotazione.ora), "_ora": d.quotazione.ora}
        if migliore:
            migliore.pop("_ora")
        return migliore

    async def _aggiorna_kraken(self, strumenti: list[dict]) -> None:
        if not strumenti:
            return
        try:
            quotazioni = await self.kraken.quotazioni([s["simbolo"] for s in strumenti])
        except ErroreFornitore as e:
            self._errore("Kraken", e)
            return
        self._ok("Kraken")
        with apri() as con:
            for s in strumenti:
                q = quotazioni.get(s["simbolo"])
                if q:
                    salva_prezzo(con, s["id"], q, True)
                else:
                    salva_errore_prezzo(con, s["id"], "Coppia non più disponibile su Kraken")

    async def _aggiorna_coingecko(self, ora: datetime, strumenti: list[dict], forzato: bool) -> None:
        if not strumenti:
            return
        with apri() as con:
            noti = {r["strumento_id"] for r in tutte(
                con, "SELECT strumento_id FROM prezzi_attuali WHERE prezzo IS NOT NULL")}
        nuovi = any(s["id"] not in noti for s in strumenti)
        if not (forzato or nuovi or ora >= self._prossimo.get("coingecko", MAI)):
            return
        self._prossimo["coingecko"] = ora + timedelta(seconds=INTERVALLO_COINGECKO - 5)
        try:
            quotazioni = await self.coingecko.quotazioni([s["simbolo"] for s in strumenti])
        except ErroreFornitore as e:
            self._errore("CoinGecko", e)
            return
        self._ok("CoinGecko")
        with apri() as con:
            for s in strumenti:
                q = quotazioni.get(s["simbolo"])
                if q:
                    salva_prezzo(con, s["id"], q, True)
                else:
                    salva_errore_prezzo(con, s["id"], "CoinGecko non fornisce un prezzo per questa moneta")

