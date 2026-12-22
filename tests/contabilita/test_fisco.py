"""Test della scheda Tasse: plusvalenze per anno, zainetto con scadenza, comparti e cripto separati, bollo."""
from datetime import date
from pathlib import Path
import tempfile

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.contabilita import fisco, motore, struttura
from app.sicurezza import cestino
from tests.contabilita.test_motore import BaseDb, ORA

OGGI = date(2026, 11, 30)


class TestFisco(BaseDb):
    def calcola(self, con):
        a = motore.Archivio(con, oggi=OGGI)
        return fisco.riepilogo(con, a, struttura.perimetro(con, "tutto"))

    def compra_vendi(self, con, sid, comparto, anno, q, acquisto, vendita, imposte="0"):
        self.operazione(con, sid, "acquisto", f"{anno}-02-01", q, acquisto, comparto)
        self.operazione(con, sid, "vendita", f"{anno}-06-01", q, vendita, comparto, imposte=imposte)

    def test_anni_zainetto_e_etf(self):
        with db.apri() as con:
            tr = self.comparto(con, "Broker Demo")
            perdente = self.strumento(con, "Azione A", classe="azione")
            etf = self.strumento(con, "ETF Mondo", classe="etf")
            vincente = self.strumento(con, "Azione B", classe="azione")
            self.compra_vendi(con, perdente, tr, 2022, "10", "100", "70")      # −300 nello zainetto
            self.compra_vendi(con, etf, tr, 2023, "10", "100", "150", imposte="130")  # +500 redditi di capitale
            self.compra_vendi(con, vincente, tr, 2024, "10", "100", "120")     # +200 compensati dallo zainetto
            r = self.calcola(con)
        c = r["comparti"][0]
        anni = {x["anno"]: x for x in c["anni"]}
        self.assertEqual(anni[2022]["minus"], -300)
        # le plusvalenze dell'ETF non usano lo zainetto; le imposte trattenute non riducono la plusvalenza
        self.assertEqual(anni[2023]["plus_capitale"], 500)
        self.assertEqual(anni[2023]["imposta_stimata"], 130)
        self.assertEqual(anni[2023]["imposte_registrate"], 130)
        self.assertEqual(anni[2023]["zainetto_usato"], 0)
        self.assertEqual(anni[2024]["zainetto_usato"], 200)
        self.assertEqual(anni[2024]["imposta_stimata"], 0)
        # restano 100 € del 2022, che scadono a fine 2026
        self.assertEqual(len(c["zainetto"]), 1)
        z = c["zainetto"][0]
        self.assertEqual((z["anno"], z["residuo"], z["usato"], z["scade"]), (2022, 100, 200, "2026-12-31"))
        self.assertTrue(z["scade_quest_anno"])

    def test_perdite_scadute_e_compensazione_nello_stesso_anno(self):
        with db.apri() as con:
            tr = self.comparto(con, "il broker")
            a, b = self.strumento(con, "A", classe="azione"), self.strumento(con, "B", classe="etf")
            self.compra_vendi(con, a, tr, 2021, "1", "100", "50")             # scaduta a fine 2025
            self.compra_vendi(con, b, tr, 2026, "1", "100", "90")             # perdita ETF: redditi diversi
            self.compra_vendi(con, a, tr, 2026, "1", "100", "130")            # +30 − 10 → imponibile 20
            r = self.calcola(con)
        c = r["comparti"][0]
        anni = {x["anno"]: x for x in c["anni"]}
        # la perdita del 2021 vale fino al 2025, quindi nel 2026 non si usa più
        self.assertEqual(anni[2026]["zainetto_usato"], 0)
        self.assertEqual(anni[2026]["imponibile_diversi"], 20)
        self.assertAlmostEqual(anni[2026]["imposta_stimata"], 5.2, places=2)
        self.assertEqual(c["zainetto"], [])

    def test_comparti_e_cripto_separati(self):
        with db.apri() as con:
            tr, altro = self.comparto(con, "il broker"), self.comparto(con, "Banca")
            azione = self.strumento(con, "Azione", classe="azione")
            btc = self.strumento(con, "Bitcoin", classe="cripto")
            oro = self.strumento(con, "Oro fisico ETC", classe="etf")
            con.execute("INSERT INTO strumenti_classi (strumento_id, classe, pct) VALUES (?, 'materie_prime', '100')", (oro,))
            self.compra_vendi(con, azione, altro, 2025, "1", "100", "60")     # perdita in un altro comparto
            self.compra_vendi(con, btc, tr, 2025, "1", "100", "80")           # perdita cripto: zainetto a parte
            self.compra_vendi(con, azione, tr, 2026, "1", "100", "150")       # +50 non compensati
            self.compra_vendi(con, oro, tr, 2026, "1", "100", "110")          # ETC: redditi diversi, non capitale
            r = self.calcola(con)
        per_nome = {c["nome"]: c for c in r["comparti"]}
        tr_2026 = {x["anno"]: x for x in per_nome["il broker"]["anni"]}[2026]
        self.assertEqual(tr_2026["plus_diversi"], 60)
        self.assertEqual(tr_2026["plus_capitale"], 0)
        self.assertEqual(tr_2026["zainetto_usato"], 0)
        self.assertEqual([(z["gruppo"], z["residuo"]) for z in per_nome["il broker"]["zainetto"]], [("cripto", 20)])
        self.assertEqual(per_nome["Banca"]["zainetto"][0]["residuo"], 40)

    def test_etf_obbligazionario_e_obbligazione_singola(self):
        with db.apri() as con:
            tr = self.comparto(con, "il broker")
            etf_bond = self.strumento(con, "Govt Bond 1-3yr", classe="obbligazione")
            btp = self.strumento(con, "BTP", classe="obbligazione", cedola_pct="3", scadenza="2030-01-01", frequenza="2")
            a = motore.Archivio(con, oggi=OGGI)
        self.assertEqual(fisco.gruppo_fiscale(a, etf_bond), "capitale")
        self.assertEqual(fisco.gruppo_fiscale(a, btp), "diversi")

    def test_bollo(self):
        with db.apri() as con:
            conto = self.conto(con, "Conto")
            tr = self.comparto(con, "il broker", cassa=conto)
            etf = self.strumento(con, "ETF", classe="etf")
            self.operazione(con, etf, "acquisto", "2026-01-02", "10", "1000", tr)
            self.prezzo(con, etf, "2026-11-30", "1000")
            self.movimento(con, conto, "2025-12-31", "8000")
            r = self.calcola(con)
        b = r["bollo"]
        self.assertEqual(b["base_titoli"], 10000)
        self.assertEqual(b["titoli"], 20)
        self.assertEqual(b["conti"][0]["importo"], 34.2)
        self.assertEqual(b["totale"], 54.2)

    def test_costi(self):
        with db.apri() as con:
            conto = self.conto(con, "Conto")
            tr = self.comparto(con, "il broker", cassa=conto)
            etf = self.strumento(con, "ETF", classe="etf", ter="0.2")
            senza_ter = self.strumento(con, "ETF bond", classe="obbligazione")      # ETF obbligazionario, TER non scritto
            azione = self.strumento(con, "Azione", classe="azione")
            venduto = self.strumento(con, "ETF venduto", classe="etf", ter="0.5")
            self.operazione(con, etf, "acquisto", "2026-01-02", "10", "1000", tr, commissioni="1")
            self.operazione(con, senza_ter, "acquisto", "2026-01-02", "10", "100", tr, commissioni="1")
            self.operazione(con, azione, "acquisto", "2025-03-01", "1", "100", tr, commissioni="1")   # anno scorso
            self.compra_vendi(con, venduto, tr, 2026, "1", "100", "100")
            for sid, prezzo in ((etf, "1000"), (senza_ter, "100"), (azione, "100")):
                self.prezzo(con, sid, "2026-11-30", prezzo)
            self.movimento(con, conto, "2025-12-31", "1000")
            r = self.calcola(con)
        c = r["costi"]
        self.assertEqual([f["nome"] for f in c["fondi"]], ["ETF", "ETF bond"])     # né azioni né fondi venduti
        self.assertEqual(c["fondi"][0]["annuo"], 20)                                 # 10.000 € × 0,2%
        self.assertIsNone(c["fondi"][1]["annuo"])
        self.assertEqual(c["ter_mancanti"], 1)
        self.assertEqual(c["commissioni"], 2)                                        # solo quelle del 2026
        self.assertEqual(c["bollo"], r["bollo"]["totale"])                           # 22,20 € sui titoli, conto sotto soglia
        self.assertEqual(c["totale"], 44.2)
        self.assertEqual(c["percentuale"], round(44.2 / 11100 * 100, 2))


class TestApiFisco(BaseDb):
    def test_rotta(self):
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        from app.main import app
        with TestClient(app, base_url="http://localhost") as c:
            r = c.get("/api/v2/fisco")
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()["comparti"], [])


class TestPerditeDiPartenza(BaseDb):
    def test_usate_prima_e_scadenza(self):
        with db.apri() as con:
            tr = self.comparto(con, "il broker")
            con.execute("""INSERT INTO perdite_di_partenza (comparto_id, anno, gruppo, importo, nota, creato_il)
                           VALUES (?, 2022, 'diversi', '50', '', ?), (?, 2021, 'diversi', '30', '', ?)""", (tr, ORA, tr, ORA))
            azione = self.strumento(con, "Azione", classe="azione")
            self.operazione(con, azione, "acquisto", "2024-02-01", "1", "100", tr)
            self.operazione(con, azione, "vendita", "2024-06-01", "1", "160", tr)   # +60: 30 del 2021, poi 30 del 2022
            a = motore.Archivio(con, oggi=OGGI)
            r = fisco.riepilogo(con, a, struttura.perimetro(con, "tutto"))
        c = r["comparti"][0]
        self.assertEqual(c["anni"][0]["zainetto_usato"], 60)
        self.assertEqual([(z["anno"], z["residuo"], z["partenza"]) for z in c["zainetto"]], [(2022, 20, True)])
        self.assertEqual(len(r["perdite_di_partenza"]), 2)

    def test_comparto_con_sole_perdite_e_rotte(self):
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        from app.main import app
        with db.apri() as con:
            tr = self.comparto(con, "il broker")
        with TestClient(app, base_url="http://localhost") as c:
            r = c.post("/api/v2/fisco/perdite", json={"comparto_id": tr, "anno": "2025", "gruppo": "cripto", "importo": "12,50"})
            self.assertEqual(r.status_code, 200, r.text)
            ident = r.json()["id"]
            self.assertEqual(c.post("/api/v2/fisco/perdite", json={"comparto_id": tr, "anno": "1990", "importo": "1"}).status_code, 422)
            self.assertEqual(c.post("/api/v2/fisco/perdite", json={"comparto_id": tr, "anno": "2025", "importo": "-1"}).status_code, 422)
            f = c.get("/api/v2/fisco").json()
            self.assertEqual(f["comparti"][0]["zainetto"][0]["residuo"], 12.5)
            self.assertEqual(f["comparti"][0]["zainetto"][0]["gruppo"], "cripto")
            self.assertEqual(c.delete(f"/api/v2/fisco/perdite/{ident}", headers={"Content-Type": "application/json"}).status_code, 200)
            self.assertEqual(c.get("/api/v2/fisco").json()["comparti"], [])
