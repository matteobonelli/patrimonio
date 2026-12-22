"""Trasferimenti tra conti: due movimenti legati, modificati ed eliminati insieme."""
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.db import apri
from app.util import oggi

JSON = {"Content-Type": "application/json"}


class TestTrasferimenti(unittest.TestCase):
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

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def errore(self, risposta, parola):
        self.assertEqual(risposta.status_code, 422, risposta.text)
        self.assertIn(parola, risposta.json()["errore"])

    def saldi(self, c):
        return {x["nome"]: x["saldo"] for x in self.ok(c.get("/api/panoramica"))["conti"]}

    def prepara(self, c):
        bancademo = self.ok(c.post("/api/conti", json={"nome": "BancaDemo", "tipo": "conto_corrente", "saldo": "2000"}))["id"]
        tr = self.ok(c.post("/api/conti", json={"nome": "il broker", "tipo": "conto_corrente", "saldo": "500"}))["id"]
        return bancademo, tr

    def test_trasferimento_completo(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo, tr = self.prepara(c)
            oggi_iso = oggi().isoformat()
            gruppo = self.ok(c.post("/api/trasferimenti", json={
                "da_conto_id": bancademo, "a_conto_id": tr, "importo": "300,50", "data": oggi_iso, "descrizione": "Per il PAC"}))["gruppo"]
            self.assertEqual(self.saldi(c), {"BancaDemo": 1699.5, "il broker": 800.5})
            self.assertEqual(self.ok(c.get("/api/panoramica"))["liquidita"], 2500)     # il totale non cambia

            lati = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "trasferimento"]
            self.assertEqual(sorted((m["conto"], m["importo"], m["controparte"]) for m in lati),
                             [("BancaDemo", -300.5, "il broker"), ("il broker", 300.5, "BancaDemo")])
            self.assertEqual({m["gruppo"] for m in lati}, {gruppo})

            # Modifica: importo e verso cambiano su entrambi i lati, le righe restano le stesse.
            ids = sorted(m["id"] for m in lati)
            self.ok(c.put(f"/api/trasferimenti/{gruppo}", json={
                "da_conto_id": tr, "a_conto_id": bancademo, "importo": "100", "data": oggi_iso, "descrizione": "Indietro"}))
            self.assertEqual(self.saldi(c), {"BancaDemo": 2100.0, "il broker": 400.0})
            lati = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "trasferimento"]
            self.assertEqual(sorted(m["id"] for m in lati), ids)
            self.assertEqual({m["descrizione"] for m in lati}, {"Indietro"})

            # Un lato da solo non si modifica: si passa dal trasferimento.
            self.errore(c.put(f"/api/movimenti/{ids[0]}", json={"conto_id": bancademo, "tipo": "entrata",
                                                                 "data": oggi_iso, "importo": "5"}), "trasferimento")

            # Eliminare un lato elimina entrambi; «Annulla» li rimette entrambi.
            esito = self.ok(c.request("DELETE", f"/api/movimenti/{ids[1]}", headers=JSON))
            self.assertEqual(esito["eliminati"], 2)
            self.assertEqual(self.saldi(c), {"BancaDemo": 2000.0, "il broker": 500.0})
            self.ok(c.post(f"/api/annulla/{esito['annulla']}", json={}))
            self.assertEqual(self.saldi(c), {"BancaDemo": 2100.0, "il broker": 400.0})
            lati = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "trasferimento"]
            self.assertEqual(sorted(m["id"] for m in lati), ids)

    def test_trasferimenti_non_validi(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo, tr = self.prepara(c)
            base = {"da_conto_id": bancademo, "a_conto_id": tr, "importo": "10", "data": oggi().isoformat()}
            self.errore(c.post("/api/trasferimenti", json={**base, "a_conto_id": bancademo}), "due conti diversi")
            self.errore(c.post("/api/trasferimenti", json={**base, "importo": "0"}), "Importo")
            self.errore(c.post("/api/trasferimenti", json={**base, "importo": "-5"}), "Importo")
            self.errore(c.post("/api/trasferimenti", json={**base, "a_conto_id": 999}), "conto di arrivo")
            domani = (oggi() + timedelta(days=1)).isoformat()
            self.errore(c.post("/api/trasferimenti", json={**base, "data": domani}), "futuro")
            self.errore(c.put("/api/trasferimenti/inesistente", json=base), "non esiste")
            self.assertEqual(self.saldi(c), {"BancaDemo": 2000.0, "il broker": 500.0})            # nessuna traccia

    def test_movimento_di_un_operazione_non_si_tocca_da_solo(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo, _ = self.prepara(c)
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "100", "prezzo": "98"},
                "prezzo_manuale": {"prezzo": "99"}}))["id"]
            op = self.ok(c.get(f"/api/strumenti/{sid}"))["operazioni"][0]["id"]
            with apri() as con:     # il collegamento lo creerà C3: qui lo si simula
                mid = con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il, operazione_id)
                                     VALUES (?, ?, -9800, 'investimento', 'x', ?)""", (bancademo, oggi().isoformat(), op)).lastrowid
            self.errore(c.request("DELETE", f"/api/movimenti/{mid}", headers=JSON), "operazione")
            self.errore(c.put(f"/api/movimenti/{mid}", json={"conto_id": bancademo, "tipo": "uscita",
                                                              "data": oggi().isoformat(), "importo": "1"}), "operazione")

    def test_acquisto_addebitato_su_un_conto(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo, tr = self.prepara(c)
            oggi_iso = oggi().isoformat()
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP", "valuta": "EUR"},
                "operazione": {"data": oggi_iso, "quantita": "1000", "prezzo": "98", "commissioni": "1,5", "conto_id": bancademo},
                "prezzo_manuale": {"prezzo": "99"}}))["id"]
            self.assertEqual(self.saldi(c)["BancaDemo"], 2000 - 981.5)
            op = self.ok(c.get(f"/api/strumenti/{sid}"))["operazioni"][0]
            self.assertEqual(op["conto_id"], bancademo)
            mov = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["operazione_id"]]
            self.assertEqual([(m["tipo"], m["importo"], m["conto"]) for m in mov], [("investimento", -981.5, "BancaDemo")])

            # (obbligazione: prezzo in % del nominale) Senza «conto_id» la modifica tiene il collegamento e ricalcola l'importo.
            corpo = {"strumento_id": sid, "tipo": "acquisto", "data": oggi_iso, "quantita": "1000", "prezzo": "99"}
            self.ok(c.put(f"/api/operazioni/{op['id']}", json=corpo))
            self.assertEqual(self.saldi(c)["BancaDemo"], 2000 - 990)
            # Cambio conto, poi nessun conto: il saldo torna a posto.
            self.ok(c.put(f"/api/operazioni/{op['id']}", json={**corpo, "conto_id": tr}))
            self.assertEqual(self.saldi(c), {"BancaDemo": 2000.0, "il broker": 500 - 990.0})
            self.ok(c.put(f"/api/operazioni/{op['id']}", json={**corpo, "conto_id": ""}))
            self.assertEqual(self.saldi(c), {"BancaDemo": 2000.0, "il broker": 500.0})
            self.ok(c.put(f"/api/operazioni/{op['id']}", json={**corpo, "conto_id": bancademo}))

            # Una vendita accredita il conto; eliminarla e annullare rimette tutto.
            vendita = {"strumento_id": sid, "tipo": "vendita", "data": oggi_iso, "quantita": "400", "prezzo": "100",
                       "conto_id": tr}
            self.ok(c.post("/api/operazioni", json=vendita))
            self.assertEqual(self.saldi(c), {"BancaDemo": 1010.0, "il broker": 900.0})
            ops = self.ok(c.get(f"/api/strumenti/{sid}"))["operazioni"]
            vid = next(o["id"] for o in ops if o["tipo"] == "vendita")
            esito = self.ok(c.request("DELETE", f"/api/operazioni/{vid}", headers=JSON))
            self.assertEqual(self.saldi(c), {"BancaDemo": 1010.0, "il broker": 500.0})
            self.ok(c.post(f"/api/annulla/{esito['annulla']}", json={}))
            self.assertEqual(self.saldi(c), {"BancaDemo": 1010.0, "il broker": 900.0})
            self.assertEqual(len([m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["operazione_id"]]), 2)

            # Conto inesistente: nessuna traccia. Eliminare la posizione lascia i soldi dove sono.
            self.errore(c.post("/api/operazioni", json={**vendita, "conto_id": 999}), "conto da addebitare")
            self.ok(c.request("DELETE", f"/api/strumenti/{sid}", headers=JSON))
            self.assertEqual(self.saldi(c), {"BancaDemo": 1010.0, "il broker": 900.0})
            self.assertEqual(len([m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "investimento"]), 2)

    def test_csv_con_trasferimenti(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo, tr = self.prepara(c)
            self.ok(c.post("/api/trasferimenti", json={"da_conto_id": bancademo, "a_conto_id": tr, "importo": "250",
                                                       "data": oggi().isoformat()}))
            testo = c.get("/api/csv/movimenti").content.decode("utf-8-sig")
            self.assertIn(";trasferimento;-250;", testo)
            self.assertIn(";trasferimento;250;", testo)
            esito = self.ok(c.post("/api/csv/movimenti/importa", json={"testo": testo, "modalita": "sostituisci"}))
            self.assertEqual(esito["scartate_totali"], 0)
            self.assertEqual(self.saldi(c), {"BancaDemo": 1750.0, "il broker": 750.0})            # saldi uguali dopo il ritorno


if __name__ == "__main__":
    unittest.main()
