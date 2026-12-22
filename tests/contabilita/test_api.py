"""Test delle API /api/v2: struttura, operazioni con regolamento sulla cassa, trasferimenti, ribilanciamento, qualità."""
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import cfg
from app.sicurezza import cestino
from app.util import oggi


class TestApiContabilita(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        cestino.svuota()
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def ok(self, r):
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_flusso_completo(self):
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.assertEqual(self.ok(c.get("/api/v2/versione"))["api"], 2)
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "10000"}))
            conto = self.ok(c.get("/api/v2/struttura"))["casse"][0]
            nucleo = self.ok(c.post("/api/v2/comparti", json={"nome": "Nucleo", "cassa_id": conto["id"]}))["id"]
            satellite = self.ok(c.post("/api/v2/comparti", json={"nome": "Satellite", "cassa_id": conto["id"]}))["id"]
            s = self.ok(c.get("/api/v2/struttura"))
            self.assertEqual(s["casse"][0]["uso"], "condivisa")
            # posizione nel Nucleo: l'acquisto scala la cassa del comparto
            r = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Mondo", "valuta": "EUR"},
                "operazione": {"data": giorno, "quantita": "10", "prezzo": "100", "commissioni": "1", "comparto_id": nucleo},
                "prezzo_manuale": {"prezzo": "100"}}))
            sid = r["id"]
            s = self.ok(c.get("/api/v2/struttura"))
            self.assertEqual(s["casse"][0]["saldo"], 10000 - 1001)
            # composizione mista: 60% azioni, 40% obbligazioni; lotto da 1
            self.ok(c.put(f"/api/v2/strumenti/{sid}", json={"classi": {"azioni": "60", "obbligazioni": "40"}, "lotto": "1"}))
            # trasferimento di 4 quote al Satellite: nessun movimento di cassa, carico che segue le quote
            self.ok(c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "trasferimento", "data": giorno, "quantita": "4",
                                                   "comparto_id": nucleo, "comparto_dest_id": satellite}))
            self.assertEqual(self.ok(c.get("/api/v2/struttura"))["casse"][0]["saldo"], 8999)
            ind = self.ok(c.get(f"/api/v2/indicatori?perimetro=c{satellite}"))
            pos = ind["posizioni"][0]
            self.assertEqual(pos["quantita"], 4)
            self.assertAlmostEqual(pos["carico"], 400.4, places=2)
            # non si vende nel Satellite più di quanto c'è
            r = c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "vendita", "data": giorno, "quantita": "5",
                                                "prezzo": "100", "comparto_id": satellite})
            self.assertEqual(r.status_code, 422)
            # perimetro «tutto»: patrimonio = 10 quote + cassa; flussi = solo il saldo iniziale
            tutto = self.ok(c.get("/api/v2/indicatori"))["indicatori"]
            self.assertEqual(tutto["valore"]["valore"], 1000 + 8999)
            self.assertEqual(tutto["capitale_netto"]["valore"], 10000)
            alloc = {a["classe"]: a["valore"] for a in self.ok(c.get("/api/v2/indicatori"))["allocazione"]}
            self.assertEqual(alloc["azioni"], 600)
            self.assertEqual(alloc["obbligazioni"], 400)
            # aggregazione e obiettivi
            agg = self.ok(c.post("/api/v2/aggregazioni", json={"nome": "Tutto il broker", "comparti": [nucleo, satellite],
                                                               "casse": [conto["id"]], "riserva_pct": "1"}))["id"]
            r = c.put("/api/v2/obiettivi", json={"perimetro": f"a{agg}", "obiettivi": {str(sid): "90"}})
            self.assertEqual(r.status_code, 422)                          # non somma 100
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": f"a{agg}", "obiettivi": {str(sid): "100"}}))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": f"a{agg}", "modalita": "nuovi_fondi"}))
            self.assertEqual(sim["stato"], "ok")
            riga = sim["righe"][0]
            self.assertEqual(riga["azione"], "acquista")
            self.assertEqual(riga["quantita"], int(riga["quantita"]))       # lotto intero
            # riserva: 1% dell'investito associato alla cassa (tutte e due i comparti)
            self.assertAlmostEqual(sim["casse"][0]["riserva"], 10.0, places=2)
            self.assertGreaterEqual(sim["liquidita_residua"], 0)
            self.assertLess(sim["liquidita_residua"], 100 + 1)
            # registro dei movimenti
            reg = self.ok(c.get("/api/v2/movimenti"))["righe"]
            self.assertEqual({r["tipo"] for r in reg if r["genere"] == "operazione"}, {"acquisto", "trasferimento"})
            # qualità: segnalazione archiviata e riaperta
            q = self.ok(c.get("/api/v2/qualita"))
            if q["problemi"]:
                chiave = q["problemi"][0]["chiave"]
                self.ok(c.put(f"/api/v2/qualita/{chiave}", json={"stato": "archiviata"}))
                q2 = self.ok(c.get("/api/v2/qualita"))
                self.assertEqual(next(p for p in q2["problemi"] if p["chiave"] == chiave)["stato"], "archiviata")
                self.ok(c.put(f"/api/v2/qualita/{chiave}", json={"stato": "aperta"}))
            # un comparto con operazioni non si elimina
            self.assertEqual(c.delete(f"/api/v2/comparti/{nucleo}", headers={"Content-Type": "application/json"}).status_code, 422)

    def test_csv_sostituisci_conserva_regolamenti(self):
        """Esportare e reimportare (sostituendo) le operazioni non cambia saldi, posizioni e capitale versato."""
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "5000"}))
            k = self.ok(c.get("/api/v2/struttura"))["casse"][0]["id"]
            comparto = self.ok(c.post("/api/v2/comparti", json={"nome": "Nucleo", "cassa_id": k}))["id"]
            self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo", "valuta": "EUR"},
                "operazione": {"data": giorno, "quantita": "10", "prezzo": "100", "imposte": "2", "comparto_id": comparto},
                "prezzo_manuale": {"prezzo": "100"}}))
            prima = self.ok(c.get("/api/v2/indicatori"))["indicatori"]
            from app import db
            from app.portafoglio import csv_io
            with db.apri() as con:
                testo = csv_io.esporta(con, "operazioni")
            self.assertIn("Nucleo", testo)
            r = c.post("/api/csv/operazioni/importa", json={"testo": testo, "modalita": "sostituisci"},
                       headers={"Content-Type": "application/json"})
            self.ok(r)
            dopo = self.ok(c.get("/api/v2/indicatori"))["indicatori"]
            for chiave in ("valore", "capitale_netto", "liquidita", "carico", "imposte"):
                self.assertEqual(prima[chiave]["valore"], dopo[chiave]["valore"], chiave)
            reg = self.ok(c.get("/api/v2/movimenti"))["righe"]
            self.assertTrue(all(r["regolato"] for r in reg if r["genere"] == "operazione"))

    def test_fasce_ribilanciamento(self):
        """Fasce per asset class: si salvano per perimetro, si controllano, restano se l'interfaccia non le manda."""
        with TestClient(self.app, base_url="http://localhost") as c:
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Mondo", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100"},
                "prezzo_manuale": {"prezzo": "100"}}))["id"]
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["fasce"], {})
            fasce = {"azioni": {"rossa_min": "60", "verde_min": "65", "verde_max": "75", "rossa_max": "80"},
                     "cripto": {"rossa_min": "2", "verde_min": "3", "verde_max": "8", "rossa_max": "10"},
                     "materie_prime": {"rossa_min": "2,5", "verde_min": "3,5", "verde_max": "6,5", "rossa_max": "7,5"},
                     "obbligazioni": {"rossa_min": "", "verde_min": "", "verde_max": "", "rossa_max": ""}}
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "fasce": fasce}))
            letto = self.ok(c.get("/api/v2/obiettivi"))["fasce"]
            self.assertEqual(set(letto), {"azioni", "cripto", "materie_prime"})      # classe senza limiti: non salvata
            self.assertEqual(letto["materie_prime"], {"rossa_min": 2.5, "verde_min": 3.5, "verde_max": 6.5, "rossa_max": 7.5})
            # senza «fasce» nel corpo (interfaccia vecchia) restano com'erano
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}}))
            self.assertEqual(set(self.ok(c.get("/api/v2/obiettivi"))["fasce"]), {"azioni", "cripto", "materie_prime"})
            # limite mancante: va bene (solo il tetto per le cripto)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"},
                                                    "fasce": {"cripto": {"rossa_max": "10"}}}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["fasce"],
                             {"cripto": {"rossa_min": None, "verde_min": None, "verde_max": None, "rossa_max": 10.0}})
            # errori: ordine sbagliato, oltre 100, classe sconosciuta; niente viene salvato
            for errate in ({"azioni": {"verde_min": "75", "verde_max": "65"}},
                           {"cripto": {"verde_min": "3", "rossa_min": "4"}},
                           {"azioni": {"rossa_max": "120"}},
                           {"azioni": {"verde_min": "-1"}},
                           {"immobili": {"verde_min": "5"}}):
                r = c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "fasce": errate})
                self.assertEqual(r.status_code, 422, errate)
            self.assertEqual(set(self.ok(c.get("/api/v2/obiettivi"))["fasce"]), {"cripto"})
            # le fasce valgono per perimetro: un comparto ha le sue
            comparto = self.ok(c.post("/api/v2/comparti", json={"nome": "Nucleo"}))["id"]
            self.assertEqual(self.ok(c.get(f"/api/v2/obiettivi?perimetro=c{comparto}"))["fasce"], {})
            # eliminare un'aggregazione toglie anche le sue fasce
            agg = self.ok(c.post("/api/v2/aggregazioni", json={"nome": "Tutto", "comparti": [comparto], "casse": [],
                                                               "riserva_pct": "1"}))["id"]
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": f"a{agg}", "obiettivi": {},
                                                    "fasce": {"azioni": {"verde_min": "65", "verde_max": "75"}}}))
            self.assertEqual(set(self.ok(c.get(f"/api/v2/obiettivi?perimetro=a{agg}"))["fasce"]), {"azioni"})
            self.ok(c.delete(f"/api/v2/aggregazioni/{agg}", headers={"Content-Type": "application/json"}))
            from app import db
            with db.apri() as con:
                self.assertEqual(con.execute("SELECT COUNT(*) FROM fasce_classi WHERE aggregazione_id = ?", (agg,)).fetchone()[0], 0)
            # la simulazione riporta zona e fasce per asset class (il fondo è 100% azioni)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"},
                                                    "fasce": {"azioni": {"verde_min": "90", "verde_max": "100"}}}))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "modalita": "nuovi_fondi"}))
            azioni = next(x for x in sim["classi"] if x["classe"] == "azioni")
            self.assertEqual(azioni["zona"], {"zona": "verde", "lato": None, "indicazione": "pac_normale"})
            self.assertEqual(azioni["fasce"]["verde_min"], 90.0)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "fasce": {}}))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "modalita": "nuovi_fondi"}))
            self.assertIsNone(next(x for x in sim["classi"] if x["classe"] == "azioni")["zona"])
            # fasce non ancora salvate: la simulazione le usa (e le controlla) senza memorizzarle
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "modalita": "nuovi_fondi",
                                                                   "fasce": {"azioni": {"rossa_max": "80"}}}))
            self.assertEqual(next(x for x in sim["classi"] if x["classe"] == "azioni")["zona"]["indicazione"], "vendi")
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["fasce"], {})
            r = c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "fasce": {"azioni": {"verde_min": "9", "rossa_min": "10"}}})
            self.assertEqual(r.status_code, 422)

    def test_scenario_azionario(self):
        """«E se il mercato si muove?»: soglie di prezzo dai valori di oggi e zona ricalcolata col movimento."""
        with TestClient(self.app, base_url="http://localhost") as c:
            ids = []
            for nome, prezzo in (("Fondo Mondo", "700"), ("Fondo Bond Euro", "300")):
                ids.append(self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"])
            corpo = {"perimetro": "tutto", "modalita": "nuovi_fondi", "obiettivi": {str(ids[0]): "70", str(ids[1]): "30"},
                     "fasce": {"azioni": {"rossa_min": "60", "verde_min": "65", "verde_max": "75", "rossa_max": "80"}}}
            sim = self.ok(c.post("/api/v2/ribilanciamento", json=corpo))
            azioni = next(x for x in sim["classi"] if x["classe"] == "azioni")
            self.assertEqual(sim["movimento_azioni"], 0.0)
            self.assertEqual(azioni["zona"]["zona"], "verde")
            self.assertAlmostEqual(azioni["soglie"]["verde_min"], -20.4, places=1)
            self.assertAlmostEqual(azioni["soglie"]["rossa_max"], 71.4, places=1)
            # crollo del 40%: 4.200 su 7.200 = 58,3% → rossa sotto, PIC; soglie e peso di oggi non cambiano
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={**corpo, "movimento_azioni": "-40"}))
            azioni = next(x for x in sim["classi"] if x["classe"] == "azioni")
            self.assertAlmostEqual(azioni["attuale"], 58.33, places=2)
            self.assertEqual(azioni["oggi"], 70.0)
            self.assertEqual((azioni["zona"]["zona"], azioni["zona"]["indicazione"]), ("rossa", "pic"))
            self.assertAlmostEqual(azioni["soglie"]["verde_min"], -20.4, places=1)
            self.assertAlmostEqual(sim["investito_attuale"], 7200, places=2)
            self.assertAlmostEqual(sim["investito_oggi"], 10000, places=2)
            # rialzo del 30%: 9.100 su 12.100 = 75,2% → gialla sopra
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={**corpo, "movimento_azioni": "30"}))
            self.assertEqual(next(x for x in sim["classi"] if x["classe"] == "azioni")["zona"]["indicazione"], "sospendi_acquisti")
            self.assertEqual(c.post("/api/v2/ribilanciamento", json={**corpo, "movimento_azioni": "-100"}).status_code, 422)

    def test_tutto_subito_o_in_n_mesi(self):
        """Confronto per un importo extra: versamento unico contro rate, solo soldi nuovi, prezzi fermi."""
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "5000"}))
            ids = []
            for nome, prezzo in (("Fondo Mondo", "700"), ("Fondo Bond Euro", "300")):
                ids.append(self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"])
            corpo = {"perimetro": "tutto", "obiettivi": {str(ids[0]): "60", str(ids[1]): "40"}, "extra": "2000", "pac": "0", "mesi": 3}
            r = self.ok(c.post("/api/v2/ribilanciamento/rate", json=corpo))
            # tutto subito: 2.000 € (non la liquidità del conto) → 7.200 / 4.800 su 12.000, cioè 60/40
            self.assertAlmostEqual(r["subito"]["acquisti"], 2000, delta=1)
            self.assertLess(r["subito"]["scarto"], 0.1)
            # in 3 mesi: le prime rate vanno tutte alle obbligazioni, il 60/40 arriva al terzo mese
            self.assertEqual([m["mese"] for m in r["rate"]], [1, 2, 3])
            self.assertAlmostEqual(r["rate"][0]["scarto"], 5.62, delta=0.05)          # 7.000 / 3.666,67
            self.assertEqual([o["nome"] for o in r["rate"][0]["ordini"]], ["Fondo Bond Euro"])
            self.assertAlmostEqual(r["rate"][1]["scarto"], 1.76, delta=0.05)          # 7.000 / 4.333,33
            self.assertLess(r["rate"][2]["scarto"], 0.1)
            self.assertEqual(r["mese_pari"], 3)
            self.assertEqual([m["extra_da_investire"] for m in r["rate"]], [1333.33, 666.67, 0.0])
            self.assertAlmostEqual(sum(m["acquisti"] for m in r["rate"]), 2000, delta=1)
            # errori: extra mancante, mesi fuori misura
            for errato in ({"extra": ""}, {"extra": "0"}, {"mesi": 1}, {"mesi": 13}, {"mesi": "tre"}):
                self.assertEqual(c.post("/api/v2/ribilanciamento/rate", json={**corpo, **errato}).status_code, 422, errato)

    def test_pac_mensile(self):
        """PAC mensile salvato per perimetro; «usa_pac» simula spendendo solo il PAC, non la liquidità in cassa."""
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "5000"}))
            ids = []
            for nome, prezzo in (("Fondo Mondo", "700"), ("Fondo Bond Euro", "300")):
                ids.append(self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"])
            obiettivi = {str(ids[0]): "60", str(ids[1]): "40"}
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_mensile"], 0.0)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "pac_mensile": "500"}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_mensile"], 500.0)
            # senza «pac_mensile» nel corpo (interfaccia vecchia) resta com'era
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_mensile"], 500.0)
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True}))
            self.assertEqual(sim["pac_mensile"], 500.0)
            self.assertAlmostEqual(sim["acquisti"], 500, delta=1)            # i 5.000 € del conto non si toccano
            comprati = [r["nome"] for r in sim["righe"] if r["azione"] == "acquista"]
            self.assertEqual(comprati, ["Fondo Bond Euro"])                     # le obbligazioni sono sotto peso
            # PAC a zero: si cancella; un altro perimetro non ha PAC
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "pac_mensile": ""}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_mensile"], 0.0)
            self.assertEqual(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi,
                                                             "pac_mensile": "-5"}).status_code, 422)

    def test_quota_minima_del_pac(self):
        """Quota minima: metà del PAC va comunque al Fondo Mondo, anche se le azioni sono sopra peso; il resto è indirizzato."""
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "5000"}))
            ids = []
            for nome, prezzo in (("Fondo Mondo", "700"), ("Fondo Bond Euro", "300")):
                ids.append(self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"])
            obiettivi = {str(ids[0]): "60", str(ids[1]): "40"}
            fasce = {"azioni": {"verde_min": "55", "verde_max": "65", "rossa_max": "75"}}
            corpo = {"perimetro": "tutto", "obiettivi": obiettivi, "fasce": fasce, "pac_mensile": "500"}
            self.ok(c.put("/api/v2/obiettivi", json=corpo))
            ob = self.ok(c.get("/api/v2/obiettivi"))
            self.assertEqual((ob["pac_quota_minima_pct"], ob["pac_quota_minima_strumento_id"]), (0.0, None))
            senza = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True}))
            self.assertNotIn("quota_minima", senza)
            self.assertEqual(senza["rientro"]["mesi"], 2)
            # quota minima del 50% sul Fondo Mondo
            self.ok(c.put("/api/v2/obiettivi", json={**corpo, "pac_quota_minima_pct": "50",
                                                    "pac_quota_minima_strumento_id": ids[0]}))
            ob = self.ok(c.get("/api/v2/obiettivi"))
            self.assertEqual((ob["pac_quota_minima_pct"], ob["pac_quota_minima_strumento_id"]), (50.0, ids[0]))
            # senza i campi nel corpo (interfaccia vecchia) resta com'era
            self.ok(c.put("/api/v2/obiettivi", json=corpo))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_quota_minima_pct"], 50.0)
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True}))
            self.assertEqual(sim["quota_minima"], {"strumento_id": ids[0], "nome": "Fondo Mondo", "pct": 50.0, "importo": 250.0})
            comprati = {r["nome"]: r["importo"] for r in sim["righe"] if r["azione"] == "acquista"}
            self.assertAlmostEqual(comprati["Fondo Mondo"], 250, delta=1)
            self.assertAlmostEqual(comprati["Fondo Bond Euro"], 250, delta=1)
            self.assertAlmostEqual(sim["acquisti"], 500, delta=1)                 # i 5.000 € del conto non si toccano
            # con metà PAC sulle azioni il rientro è più lento: (7.000 + 250 m) / (10.000 + 500 m) ≤ 65% → 7 mesi
            self.assertEqual(sim["rientro"]["mesi"], 7)
            # la simulazione libera non usa la quota minima
            libera = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "nuovi_fondi": "500",
                                                                    "solo_nuovi_fondi": True}))
            self.assertEqual([r["nome"] for r in libera["righe"] if r["azione"] == "acquista"], ["Fondo Bond Euro"])
            # errori: oltre il 100%, senza strumento, strumento inesistente
            for errato in ({"pac_quota_minima_pct": "120", "pac_quota_minima_strumento_id": ids[0]},
                           {"pac_quota_minima_pct": "50"}, {"pac_quota_minima_pct": "50", "pac_quota_minima_strumento_id": 999}):
                self.assertIn(c.put("/api/v2/obiettivi", json={**corpo, **errato}).status_code, (404, 422), errato)
            # quota a zero: tolta
            self.ok(c.put("/api/v2/obiettivi", json={**corpo, "pac_quota_minima_pct": ""}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["pac_quota_minima_strumento_id"], None)

    def test_mesi_per_tornare_in_verde(self):
        """Mesi di PAC indirizzato perché tutto torni in verde: con il PAC del mese e con lo scenario sull'azionario."""
        with TestClient(self.app, base_url="http://localhost") as c:
            ids = []
            for nome, prezzo in (("Fondo Mondo", "700"), ("Fondo Bond Euro", "300")):
                ids.append(self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": prezzo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"])
            obiettivi = {str(ids[0]): "60", str(ids[1]): "40"}
            # azioni al 70% con la verde fino al 65%: gialla sopra; il PAC compra solo obbligazioni e le diluisce
            fasce = {"azioni": {"verde_min": "55", "verde_max": "65", "rossa_max": "75"}}
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "fasce": fasce,
                                                    "pac_mensile": "500"}))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True}))
            r = sim["rientro"]
            self.assertEqual(r["mesi"], 2)                                       # 7.000 / 10.900 circa = 64%
            self.assertEqual([(k["classe"], k["mesi"]) for k in r["classi"]], [("azioni", 2)])
            self.assertFalse(r["rossa"])
            # PAC troppo piccolo: non rientra entro 24 mesi
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "pac_mensile": "10"}))
            r = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True}))["rientro"]
            self.assertIsNone(r["mesi"])
            self.assertEqual(r["limite"], 24)
            # tutto in verde oggi: niente «rientro»; con l'azionario +20% (73,7%) va in gialla e rientra in un mese
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "pac_mensile": "500",
                                                    "fasce": {"azioni": {"verde_min": "55", "verde_max": "72"}}}))
            self.assertNotIn("rientro", self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "usa_pac": True})))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "movimento_azioni": "20"}))
            self.assertEqual(sim["rientro"]["mesi"], 1)
            # senza PAC salvato non c'è niente da contare
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": obiettivi, "pac_mensile": ""}))
            self.assertIsNone(self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "movimento_azioni": "20"}))["rientro"])

    def test_tasse_stimate_sulle_vendite(self):
        """Tasse stimate sulle vendite: plusvalenza a costo medio, 26% di base, 33% cripto, niente sulle perdite."""
        with TestClient(self.app, base_url="http://localhost") as c:
            ids = {}
            for nome, classe, q, costo, prezzo in (("Fondo Mondo", "etf", "10", "100", "150"), ("Bitcoin", "cripto", "1", "1000", "2000"),
                                                   ("Fondo Bond Euro", "etf", "10", "100", "80")):
                ids[nome] = self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": classe, "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": oggi().isoformat(), "quantita": q, "prezzo": costo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"]
            # tutto sul fondo obbligazionario: si vendono il Mondo (in guadagno) e il Bitcoin (in guadagno)
            corpo = {"perimetro": "tutto", "modalita": "completo", "obiettivi": {str(ids["Fondo Mondo"]): "10", str(ids["Fondo Bond Euro"]): "90"}}
            sim = self.ok(c.post("/api/v2/ribilanciamento", json=corpo))
            righe = {r["nome"]: r for r in sim["righe"]}
            btc, mondo = righe["Bitcoin"], righe["Fondo Mondo"]
            self.assertEqual((btc["azione"], btc["aliquota"]), ("vendi", 33.0))
            self.assertAlmostEqual(btc["plusvalenza"], 1000, places=2)
            self.assertAlmostEqual(btc["tasse_stimate"], 330, places=2)
            self.assertEqual((mondo["azione"], mondo["aliquota"]), ("vendi", 26.0))
            self.assertAlmostEqual(mondo["tasse_stimate"], mondo["quantita"] * 50 * 0.26, places=1)
            self.assertNotIn("tasse_stimate", righe["Fondo Bond Euro"])          # si compra: niente tasse
            self.assertAlmostEqual(sim["tasse_stimate"], btc["tasse_stimate"] + mondo["tasse_stimate"], places=1)
            # tutto sul Mondo: il fondo obbligazionario si vende in perdita, nessuna tassa
            corpo["obiettivi"] = {str(ids["Fondo Mondo"]): "100"}
            bond = next(r for r in self.ok(c.post("/api/v2/ribilanciamento", json=corpo))["righe"] if r["nome"] == "Fondo Bond Euro")
            self.assertEqual(bond["azione"], "vendi")
            self.assertAlmostEqual(bond["plusvalenza"], -200, places=2)
            self.assertEqual(bond["tasse_stimate"], 0.0)

    def test_riserva_fissa(self):
        """Riserva fissa in euro: un conto di sola liquidità (il fondo d'emergenza) non va investito per intero."""
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "2000"}))
            self.ok(c.post("/api/conti", json={"nome": "Emergenza", "tipo": "conto_corrente", "saldo": "3580"}))
            broker = next(k for k in self.ok(c.get("/api/v2/struttura"))["casse"] if k["nome"] == "Broker")
            comparto = self.ok(c.post("/api/v2/comparti", json={"nome": "Broker", "cassa_id": broker["id"]}))["id"]
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Mondo", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "10", "prezzo": "100", "comparto_id": comparto},
                "prezzo_manuale": {"prezzo": "100"}}))["id"]
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["riserva_fissa"], 0)
            # senza riserva fissa il conto di emergenza (nessun investimento associato, riserva 1% = 0) è tutto usabile
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}}))
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto"}))
            self.assertAlmostEqual(sim["liquidita_usabile"], 1000 - 10 + 3580, places=2)
            # con 3.600 € fissi resta usabile solo la parte oltre la riserva
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "riserva_fissa": "3600"}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["riserva_fissa"], 3600)
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto"}))
            self.assertEqual(sim["riserva_fissa"], 3600)
            self.assertAlmostEqual(sim["liquidita_casse"], 990 + 3580, places=2)
            self.assertAlmostEqual(sim["liquidita_usabile"], 990 + 3580 - 3600, places=2)
            self.assertLessEqual(sum(r["importo"] for r in sim["righe"] if r["azione"] == "acquista"), 970 + 0.01)
            self.assertEqual(sim["carenza_riserva"], 0)
            # nella simulazione si può provare un importo non salvato; una riserva troppo alta resta scoperta
            sim = self.ok(c.post("/api/v2/ribilanciamento", json={"perimetro": "tutto", "riserva_fissa": "5000"}))
            self.assertEqual(sim["liquidita_usabile"], 0)
            self.assertAlmostEqual(sim["carenza_riserva"], 5000 - 4570, places=2)
            self.assertEqual(sim["acquisti"], 0)
            # vale per perimetro: il comparto non la vede; senza il campo resta invariata; 0 la toglie
            self.assertEqual(self.ok(c.get(f"/api/v2/obiettivi?perimetro=c{comparto}"))["riserva_fissa"], 0)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["riserva_fissa"], 3600)
            self.ok(c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "riserva_fissa": ""}))
            self.assertEqual(self.ok(c.get("/api/v2/obiettivi"))["riserva_fissa"], 0)
            r = c.put("/api/v2/obiettivi", json={"perimetro": "tutto", "obiettivi": {str(sid): "100"}, "riserva_fissa": "-1"})
            self.assertEqual(r.status_code, 422)

    def test_rateo_calcolato_nell_operazione(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP 4% 2030", "valuta": "EUR"},
                "operazione": {"data": "2026-06-01", "quantita": "10000", "prezzo": "98", "rateo": "0"},
                "prezzo_manuale": {"prezzo": "98"}}))
            sid = r["id"]
            self.ok(c.put(f"/api/v2/strumenti/{sid}", json={"cedola_pct": "4", "scadenza": "2030-03-01", "frequenza": 2,
                                                           "convenzione": "ACT/ACT"}))
            self.assertAlmostEqual(self.ok(c.get(f"/api/v2/rateo?strumento_id={sid}&data=2026-06-01&quantita=10000"))["rateo"], 100.0)
            self.ok(c.post("/api/operazioni", json={"strumento_id": sid, "tipo": "acquisto", "data": "2026-06-01",
                                                   "quantita": "10000", "prezzo": "98"}))
            reg = self.ok(c.get("/api/v2/movimenti"))["righe"]
            rate = sorted(r["rateo"] for r in reg if r["genere"] == "operazione")
            self.assertEqual(rate, [0.0, 100.0])

    def test_andamento_per_strumento(self):
        """In portafoglio (una riga sommando i comparti, anche dopo una vendita parziale) e storico dei venduti."""
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker", "tipo": "conto_corrente", "saldo": "10000"}))
            conto = self.ok(c.get("/api/v2/struttura"))["casse"][0]
            nucleo = self.ok(c.post("/api/v2/comparti", json={"nome": "Nucleo", "cassa_id": conto["id"]}))["id"]
            satellite = self.ok(c.post("/api/v2/comparti", json={"nome": "Satellite", "cassa_id": conto["id"]}))["id"]

            def compra(nome, prezzo):
                return self.ok(c.post("/api/posizioni", json={
                    "strumento": {"classe": "etf", "fonte": "manuale", "nome": nome, "valuta": "EUR"},
                    "operazione": {"data": giorno, "quantita": "10", "prezzo": prezzo, "comparto_id": nucleo},
                    "prezzo_manuale": {"prezzo": prezzo}}))["id"]

            tenuto, venduto = compra("Fondo Tenuto", "100"), compra("Fondo Venduto", "50")
            # 4 quote del tenuto passano al Satellite (non è una vendita), 2 si vendono con guadagno
            self.ok(c.post("/api/operazioni", json={"strumento_id": tenuto, "tipo": "trasferimento", "data": giorno, "quantita": "4",
                                                   "comparto_id": nucleo, "comparto_dest_id": satellite}))
            self.ok(c.post("/api/operazioni", json={"strumento_id": tenuto, "tipo": "vendita", "data": giorno, "quantita": "2",
                                                   "prezzo": "110", "comparto_id": nucleo}))
            self.ok(c.post("/api/operazioni", json={"strumento_id": venduto, "tipo": "vendita", "data": giorno, "quantita": "10",
                                                   "prezzo": "45", "comparto_id": nucleo}))
            r = self.ok(c.get("/api/v2/andamento-strumenti"))
            self.assertEqual([x["strumento_id"] for x in r["attuali"]], [tenuto])
            a = r["attuali"][0]
            self.assertEqual(a["quantita"], 8)
            self.assertEqual(a["comparti"], ["Nucleo", "Satellite"])
            self.assertAlmostEqual(a["carico"], 800, places=2)
            self.assertAlmostEqual(a["realizzato"], 20, places=2)
            self.assertEqual([x["strumento_id"] for x in r["storico"]], [venduto])
            s = r["storico"][0]
            self.assertAlmostEqual(s["investito"], 500, places=2)
            self.assertAlmostEqual(s["incassato"], 450, places=2)
            self.assertAlmostEqual(s["realizzato"], -50, places=2)
            self.assertAlmostEqual(s["realizzato_pct"], -10, places=2)
            self.assertEqual(s["ultima_vendita"], giorno)
            # stessi numeri della tabella Posizioni della Dashboard (perimetro «tutto»)
            ind = self.ok(c.get("/api/v2/indicatori?perimetro=tutto"))
            self.assertAlmostEqual(sum(p["carico"] for p in ind["posizioni"]), a["carico"], places=2)
            self.assertAlmostEqual(ind["indicatori"]["realizzato"]["valore"], a["realizzato"] + s["realizzato"], places=2)


if __name__ == "__main__":
    unittest.main()
