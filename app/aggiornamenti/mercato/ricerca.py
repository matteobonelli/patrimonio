"""Ricerca di titoli e cripto per nome o sigla, e verifica di un prezzo."""
from __future__ import annotations

from app.fornitori import ErroreFornitore, Quotazione
from app.util import ErroreDati
from .costanti import BORSE, EUROPEE, ISIN, NOTA_YAHOO, suffisso


class RicercaMercato:
    """Ricerca di titoli e cripto per nome o sigla, e verifica di un prezzo."""

    async def verifica_prezzo(self, fonte: str, simbolo: str, valuta: str | None = None) -> Quotazione | None:
        """Scarica subito il prezzo di uno strumento (None se il fornitore non lo ha)."""
        if fonte == "finnhub":
            return await self.finnhub.quotazione(simbolo)
        if fonte == "yahoo":
            try:
                d = await self.yahoo.dettagli(simbolo)
            except ErroreFornitore as e:
                if e.non_trovato:
                    return None
                raise
            if valuta and d.valuta != valuta:
                raise ErroreDati(f"Su Yahoo Finance {simbolo} è quotato in {d.valuta}, non in {valuta}. "
                                 "Torna alla ricerca e sceglilo di nuovo.", "valuta_diversa")
            return d.quotazione
        if fonte == "kraken":
            return (await self.kraken.quotazioni([simbolo])).get(simbolo)
        if fonte == "coingecko":
            return (await self.coingecko.quotazioni([simbolo])).get(simbolo)
        return None

    async def cerca_titoli(self, testo: str) -> dict:
        """Azioni ed ETF per ticker, nome o ISIN."""
        if not self.finnhub.attivo:
            raise ErroreDati("Per cercare azioni ed ETF serve la chiave Finnhub nel file .env (vedi README). "
                             "Nel frattempo puoi inserire lo strumento con prezzo manuale.", "chiave_mancante")
        cercato = testo.strip().upper()
        isin = cercato if ISIN.match(cercato) else ""
        try:
            usa = await self.finnhub.cerca(testo, "US")
        except ErroreFornitore as e:
            raise ErroreDati(f"Ricerca non riuscita: {e}. Riprova tra poco.", "ricerca_non_riuscita") from e
        try:
            tutti = await self.finnhub.cerca(testo)
        except ErroreFornitore:
            tutti = []
        # Yahoo trova bene le quotazioni europee per sigla o nome (non per ISIN).
        europei = []
        if self.yahoo.attivo:
            try:
                europei = [{"symbol": r["simbolo"], "description": r["nome"],
                            "type": "ETP" if r["tipo"] == "ETF" else "Common Stock"}
                           for r in await self.yahoo.cerca(testo) if suffisso(r["simbolo"]) in EUROPEE]
            except ErroreFornitore:
                europei = []

        preferenza = {s: i for i, s in enumerate(BORSE)}
        candidati, visti, verifiche = [], set(), 0
        # Prima Yahoo: per le quotazioni europee ha nomi più leggibili di Finnhub.
        for elenco, dagli_usa in ((usa[:15], True), (europei + tutti, False)):
            for r in elenco:
                simbolo = r["symbol"]
                if simbolo in visti:
                    continue
                visti.add(simbolo)
                borsa_sim = suffisso(simbolo)
                if not dagli_usa:
                    if not borsa_sim:
                        continue            # titolo USA non compreso tra i primi risultati
                    estero = True
                elif not borsa_sim:
                    estero = False
                elif len(borsa_sim) > 1:
                    estero = True           # es. ENI.MI, SAP.DE: la ricerca per ISIN restituisce anche borse non USA
                elif borsa_sim in BORSE and verifiche < 3:
                    # Una lettera sola può essere una borsa (VWRA.L = Londra) o una classe di azioni
                    # USA (BRK.B): decide il fatto che Finnhub abbia o no un prezzo.
                    verifiche += 1
                    try:
                        estero = await self.finnhub.quotazione(simbolo) is None
                    except ErroreFornitore:
                        estero = False      # verrà comunque verificato al salvataggio
                else:
                    estero = False
                base = {
                    "sigla": r.get("displaySymbol") or simbolo, "nome": r.get("description") or simbolo,
                    "classe": "etf" if r.get("type") == "ETP" else "azione", "tipo": r.get("type") or "", "isin": isin,
                    "_esatto": simbolo.split(".")[0] == cercato, "_posizione": len(candidati),
                    "_preferenza": preferenza.get(borsa_sim, len(BORSE)) if estero else 0,
                }
                if estero:
                    borsa, valuta = BORSE.get(borsa_sim, (f"Borsa «{borsa_sim}»", ""))
                    if self.yahoo.attivo and borsa_sim in EUROPEE:
                        # La valuta vera (es. VWRA.L è in dollari) la conferma Yahoo quando lo si sceglie.
                        candidati.append({**base, "fonte": "yahoo", "simbolo": simbolo, "borsa": borsa,
                                          "valuta": valuta, "disponibile": True, "nota": NOTA_YAHOO})
                    else:
                        candidati.append({**base, "fonte": "manuale", "simbolo": "", "borsa": borsa, "valuta": valuta,
                                          "disponibile": False,
                                          "nota": "Borsa non coperta dalle fonti gratuite: solo prezzo manuale"})
                else:
                    candidati.append({**base, "fonte": "finnhub", "simbolo": simbolo, "borsa": "USA",
                                      "valuta": "USD", "disponibile": True, "nota": ""})
        # In cima la sigla esatta, poi i titoli con prezzo automatico, poi le altre borse.
        candidati.sort(key=lambda c: (not c["_esatto"], not c["disponibile"], c["_preferenza"], c["_posizione"]))
        return {"risultati": [{k: v for k, v in c.items() if not k.startswith("_")} for c in candidati[:25]]}

    async def cerca_cripto(self, testo: str) -> dict:
        """Criptovalute: Kraken (ogni minuto) se la quota in euro, altrimenti CoinGecko (ogni 5 minuti)."""
        note = []
        try:
            coppie = await self.kraken.coppie_eur()
        except ErroreFornitore as e:
            coppie = {}
            note.append(f"Kraken non raggiungibile ({e}).")
        try:
            monete = await self.coingecko.cerca(testo)
        except ErroreFornitore as e:
            monete = []
            note.append(f"CoinGecko non raggiungibile ({e}): la ricerca per nome non è disponibile, prova con la sigla.")
        if not coppie and not monete and note:
            raise ErroreDati("Ricerca non riuscita: " + " ".join(note), "ricerca_non_riuscita")

        # A parità di sigla, solo la moneta più capitalizzata viene associata a Kraken.
        migliore: dict[str, str] = {}
        for m in sorted(monete, key=lambda m: m["rango"] or 10**9):
            migliore.setdefault(m["sigla"], m["id"])
        risultati, su_kraken = [], set()
        for m in monete[:12]:
            sigla = m["sigla"]
            if sigla in coppie and migliore.get(sigla) == m["id"]:
                su_kraken.add(sigla)
                risultati.append(self._candidato_kraken(sigla, m["nome"], coppie[sigla]))
            else:
                risultati.append({
                    "fonte": "coingecko", "simbolo": m["id"], "sigla": sigla, "nome": m["nome"],
                    "classe": "cripto", "tipo": "", "borsa": "CoinGecko", "valuta": "EUR",
                    "disponibile": True, "isin": "", "nota": "Prezzo aggiornato ogni 5 minuti",
                })
        sigla = testo.strip().upper()
        if sigla in coppie and sigla not in su_kraken:
            risultati.insert(0, self._candidato_kraken(sigla, sigla, coppie[sigla]))
        return {"risultati": risultati, "note": note}

    @staticmethod
    def _candidato_kraken(sigla: str, nome: str, coppia: dict) -> dict:
        return {"fonte": "kraken", "simbolo": coppia["coppia"], "sigla": sigla, "nome": nome,
                "classe": "cripto", "tipo": "", "borsa": "Kraken", "valuta": "EUR",
                "disponibile": True, "isin": "", "nota": "Prezzo aggiornato ogni minuto"}

