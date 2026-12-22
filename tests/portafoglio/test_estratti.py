"""Importazione degli estratti conto (Broker Demo CSV, BancaDemo xlsx): anteprima, sostituzione, doppioni, saldi."""
import base64
import io
import tempfile
import unittest
import zipfile
from datetime import timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from app.sicurezza import cestino
from app.config import cfg
from app.util import oggi

JSON = {"Content-Type": "application/json"}
INTESTAZIONE = ('"datetime","date","account_type","category","type","asset_class","name","symbol","shares","price","amount",'
                '"fee","tax","currency","original_amount","original_currency","fx_rate","description","transaction_id",'
                '"counterparty_name","counterparty_iban","payment_reference","mcc_code"\n')


def riga_tr(quando, categoria, tipo, classe, nome, simbolo, quote, prezzo, importo, commissione, tasse, ident):
    campi = [quando, quando[:10], "DEFAULT", categoria, tipo, classe, nome, simbolo, quote, prezzo, importo, commissione, tasse,
             "EUR", "", "", "", "descrizione " + tipo, ident, "", "", "", ""]
    return ",".join(f'"{c}"' for c in campi) + "\n"


def xlsx_bancademo(righe):
    """Un xlsx minimo come quello di BancaDemo: (data valuta, data, voce, importo, disponibile)."""
    stringhe, celle = [], []

    def s(testo):
        stringhe.append(testo)
        return len(stringhe) - 1
    celle.append(f'<row r="5"><c r="B5" t="s"><v>{s("Data valuta")}</v></c></row>')
    for i, (valuta, data, voce, importo, disponibile) in enumerate(righe, start=6):
        celle.append(f'<row r="{i}"><c r="B{i}" t="s"><v>{s(valuta)}</v></c><c r="C{i}" t="s"><v>{s(data)}</v></c>'
                     f'<c r="D{i}" t="s"><v>{s(voce)}</v></c><c r="F{i}"><v>{importo}</v></c><c r="H{i}"><v>{disponibile}</v></c></row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("xl/sharedStrings.xml", f'<sst {ns}>' + "".join(f"<si><t>{t}</t></si>" for t in stringhe) + "</sst>")
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {ns}><sheetData>' + "".join(celle) + "</sheetData></worksheet>")
    return buf.getvalue()


def b64(dati: bytes) -> str:
    return base64.b64encode(dati).decode()


class TestEstratti(unittest.TestCase):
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

    def test_broker_demo_sostituisce_e_non_duplica(self):
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "1000"}))
            self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Alfa", "valuta": "EUR", "isin": "IE0000000001"},
                "operazione": {"data": giorno, "quantita": "10", "prezzo": "100"}, "prezzo_manuale": {"prezzo": "110"}}))
            csv = INTESTAZIONE
            csv += riga_tr(f"{giorno}T08:00:00Z", "TRADING", "BUY", "FUND", "Alfa", "IE0000000001", "6", "90", "-540.00", "-1.00", "", "a1")
            csv += riga_tr(f"{giorno}T09:00:00Z", "TRADING", "BUY", "FUND", "Alfa", "IE0000000001", "4", "95", "-380.00", "-1.00", "", "a2")
            csv += riga_tr(f"{giorno}T10:00:00Z", "TRADING", "BUY", "STOCK", "Beta Spa", "IT0000000001", "2", "50", "-100.00", "-1.00", "", "b1")
            csv += riga_tr(f"{giorno}T11:00:00Z", "TRADING", "SELL", "STOCK", "Beta Spa", "IT0000000001", "-2", "60", "120.00", "-1.00", "", "b2")
            csv += riga_tr(f"{giorno}T12:00:00Z", "CASH", "INTEREST_PAYMENT", "", "", "", "", "", "7.00", "", "-2.00", "i1")
            corpo = {"contenuto": b64(csv.encode()), "saldo_reale": "1010"}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["operazioni_sostituite"], 1)
            self.assertEqual(a["operazioni_nuove"], 4)
            self.assertEqual([s["nome"] for s in a["strumenti_nuovi"]], ["Beta Spa"])
            self.assertTrue(a["strumenti_nuovi"][0]["chiuso"])
            self.assertEqual(a["saldo"]["dopo"], 1010.0)
            # l'anteprima non cambia nulla
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"], 1000.0)
            r = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(r["scritto"]["operazioni"], 4)
            p = self.ok(c.get("/api/panoramica"))
            self.assertEqual(p["conti"][0]["saldo"], 1010.0)
            alfa = next(x for x in p["posizioni"] if x["nome"] == "Fondo Alfa")
            self.assertEqual(float(alfa["quantita"]), 10.0)
            self.assertAlmostEqual(float(alfa["prezzo_medio"]), (540 + 380 + 2) / 10, places=2)
            beta = next(x for x in p["posizioni"] if x["nome"] == "Beta Spa")
            self.assertTrue(beta["chiusa"])
            self.assertAlmostEqual(float(beta["realizzato_eur"]), 120 - 1 - (100 + 1), places=2)
            self.assertEqual(p["realizzato_investimenti"] is not None, True)
            # una seconda importazione non scrive nulla
            r2 = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(r2["scritto"], {"operazioni": 0, "strumenti": 0, "movimenti": 0, "dividendi": 0, "tolte": 0, "corrette": 0})
            # anche senza righe nuove l'importazione si annota, per la chiusura del mese
            voce = next(v for v in self.ok(c.get("/api/v2/chiusura"))["voci"] if v["id"].startswith("estratto:"))
            self.assertTrue(voce["fatto"], voce)

    def test_righe_non_lette_si_segnalano(self):
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "1000"}))
            csv = INTESTAZIONE
            csv += riga_tr(f"{giorno}T08:00:00Z", "TRADING", "BUY", "STOCK", "Beta Spa", "IT0000000001", "2", "50", "-100.00", "-1.00", "", "b1")
            csv += riga_tr(f"{giorno}T09:00:00Z", "CORPORATE_ACTION", "SPLIT", "STOCK", "Beta Spa", "IT0000000001", "1.5", "", "", "", "", "s1")
            csv += riga_tr(f"{giorno}T10:00:00Z", "TRADING", "SAVEBACK", "STOCK", "Beta Spa", "IT0000000001", "0.1", "", "", "", "", "s2")
            a = self.ok(c.post("/api/estratti/anteprima", json={"contenuto": b64(csv.encode())}, headers=JSON))
            self.assertEqual(len(a["problemi"]), 2, a["problemi"])
            self.assertIn("Frazionamento", a["problemi"][0])
            self.assertIn("TRADING / SAVEBACK", a["problemi"][1])
            csv = INTESTAZIONE + riga_tr(f"{giorno}T08:00:00Z", "TRADING", "BUY", "DERIVATIVE", "Short 100 $", "DE000XX00000", "10", "2", "-20.00", "-1.00", "", "d1")
            a = self.ok(c.post("/api/estratti/anteprima", json={"contenuto": b64(csv.encode())}, headers=JSON))
            self.assertEqual(len(a["problemi"]), 1, a["problemi"])
            self.assertIn("derivato", a["problemi"][0])

    def test_quantita_che_non_tornano_non_si_importa(self):
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "0"}))
            self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Alfa", "valuta": "EUR", "isin": "IE0000000001"},
                "operazione": {"data": giorno, "quantita": "10", "prezzo": "100"}, "prezzo_manuale": {"prezzo": "110"}}))
            csv = INTESTAZIONE + riga_tr(f"{giorno}T08:00:00Z", "TRADING", "BUY", "FUND", "Alfa", "IE0000000001", "7", "90", "-630", "", "", "z1")
            corpo = {"contenuto": b64(csv.encode())}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["strumenti"][0]["azione"], "da controllare")
            r = c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON)
            self.assertEqual(r.status_code, 422)
            self.assertEqual(float(next(x for x in self.ok(c.get("/api/panoramica"))["posizioni"])["quantita"]), 10.0)

    def test_bancademo_movimenti_saldo_e_doppioni(self):
        d = oggi().strftime("%d/%m/%Y")
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "BancaDemo", "tipo": "conto_corrente", "saldo": "1000"}))
            # le righe non sono in ordine cronologico, come nel file vero
            file = xlsx_bancademo([(d, d, "Stipendio", 50, 1040.0), (d, d, "Caffe", -10, 990.0)])
            corpo = {"contenuto": b64(file)}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(len(a["movimenti"]), 2)
            self.assertEqual(a["saldo_banca"], 1040.0)
            self.assertEqual(a["saldo"]["rettifica"], 0.0)
            self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"], 1040.0)
            r2 = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(r2["scritto"]["movimenti"], 0)
            # il nuovo estratto accorcia il testo di un movimento già importato: non deve tornare doppio
            file2 = xlsx_bancademo([(d, d, "Stipendio   milano   it", 50, 1040.0), (d, d, "Caffe", -10, 990.0),
                               (d, d, "Pane", -5, 1035.0)])
            a2 = self.ok(c.post("/api/estratti/anteprima", json={"contenuto": b64(file2)}, headers=JSON))
            self.assertEqual([m["descrizione"] for m in a2["movimenti"]], ["Pane"])
            self.assertEqual(a2["saldo"]["rettifica"], 0.0)

    def _conto_dal(self, c, nome, saldo, giorno):
        """Un conto con il saldo iniziale a una data passata (l'API lo mette a oggi)."""
        import sqlite3
        ident = self.ok(c.post("/api/conti", json={"nome": nome, "tipo": "conto_corrente", "saldo": saldo}))["id"]
        con = sqlite3.connect(cfg.percorso_db)
        con.execute("UPDATE movimenti SET data = ? WHERE conto_id = ? AND tipo = 'saldo_iniziale'", (giorno.isoformat(), ident))
        con.commit()
        con.close()
        return ident

    def test_estratto_vecchio_non_annulla_i_movimenti_piu_recenti(self):
        o = oggi()
        fine = o - timedelta(days=3)
        d = fine.strftime("%d/%m/%Y")
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo = self._conto_dal(c, "BancaDemo", "1000", o - timedelta(days=5))
            # un'uscita scritta a mano dopo la fine dell'estratto, che il file non ha
            self.ok(c.post("/api/movimenti", json={"conto_id": bancademo, "tipo": "uscita", "importo": "200",
                                                   "data": o.isoformat(), "descrizione": "Bonifico a il broker"}))
            file = xlsx_bancademo([(d, d, "Caffe", -10, 990.0)])
            corpo = {"contenuto": b64(file), "conto_id": bancademo}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["saldo"]["rettifica"], 0.0)          # senza il controllo sarebbe +200
            self.assertTrue(any("non allineo il saldo" in p for p in a["problemi"]), a["problemi"])
            self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"], 790.0)

    def test_bonifico_a_mano_collegato_dopo_la_fine_allinea_lo_stesso(self):
        o = oggi()
        fine = o - timedelta(days=3)
        d = fine.strftime("%d/%m/%Y")
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo = self._conto_dal(c, "BancaDemo", "1000", o - timedelta(days=5))
            # scritto a mano il giorno dopo la riga della banca: si collega, quindi non blocca l'allineamento
            self.ok(c.post("/api/movimenti", json={"conto_id": bancademo, "tipo": "uscita", "importo": "500",
                                                   "data": (fine + timedelta(days=1)).isoformat(), "descrizione": "Bonifico PAC"}))
            file = xlsx_bancademo([(d, d, "Bonifico a Broker Demo", -500, 500.0), (d, d, "Caffe", -10, 490.0)])
            a = self.ok(c.post("/api/estratti/anteprima", json={"contenuto": b64(file), "conto_id": bancademo}, headers=JSON))
            self.assertEqual([m["importo"] for m in a["movimenti_collegati"]], [-500.0])
            self.assertEqual(a["problemi"], [])
            self.assertEqual(a["saldo_banca"], 490.0)
            self.assertEqual(a["saldo"]["rettifica"], 0.0)

    def test_movimenti_scritti_a_mano_non_si_duplicano(self):
        o = oggi()
        d = o.strftime("%d/%m/%Y")
        with TestClient(self.app, base_url="http://localhost") as c:
            bancademo = self.ok(c.post("/api/conti", json={"nome": "BancaDemo", "tipo": "conto_corrente", "saldo": "1000"}))["id"]
            tr = self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "10"}))["id"]
            # bonifico del PAC e interessi registrati a mano (come dalla carta «Da fare»)
            self.ok(c.post("/api/trasferimenti", json={"da_conto_id": bancademo, "a_conto_id": tr, "importo": "500",
                                                       "data": o.isoformat(), "descrizione": "Bonifico PAC"}))
            self.ok(c.post("/api/movimenti", json={"conto_id": tr, "tipo": "entrata", "importo": "6.24",
                                                   "data": o.isoformat(), "descrizione": "Interessi maturati"}))

            file = xlsx_bancademo([(d, d, "Bonifico a Broker Demo", -500, 500.0), (d, d, "Caffe", -10, 490.0)])
            corpo = {"contenuto": b64(file), "conto_id": bancademo}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual([m["descrizione"] for m in a["movimenti"]], ["Caffe"])
            self.assertEqual([m["importo"] for m in a["movimenti_collegati"]], [-500.0])
            self.assertEqual(a["saldo"]["rettifica"], 0.0)
            self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            r2 = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(r2["scritto"]["movimenti"], 0)

            csv = (INTESTAZIONE
                   + riga_tr(f"{o.isoformat()}T08:00:00Z", "CASH", "INTEREST_PAYMENT", "", "", "", "", "", "6.24", "", "", "i1")
                   + riga_tr(f"{o.isoformat()}T09:00:00Z", "CASH", "CUSTOMER_INBOUND", "", "", "", "", "", "500", "", "", "b1"))
            corpo = {"contenuto": b64(csv.encode()), "conto_id": tr}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["movimenti"], [])
            self.assertEqual(sorted(m["importo"] for m in a["movimenti_collegati"]), [6.24, 500.0])
            self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            saldi = {k["nome"]: k["saldo"] for k in self.ok(c.get("/api/panoramica"))["conti"]}
            self.assertEqual(saldi, {"BancaDemo": 490.0, "Broker Demo": 516.24})

    def test_acquisti_del_pac_scritti_a_mano_si_correggono(self):
        """«Registra il PAC» scrive quantità calcolate con l'ultimo prezzo: l'estratto le collega e le corregge
        (stesso strumento, data entro 4 giorni, importo simile) invece di dire che le quantità non tornano."""
        o = oggi()
        ieri = (o - timedelta(days=1)).isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            tr = self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "1000"}))["id"]
            comparto = self.ok(c.post("/api/v2/comparti", json={"nome": "Broker Demo", "cassa_id": tr}))["id"]
            alfa = self.ok(c.post("/api/posizioni", json={
                "strumento": {"classe": "etf", "fonte": "manuale", "nome": "Fondo Alfa", "valuta": "EUR", "isin": "IE0000000001"},
                "operazione": {"data": "2026-01-05", "quantita": "1", "prezzo": "100", "comparto_id": comparto},
                "prezzo_manuale": {"prezzo": "120"}}))["id"]
            self.ok(c.post("/api/v2/pac/registra", json={"data": ieri, "comparto_id": comparto, "acquisti": [
                {"strumento_id": alfa, "quantita": "2.06", "prezzo": "121.21"}]}))          # 249,69 €
            prima = self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"]

            csv = INTESTAZIONE + riga_tr(f"{o.isoformat()}T08:00:00Z", "TRADING", "BUY", "FUND", "Alfa", "IE0000000001",
                                         "2.0661", "121", "-250.00", "", "", "p1")
            corpo = {"contenuto": b64(csv.encode()), "conto_id": tr}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["problemi"], [])
            self.assertEqual(a["operazioni_nuove"], 0)
            self.assertEqual(len(a["operazioni_corrette"]), 1)
            self.assertEqual((a["operazioni_corrette"][0]["quantita_prima"], a["operazioni_corrette"][0]["quantita"]), (2.06, 2.0661))
            self.assertIn("corregge 1 acquisto", a["strumenti"][0]["azione"])
            r = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual((r["scritto"]["operazioni"], r["scritto"]["corrette"]), (0, 1))
            p = self.ok(c.get("/api/panoramica"))
            self.assertEqual(float(next(x for x in p["posizioni"] if x["nome"] == "Fondo Alfa")["quantita"]), 3.0661)
            # la cassa segue il nuovo importo: da −249,69 a −250,00
            self.assertEqual(round(p["conti"][0]["saldo"] - prima, 2), -0.31)
            ops = [m for m in self.ok(c.get("/api/v2/movimenti?perimetro=tutto"))["righe"] if m["genere"] == "operazione"]
            pac = next(m for m in ops if m["data"][:10] == o.isoformat())
            self.assertEqual((float(pac["quantita"]), float(pac["prezzo"])), (2.0661, 121.0))
            # una seconda importazione non tocca più niente
            r2 = self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual((r2["scritto"]["operazioni"], r2["scritto"]["corrette"]), (0, 0))

    def test_interessi_stimati_si_correggono(self):
        """Interessi registrati dalla carta «Da fare» con l'importo stimato: l'estratto li collega e li corregge."""
        o = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            tr = self.ok(c.post("/api/conti", json={"nome": "Broker Demo", "tipo": "conto_corrente", "saldo": "100"}))["id"]
            self.ok(c.post("/api/v2/interessi/registra", json={"conto_id": tr, "data": o, "importo": "6,10"}))
            csv = INTESTAZIONE + riga_tr(f"{o}T08:00:00Z", "CASH", "INTEREST_PAYMENT", "", "", "", "", "", "6.24", "", "", "i9")
            corpo = {"contenuto": b64(csv.encode()), "conto_id": tr}
            a = self.ok(c.post("/api/estratti/anteprima", json=corpo, headers=JSON))
            self.assertEqual(a["movimenti"], [])
            self.assertEqual([(m["importo"], m["importo_banca"]) for m in a["movimenti_collegati"]], [(6.1, 6.24)])
            self.assertEqual(a["saldo"]["dopo"], 106.24)
            self.ok(c.post("/api/estratti/importa", json={**corpo, "conferma": True}, headers=JSON))
            self.assertEqual(self.ok(c.get("/api/panoramica"))["conti"][0]["saldo"], 106.24)
            # un'entrata qualsiasi con importo diverso non si collega
            self.ok(c.post("/api/movimenti", json={"conto_id": tr, "tipo": "entrata", "importo": "6", "data": o, "descrizione": "Rimborso"}))
            csv2 = INTESTAZIONE + riga_tr(f"{o}T09:00:00Z", "CASH", "INTEREST_PAYMENT", "", "", "", "", "", "6.30", "", "", "i10")
            a = self.ok(c.post("/api/estratti/anteprima", json={"contenuto": b64(csv2.encode()), "conto_id": tr}, headers=JSON))
            self.assertEqual(len(a["movimenti"]), 1)

    def test_file_non_riconosciuto(self):
        with TestClient(self.app, base_url="http://localhost") as c:
            r = c.post("/api/estratti/anteprima", json={"contenuto": b64(b"ciao")}, headers=JSON)
            self.assertEqual(r.status_code, 422)


if __name__ == "__main__":
    unittest.main()
