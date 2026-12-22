"""Test della chiusura del mese guidata (app/contabilita/chiusura.py, rotte /api/v2/chiusura)."""
import json
from datetime import date

from app import db
from app.contabilita import chiusura, motore, quadratura
from app.util import ErroreDati

from .test_motore import BaseDb

OGGI = date(2026, 12, 3)
COPIA_OK = {"attiva": True, "giorni": 1, "errore": None, "prova": {"giorno": "2026-12-02", "riuscita": True}}


class TestChiusura(BaseDb):
    def prepara(self, con):
        self.cassa = self.conto(con, "Broker")
        cid = self.comparto(con, "Nucleo", self.cassa)
        self.etf = self.strumento(con, "ETF", ter="0,2")
        self.prezzo(con, self.etf, "2026-11-01", "100")
        self.movimento(con, self.cassa, "2026-11-01", "2000", natura="versamento")
        self.operazione(con, self.etf, "acquisto", "2026-11-01", "10", "100", cid, cassa=self.cassa)
        return motore.Archivio(con, oggi=OGGI)

    def voci(self, r):
        return {v["id"]: v for v in r["voci"]}

    def test_mese_chiuso_e_voci_iniziali(self):
        with db.apri() as con:
            a = self.prepara(con)
            r = chiusura.calcola(con, a, COPIA_OK)
        self.assertEqual((r["mese"], r["nome"]), ("2026-11", "novembre 2026"))
        v = self.voci(r)
        self.assertFalse(v[f"estratto:{self.cassa}"]["fatto"])
        self.assertFalse(v["controllo"]["fatto"])
        self.assertFalse(v["resoconto"]["fatto"])
        self.assertTrue(v["ter"]["fatto"])                     # l'ETF ha il TER
        self.assertTrue(v["fasce"]["fatto"])                   # senza fasce nessuna classe è fuori
        self.assertTrue(v["copia"]["fatto"])
        self.assertFalse(v["categorie"]["fatto"])              # il versamento del 1/11 non ha categoria
        self.assertEqual(v["categorie"]["testo"], "un movimento di novembre senza categoria")
        self.assertEqual(r["fatte"], 3)

    def test_categorie_tutte_date(self):
        with db.apri() as con:
            a = self.prepara(con)
            con.execute("UPDATE movimenti SET categoria = 'Stipendio' WHERE natura = 'versamento'")
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))["categorie"]
        self.assertTrue(v["fatto"])
        self.assertEqual(v["testo"], "tutti i movimenti di novembre hanno una categoria")

    def test_gennaio_chiude_dicembre(self):
        with db.apri() as con:
            self.prepara(con)
            r = chiusura.calcola(con, motore.Archivio(con, oggi=date(2027, 1, 2)), COPIA_OK)
        self.assertEqual(r["mese"], "2026-12")

    def test_estratto_e_controllo_dopo_l_importazione(self):
        with db.apri() as con:
            a = self.prepara(con)
            quadratura.confronta(con, a, {"strumenti": {str(self.etf): "10"}})   # controllo del 3/12, tutto torna
            chiusura.annota_estratto(con, self.cassa, date(2026, 12, 2))
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))
            self.assertTrue(v[f"estratto:{self.cassa}"]["fatto"])
            self.assertTrue(v["controllo"]["fatto"])
            chiusura.annota_estratto(con, self.cassa, date(2026, 12, 4))       # estratto importato dopo il controllo
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))
            self.assertFalse(v["controllo"]["fatto"])
            chiusura.annota_estratto(con, self.cassa, date(2026, 11, 28))      # importato il mese prima: non conta
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))
            self.assertFalse(v[f"estratto:{self.cassa}"]["fatto"])

    def test_controllo_con_differenze(self):
        with db.apri() as con:
            a = self.prepara(con)
            quadratura.confronta(con, a, {"strumenti": {str(self.etf): "9"}})
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))
        self.assertFalse(v["controllo"]["fatto"])
        self.assertIn("una differenza", v["controllo"]["testo"])

    def test_ter_mancante_e_copia_vecchia(self):
        with db.apri() as con:
            a = self.prepara(con)
            con.execute("UPDATE strumenti SET ter = '' WHERE id = ?", (self.etf,))
            a = motore.Archivio(con, oggi=OGGI)
            v = self.voci(chiusura.calcola(con, a, {"attiva": True, "giorni": 10}))
            self.assertFalse(v["ter"]["fatto"])
            self.assertIn("ETF", v["ter"]["testo"])
            self.assertFalse(v["copia"]["fatto"])
            self.assertFalse(self.voci(chiusura.calcola(con, a, {"attiva": False}))["copia"]["fatto"])
            # copia recente ma non provata questo mese, o prova non riuscita: da fare, con «Prova»
            for prova in (None, {"giorno": "2026-11-30", "riuscita": True}, {"giorno": "2026-12-02", "riuscita": False}):
                v = self.voci(chiusura.calcola(con, a, {**COPIA_OK, "prova": prova}))["copia"]
                self.assertEqual((v["fatto"], v["azione"]), (False, "prova"))

    def test_segna_a_mano(self):
        with db.apri() as con:
            a = self.prepara(con)
            chiusura.segna(con, a, "resoconto")
            v = self.voci(chiusura.calcola(con, a, COPIA_OK))
            self.assertTrue(v["resoconto"]["fatto"] and v["resoconto"]["a_mano"])
            self.assertEqual(json.loads(con.execute("SELECT valore FROM impostazioni WHERE chiave = 'chiusura_2026-11'").fetchone()[0]),
                             ["resoconto"])
            chiusura.segna(con, a, "resoconto", False)
            self.assertFalse(self.voci(chiusura.calcola(con, a, COPIA_OK))["resoconto"]["fatto"])
            with self.assertRaises(ErroreDati):
                chiusura.segna(con, a, "inventata")

    def test_rotte(self):
        from fastapi.testclient import TestClient
        from app.main import app
        with db.apri() as con:
            self.prepara(con)
        with TestClient(app, base_url="http://localhost") as c:
            r = c.get("/api/v2/chiusura")
            self.assertEqual(r.status_code, 200, r.text)
            r = c.post("/api/v2/chiusura/segna", json={"voce": "resoconto"})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertTrue(self.voci(r.json())["resoconto"]["fatto"])
            self.assertEqual(c.post("/api/v2/chiusura/segna", json={"voce": "x"}).status_code, 422)
