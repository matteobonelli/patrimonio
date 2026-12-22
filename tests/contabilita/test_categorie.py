"""Test delle categorie dei movimenti (app/contabilita/categorie.py) e del riepilogo «spese e risparmio» del resoconto."""
import tempfile
from decimal import Decimal
import unittest
from datetime import date
from pathlib import Path

from fastapi.testclient import TestClient

from app import db
from app.config import cfg
from app.contabilita import categorie, motore, resoconto, struttura
from app.sicurezza import cestino
from app.util import ErroreDati, oggi

from .test_motore import ORA, BaseDb

REGOLE = [{"contiene": "pastofast", "categoria": "Cibo a domicilio"},
          {"contiene": "Trenoexpress", "categoria": "Trasporti"},
          {"contiene": "stipendio", "categoria": "Stipendio"},
          {"contiene": "tren", "categoria": "Altro"}]


class TestRegole(unittest.TestCase):
    def test_confronto_senza_maiuscole_e_spazi(self):
        self.assertEqual(categorie.categoria_per(REGOLE, "Pastofast a1b2c3d4           bologna       it"), "Cibo a domicilio")
        self.assertEqual(categorie.categoria_per([{"contiene": "cento  gusti", "categoria": "Bar"}],
                                                 "Cento gusti              torino"), "Bar")
        self.assertEqual(categorie.categoria_per(REGOLE, "Telefonia italia"), "")
        self.assertEqual(categorie.categoria_per(REGOLE, ""), "")

    def test_vince_la_prima_regola(self):
        self.assertEqual(categorie.categoria_per(REGOLE, "Trenoexpress - pt wl"), "Trasporti")

    def test_controllo(self):
        self.assertEqual(categorie.controlla_regole([{"contiene": " a  b ", "categoria": "C"}, {"contiene": "", "categoria": ""}]),
                         [{"contiene": "a b", "categoria": "C"}])
        with self.assertRaises(ErroreDati):
            categorie.controlla_regole([{"contiene": "a", "categoria": ""}])
        with self.assertRaises(ErroreDati):
            categorie.controlla_regole([{"contiene": "A", "categoria": "x"}, {"contiene": "a", "categoria": "y"}])

    def test_solo_movimenti_liberi(self):
        self.assertTrue(categorie.libero("uscita", ""))
        self.assertTrue(categorie.libero("entrata", "versamento"))
        self.assertFalse(categorie.libero("entrata", "interessi"))
        self.assertFalse(categorie.libero("rettifica", ""))
        self.assertFalse(categorie.libero("trasferimento", ""))
        self.assertFalse(categorie.libero("uscita", "", gruppo="abc"))
        self.assertFalse(categorie.libero("uscita", "", operazione_id=3))

    def test_riepilogo_con_rimborso_e_trasferimento(self):
        righe = [{"natura": "versamento", "categoria": "Stipendio", "importo": 2000},
                 {"natura": "prelievo", "categoria": "Trasporti", "importo": -222.40},
                 {"natura": "versamento", "categoria": "Trasporti", "importo": 119},     # rimborso del treno
                 {"natura": "prelievo", "categoria": "", "importo": -7.99},
                 {"natura": "interessi", "categoria": "", "importo": 6.24},
                 {"natura": "trasferimento", "categoria": "", "importo": -500},        # verso il broker: non è spesa
                 {"natura": "rettifica", "categoria": "", "importo": -0.02}]
        r = categorie.riepilogo(righe)
        self.assertAlmostEqual(r["entrate"], 2006.24)
        self.assertAlmostEqual(r["spese"], -111.39)
        self.assertAlmostEqual(r["risparmio"], 1894.85)
        self.assertEqual(r["risparmio_pct"], 94.4)
        self.assertEqual([x["categoria"] for x in r["per_spesa"]], ["Trasporti", categorie.SENZA])
        self.assertAlmostEqual(r["per_spesa"][0]["importo"], -103.40)
        self.assertEqual(r["senza_categoria"], 1)
        self.assertEqual(r["trasferimenti"], -500)


    def test_senza_categorie_entrate_e_spese_separate(self):
        righe = [{"natura": "versamento", "categoria": "", "importo": 2000},
                 {"natura": "prelievo", "categoria": "", "importo": -393.14},
                 {"natura": "rimborso", "categoria": "", "importo": 1000}]           # rimborso di un titolo: capitale
        r = categorie.riepilogo(righe)
        self.assertAlmostEqual(r["entrate"], 2000)
        self.assertAlmostEqual(r["spese"], -393.14)
        self.assertAlmostEqual(r["risparmio"], 1606.86)
        self.assertEqual([x["categoria"] for x in r["per_spesa"]], [categorie.SENZA])
        self.assertEqual([x["categoria"] for x in r["per_entrata"]], [categorie.SENZA])

class TestChiaveDescrizione(unittest.TestCase):
    def test_chiavi(self):
        casi = {"Sumup  *bianchi anna": "bianchi anna",
                "Negozi riuniti spa- la    torino         it": "negozi riuniti spa- la",
                "Pastofast a1b2c3d4 bologna": "pastofast",
                "Cento806                 asti      it": "cento806",
                "Bonifico SEPA a favore di Mario Rossi": "mario rossi",
                "Bonifico eseguito": "", "": "", None: ""}
        for descrizione, chiave in casi.items():
            self.assertEqual(categorie.chiave_descrizione(descrizione), chiave, descrizione)

    def test_la_regola_della_chiave_prende_la_descrizione(self):
        for d in ("Sumup  *bianchi anna", "Pastofast a1b2c3d4 bologna", "Negozi riuniti spa- la    torino   it"):
            regola = [{"contiene": categorie.chiave_descrizione(d), "categoria": "X"}]
            self.assertEqual(categorie.categoria_per(regola, d), "X", d)


class TestCategorieDb(BaseDb):
    def mov(self, con, conto, descrizione, euro, tipo="uscita", natura="", categoria="", gruppo=None):
        return con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, descrizione, categoria, creato_il,
                                                     natura, gruppo) VALUES (?, '2026-11-10', ?, ?, ?, ?, ?, ?, ?)""",
                           (conto, int(euro * 100), tipo, descrizione, categoria, ORA, natura, gruppo)).lastrowid

    def test_applica_solo_alle_vuote_e_libere(self):
        with db.apri() as con:
            conto = self.conto(con, "Banca")
            pastofast = self.mov(con, conto, "Pastofast abc", -10)
            scritta = self.mov(con, conto, "Pastofast def", -5, categoria="Regali")
            interessi = self.mov(con, conto, "Stipendio interessi", 3, tipo="entrata", natura="interessi")
            giro = self.mov(con, conto, "Stipendio girato", -100, tipo="trasferimento", gruppo="g1")
            categorie.salva_regole(con, REGOLE)
            self.assertEqual([m["id"] for m in categorie.da_applicare(con)], [pastofast])
            self.assertEqual(categorie.applica(con), 1)
            leggi = lambda i: con.execute("SELECT categoria FROM movimenti WHERE id = ?", (i,)).fetchone()[0]
            self.assertEqual(leggi(pastofast), "Cibo a domicilio")
            self.assertEqual(leggi(scritta), "Regali")
            self.assertEqual(leggi(interessi), "")
            self.assertEqual(leggi(giro), "")
            self.assertEqual(categorie.applica(con), 0)

    def test_resoconto_ha_le_categorie(self):
        with db.apri() as con:
            conto = self.conto(con, "Banca")
            self.comparto(con, "Conto", conto)
            self.mov(con, conto, "Saldo", 1000, tipo="saldo_iniziale")
            con.execute("UPDATE movimenti SET data = '2026-10-01'")
            self.mov(con, conto, "Accredito dello stipendio", 2000, tipo="entrata", categoria="Stipendio")
            self.mov(con, conto, "Spesa", -300, categoria="Spesa")
            a = motore.Archivio(con, oggi=date(2026, 12, 5))
            r = resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), "2026-11")
        c = r["conti"]["categorie"]
        self.assertEqual(c["entrate"], 2000)
        self.assertEqual(c["spese"], -300)
        self.assertEqual(c["risparmio"], 1700)
        self.assertEqual(c["risparmio_pct"], 85.0)
        # mesi di autonomia: liquidità a fine novembre 2700, spese medie di ottobre (0) e novembre (300) = 150
        au = r["autonomia"]
        self.assertEqual(au["liquidita"], 2700)
        self.assertEqual(au["mesi_usati"], ["ottobre 2026", "novembre 2026"])
        self.assertEqual(au["spesa_media"], 150)
        self.assertEqual(au["mesi"], 18.0)

    def test_autonomia_senza_mesi_parziali_e_imposte(self):
        with db.apri() as con:
            conto = self.conto(con, "Banca")
            self.comparto(con, "Conto", conto)
            self.mov(con, conto, "Saldo", 1000, tipo="saldo_iniziale")
            con.execute("UPDATE movimenti SET data = '2026-10-15'")      # ottobre è parziale: non conta
            self.mov(con, conto, "Spesa", -200)                          # senza categoria: conta come spesa
            self.mov(con, conto, "Imposta", -50, tipo="uscita", natura="imposta")   # imposta: no
            a = motore.Archivio(con, oggi=date(2026, 12, 5))
            dicembre = resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), "2026-12")
            ottobre = resoconto.calcola(con, a, struttura.perimetro(con, "tutto"), "2026-10")
        au = dicembre["autonomia"]                       # mese in corso: si guardano i mesi chiusi prima
        self.assertEqual(au["mesi_usati"], ["novembre 2026"])
        self.assertEqual(au["spesa_media"], 200)
        self.assertEqual(au["senza_categoria"], 200)
        self.assertEqual(au["liquidita"], 750)
        self.assertEqual(au["mesi"], 3.8)
        self.assertIsNone(ottobre["autonomia"])          # nessun mese intero
        self.assertIsNone(au["obiettivo"])               # nessun obiettivo scritto

    def test_obiettivo_del_fondo_di_emergenza(self):
        with db.apri() as con:
            conto = self.conto(con, "Banca")
            self.comparto(con, "Conto", conto)
            self.mov(con, conto, "Saldo", 1000, tipo="saldo_iniziale")
            con.execute("UPDATE movimenti SET data = '2026-10-01'")
            self.mov(con, conto, "Accredito dello stipendio", 2000, tipo="entrata", categoria="Stipendio")
            self.mov(con, conto, "Spesa", -300, categoria="Spesa")
            a = motore.Archivio(con, oggi=date(2026, 12, 5))
            p = struttura.perimetro(con, "tutto")
            # liquidità 2700, spesa media 150 al mese
            self.assertEqual(resoconto.salva_obiettivo(con, "24"), 24)
            ob = resoconto.calcola(con, a, p, "2026-11")["autonomia"]["obiettivo"]
            self.assertEqual(ob, {"mesi": 24.0, "importo": 3600, "differenza": -900, "pct": 75.0, "raggiunto": False})
            self.assertEqual(resoconto.salva_obiettivo(con, "6,5"), Decimal("6.5"))
            ob = resoconto.calcola(con, a, p, "2026-11")["autonomia"]["obiettivo"]
            self.assertEqual((ob["importo"], ob["differenza"], ob["raggiunto"]), (975, 1725, True))
            for sbagliato in ("-1", "61", "abc"):
                with self.assertRaises(ErroreDati):
                    resoconto.salva_obiettivo(con, sbagliato)
            self.assertIsNone(resoconto.salva_obiettivo(con, ""))       # vuoto: niente obiettivo
            self.assertIsNone(resoconto.leggi_obiettivo(con))


    def test_suggerimenti_raggruppati_e_senza_quelli_gia_presi(self):
        with db.apri() as con:
            conto = self.conto(con, "Banca")
            self.mov(con, conto, "Bianchi anna", -5.5)
            self.mov(con, conto, "Sumup  *bianchi anna", -5.5)
            self.mov(con, conto, "Cartoleria blu", -5.5)
            self.mov(con, conto, "Pastofast abc", -10)                       # lo prende già una regola
            self.mov(con, conto, "Bonifico eseguito", -100)               # generico: niente suggerimento
            self.mov(con, conto, "Bianchi anna", -5.5, categoria="Bar")  # ha già la categoria
            categorie.salva_regole(con, REGOLE)
            s = categorie.suggerimenti(con)
            self.assertEqual([(x["contiene"], x["quanti"], x["importo"]) for x in s],
                             [("bianchi anna", 2, -11.0), ("cartoleria blu", 1, -5.5)])
            self.assertEqual(len(categorie.senza_categoria(con, "2026-11-01", "2026-11-30")), 5)
            self.assertEqual(categorie.senza_categoria(con, "2026-12-01", "2026-12-31"), [])

class TestApiCategorie(unittest.TestCase):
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

    def test_flusso(self):
        giorno = oggi().isoformat()
        with TestClient(self.app, base_url="http://localhost") as c:
            self.ok(c.post("/api/conti", json={"nome": "Banca", "tipo": "conto_corrente", "saldo": "1000"}))
            conto = self.ok(c.get("/api/v2/struttura"))["casse"][0]["id"]
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "importo": "12", "data": giorno,
                                                   "descrizione": "Pastofast xyz"}))
            r = self.ok(c.put("/api/v2/categorie/regole", json={"regole": REGOLE}))
            self.assertEqual(r["da_applicare"], 1)
            self.assertEqual(len(self.ok(c.get("/api/v2/categorie"))["da_applicare"]), 1)
            self.assertEqual(self.ok(c.post("/api/v2/categorie/applica", json={}))["cambiati"], 1)
            # un movimento nuovo prende la categoria dalle regole, se non ne ha una scritta
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "importo": "30", "data": giorno,
                                                   "descrizione": "Biglietto Trenoexpress"}))
            self.ok(c.post("/api/movimenti", json={"conto_id": conto, "tipo": "uscita", "importo": "5", "data": giorno,
                                                   "descrizione": "Pastofast", "categoria": "Regali"}))
            movimenti = {m["descrizione"]: m for m in self.ok(c.get("/api/movimenti"))["movimenti"]}
            self.assertEqual(movimenti["Pastofast xyz"]["categoria"], "Cibo a domicilio")
            self.assertEqual(movimenti["Biglietto Trenoexpress"]["categoria"], "Trasporti")
            self.assertEqual(movimenti["Pastofast"]["categoria"], "Regali")
            # correzione a mano e rifiuto sui movimenti che non sono entrate o uscite libere
            mid = movimenti["Pastofast xyz"]["id"]
            self.ok(c.put(f"/api/v2/movimenti/{mid}/categoria", json={"categoria": "Svago"}))
            self.assertEqual({m["id"]: m["categoria"] for m in self.ok(c.get("/api/movimenti"))["movimenti"]}[mid], "Svago")
            saldo = [m for m in self.ok(c.get("/api/movimenti"))["movimenti"] if m["tipo"] == "saldo_iniziale"][0]
            r = c.put(f"/api/v2/movimenti/{saldo['id']}/categoria", json={"categoria": "Svago"})
            self.assertNotEqual(r.status_code, 200)
            r = c.put("/api/v2/categorie/regole", json={"regole": [{"contiene": "x", "categoria": ""}]})
            self.assertNotEqual(r.status_code, 200)
            r = c.post("/api/v2/autonomia/obiettivo", json={"mesi": "6"})
            self.assertEqual(self.ok(r), {"mesi": 6.0})
            self.assertEqual(c.post("/api/v2/autonomia/obiettivo", json={"mesi": "100"}).status_code, 422)
            self.assertEqual(self.ok(c.post("/api/v2/autonomia/obiettivo", json={"mesi": ""})), {"mesi": None})


if __name__ == "__main__":
    unittest.main()
