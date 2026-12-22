"""Test dell'intera applicazione su un database temporaneo, senza chiamate a Internet
(solo conti e strumenti con prezzo manuale in euro)."""
import os
import sqlite3
import tempfile
import time
import unittest
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import cfg
from app.util import data_it, oggi

JSON = {"Content-Type": "application/json"}


class TestApi(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        cfg.finnhub_key = cfg.twelvedata_key = cfg.coingecko_key = ""
        cfg.rete_locale = False
        from app.main import app
        self.app = app

    def tearDown(self):
        self.cartella.cleanup()

    def client(self):
        return TestClient(self.app, base_url="http://localhost")

    def ok(self, risposta):
        self.assertEqual(risposta.status_code, 200, risposta.text)
        return risposta.json()

    def test_conti_e_movimenti(self):
        with self.client() as c:
            conto = self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "conto_corrente", "saldo": "1.000,50"}))["id"]
            self.assertEqual(c.post("/api/conti", json={"nome": "conto", "tipo": "contanti"}).status_code, 422)
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "data": oggi().isoformat(),
                                                   "importo": "200,25", "descrizione": "Spesa", "categoria": "Casa"}))
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "entrata", "data": oggi().isoformat(),
                                                   "importo": "50"}))
            pan = self.ok(c.get("/api/panoramica"))
            self.assertEqual(pan["conti"][0]["saldo"], 850.25)

            # Aggiornamento rapido: la differenza diventa una rettifica.
            self.assertEqual(self.ok(c.post(f"/api/conti/{conto}/saldo", json={"saldo": "900"}))["differenza"], 49.75)
            elenco = self.ok(c.get("/api/movimenti", params={"conto_id": conto}))
            self.assertEqual(elenco["totale"], 4)
            rettifica = next(m for m in elenco["movimenti"] if m["tipo"] == "rettifica")
            self.assertEqual(rettifica["importo"], 49.75)
            self.assertEqual(elenco["categorie"], ["Casa"])

            # Modifica ed eliminazione ricalcolano il saldo.
            spesa = next(m for m in elenco["movimenti"] if m["tipo"] == "uscita")
            self.ok(c.put(f"/api/movimenti/{spesa['id']}", json={"conto_id": conto, "tipo": "uscita",
                          "data": oggi().isoformat(), "importo": "100", "descrizione": "Spesa"}))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"], 1000.25)
            self.ok(c.request("DELETE", f"/api/movimenti/{rettifica['id']}", headers=JSON))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["totale"], 950.50)

            # Date future e importi non validi vengono rifiutati con un messaggio.
            domani = (oggi() + timedelta(days=1)).isoformat()
            r = c.post("/api/movimenti", json={"conto_id": conto, "tipo": "entrata", "data": domani, "importo": "5"})
            self.assertEqual(r.status_code, 422)
            self.assertIn("futuro", r.json()["errore"])
            self.assertEqual(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "entrata",
                             "data": oggi().isoformat(), "importo": "abc"}).status_code, 422)

    def test_posizione_manuale_operazioni_e_prezzo(self):
        btp = {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP 2030", "valuta": "EUR", "isin": "IT0005422891"}
        acquisto = {"data": oggi().isoformat(), "quantita": "10000", "prezzo": "98", "commissioni": "10"}
        with self.client() as c:
            # Senza prezzo non viene salvato nulla all'insaputa dell'utente.
            r = c.post("/api/posizioni", json={"strumento": btp, "operazione": acquisto})
            self.assertEqual((r.status_code, r.json()["codice"]), (422, "prezzo_mancante"))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["posizioni"], [])

            sid = self.ok(c.post("/api/posizioni", json={"strumento": btp, "operazione": acquisto,
                                                         "prezzo_manuale": {"prezzo": "99,5"}}))["id"]
            p = self.ok(c.get("/api/panoramica"))["posizioni"][0]
            self.assertEqual((p["stato"], p["valore_eur"], p["costo_eur"], p["guadagno_eur"]),
                             ("manuale", 9950.0, 9810.0, 140.0))
            self.assertEqual(p["prezzo_medio"], 98.1)
            self.assertEqual(p["quotazione"], "percentuale")

            # Una vendita superiore al posseduto viene rifiutata e non lascia tracce.
            vendita = {"strumento_id": sid, "tipo": "vendita", "data": oggi().isoformat(), "quantita": "20000", "prezzo": "99"}
            self.assertEqual(c.post("/api/operazioni", json=vendita).status_code, 422)
            self.ok(c.post("/api/operazioni", json={**vendita, "quantita": "4000"}))
            dettaglio = self.ok(c.get(f"/api/strumenti/{sid}"))
            self.assertEqual(len(dettaglio["operazioni"]), 2)
            p = self.ok(c.get("/api/panoramica"))["posizioni"][0]
            self.assertEqual((p["quantita"], p["costo_eur"], p["realizzato_eur"]), (6000.0, 5886.0, 36.0))
            # La data dell'ultimo acquisto (non della vendita) serve alla routine del mese.
            self.assertEqual(p["ultimo_acquisto"], acquisto["data"])

            # Eliminare l'acquisto renderebbe incoerente la vendita: rifiutato.
            compra = next(o for o in dettaglio["operazioni"] if o["tipo"] == "acquisto")
            self.assertEqual(c.request("DELETE", f"/api/operazioni/{compra['id']}", headers=JSON).status_code, 422)

            self.ok(c.post(f"/api/strumenti/{sid}/prezzi", json={"prezzo": "101", "data": oggi().isoformat()}))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["posizioni"][0]["valore_eur"], 6060.0)
            self.ok(c.request("DELETE", f"/api/strumenti/{sid}", headers=JSON))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["totale"], 0)

    def test_csv_andata_e_ritorno(self):
        with self.client() as c:
            conto = self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "conto_corrente", "saldo": "1234,56"}))["id"]
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "data": oggi().isoformat(),
                                                   "importo": "34,56", "descrizione": "Bolletta; luce", "categoria": "Casa"}))
            self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP 2030", "valuta": "EUR"},
                "operazione": {"data": oggi().isoformat(), "quantita": "5000", "prezzo": "97,25"},
                "prezzo_manuale": {"prezzo": "98"}}))
            esportati = {}
            for nome in ("conti", "movimenti", "operazioni", "storico", "prezzi_manuali"):
                r = c.get(f"/api/csv/{nome}")
                self.assertEqual(r.status_code, 200)
                self.assertTrue(r.content.startswith(b"\xef\xbb\xbf"))
                esportati[nome] = r.content.decode("utf-8-sig")
            self.assertIn("Conto;Conto corrente;1200;", esportati["conti"])
            self.assertIn(f'Conto;{data_it(oggi())};uscita;-34,56;"Bolletta; luce";Casa', esportati["movimenti"])
            self.assertIn("5000;97,25;EUR;0;1", esportati["operazioni"])
            prima = self.ok(c.get("/api/panoramica"))

            # Anteprima con righe non valide: vengono elencate, le altre restano importabili.
            sporco = esportati["movimenti"] + "Conto;31/02/2026;entrata;10;;\r\nInesistente;01/01/2026;entrata;10;;\r\nConto;01/01/2026;entrata;abc;;\r\n"
            anteprima = self.ok(c.post("/api/csv/movimenti/anteprima", json={"testo": sporco}))
            self.assertEqual((anteprima["valide"], anteprima["errori_totali"]), (2, 3))
            self.assertEqual([e["riga"] for e in anteprima["errori"]], [4, 5, 6])
            self.assertEqual(c.post("/api/csv/movimenti/anteprima", json={"testo": "a,b,c\n1,2,3"}).status_code, 422)

            # Sostituzione completa nell'ordine consigliato: il patrimonio torna identico.
            for nome in ("conti", "movimenti", "operazioni", "prezzi_manuali", "storico"):
                esito = self.ok(c.post(f"/api/csv/{nome}/importa", json={"testo": esportati[nome], "modalita": "sostituisci"}))
                self.assertEqual(esito["scartate_totali"], 0, (nome, esito))
            dopo = self.ok(c.get("/api/panoramica"))
            self.assertEqual((dopo["totale"], dopo["liquidita"]), (prima["totale"], prima["liquidita"]))
            self.assertEqual(dopo["posizioni"][0]["valore_eur"], 4900.0)

            # «Aggiungi» somma i movimenti; una vendita impossibile viene scartata ed elencata.
            self.ok(c.post("/api/csv/movimenti/importa", json={"testo": esportati["movimenti"], "modalita": "aggiungi"}))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["liquidita"], 2400.0)
            vendita = esportati["operazioni"].splitlines()[0] + "\r\n" + \
                f"BTP 2030;;;obbligazione;manuale;;;EUR;percentuale;vendita;{data_it(oggi())};9000;99;EUR;0;1\r\n"
            esito = self.ok(c.post("/api/csv/operazioni/importa", json={"testo": vendita, "modalita": "aggiungi"}))
            self.assertEqual((esito["importate"], esito["scartate_totali"]), (0, 1))

    def test_storico_ricostruito_senza_inventare_valori(self):
        g = lambda n: (oggi() - timedelta(days=n)).isoformat()
        with self.client() as c:
            conto = self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "conto_corrente"}))["id"]
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "entrata", "data": g(10), "importo": "1000"}))
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "entrata", "data": g(2), "importo": "500"}))
            sid = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "obbligazione", "fonte": "manuale", "nome": "BTP", "valuta": "EUR"},
                "operazione": {"data": g(6), "quantita": "1000", "prezzo": "100"}, "forza": True}))["id"]
            self.ok(c.post(f"/api/strumenti/{sid}/prezzi", json={"prezzo": "100", "data": g(3)}))
        con = sqlite3.connect(cfg.percorso_db)
        con.execute("DELETE FROM storico")
        con.execute("INSERT INTO storico (data, totale_cent, liquidita_cent) VALUES (?, 100000, 100000)", (g(7),))
        con.commit()
        con.close()
        with self.client() as c:
            for _ in range(100):
                pan = self.ok(c.get("/api/panoramica"))
                if pan["ricostruzione"]["stato"] == "completata":
                    break
                time.sleep(0.05)
            # Si parte dal primo movimento (10 giorni fa), non dal primo valore salvato (7 giorni fa).
            self.assertEqual(pan["ricostruzione"]["ricostruiti"], 6)        # 10, 9 e 8 giorni fa, poi 3, 2 e 1
            self.assertEqual(pan["ricostruzione"]["vuoti"], 3)              # 6, 5 e 4 giorni fa: BTP senza prezzo
            from app import db                                     # la rotta /api/storico non c'è più: si legge il registro
            from app.portafoglio import storico
            with db.apri() as con:
                punti = {p["data"]: p for p in storico.leggi(con, oggi() - timedelta(days=30))}
            self.assertEqual((punti[g(9)]["totale"], punti[g(9)]["origine"]), (1000.0, "ricostruito"))
            self.assertNotIn(g(5), punti)
            self.assertEqual((punti[g(3)]["totale"], punti[g(3)]["origine"]), (2000.0, "ricostruito"))
            self.assertEqual(punti[g(1)]["totale"], 2500.0)
            for p in punti.values():        # il totale diviso per classe somma sempre al totale
                self.assertAlmostEqual(sum(p["classi"].values()), p["totale"], places=2)
            self.assertEqual(set(punti[g(1)]["classi"]), {"liquidita", "azione", "etf", "cripto", "obbligazione"})
            self.assertEqual(punti[oggi().isoformat()]["origine"], "live")
            # La variazione del mese confronta il totale di adesso con un valore dello storico.
            mese = next(v for v in pan["variazioni_periodo"] if v["id"] == "mese")
            self.assertEqual(mese["variazione"], round(pan["totale"] - punti[mese["dal"]]["totale"], 2))

    def test_protezione(self):
        with self.client() as c:
            self.assertEqual(c.get("/api/panoramica", headers={"Host": "sito-malevolo.example"}).status_code, 403)
            self.assertEqual(c.get("/api/panoramica", headers={"Host": "192.168.1.20:8000"}).status_code, 403)
            self.assertEqual(c.post("/api/conti", content="nome=x", headers={"Content-Type": "text/plain"}).status_code, 415)
            self.assertEqual(c.post("/api/conti", json={"nome": "x", "tipo": "contanti"},
                                    headers={"Origin": "https://altro.example"}).status_code, 403)
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"], [])
            cfg.rete_locale = True
            self.assertEqual(c.get("/api/panoramica", headers={"Host": "192.168.1.20:8000"}).status_code, 200)
            self.assertEqual(c.get("/api/panoramica", headers={"Host": "8.8.8.8"}).status_code, 403)

    def test_copia_di_sicurezza(self):
        with self.client() as c:
            self.ok(c.post("/api/conti", json={"nome": "Conto", "tipo": "contanti", "saldo": "10"}))
            r = c.get("/api/backup")
            self.assertEqual(r.status_code, 200)
            percorso = Path(self.cartella.name) / "copia.db"
            percorso.write_bytes(r.content)
            con = sqlite3.connect(percorso)
            self.assertEqual(con.execute("SELECT nome FROM conti").fetchone()[0], "Conto")
            con.close()


if __name__ == "__main__":
    unittest.main()
