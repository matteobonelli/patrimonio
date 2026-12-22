"""Test del motore contabile per comparti e casse: migrazione 27, rateo, flussi del perimetro, TWRR e MWRR."""
import sqlite3
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

from app import db
from app.config import cfg
from app.contabilita import indicatori, motore, obbligazioni, struttura
from app.db.migrazioni import MIGRAZIONI

ORA = "2026-01-01T00:00:00Z"


class BaseDb(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()

    def tearDown(self):
        self.cartella.cleanup()

    def conto(self, con, nome):
        return con.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES (?, 'conto_corrente', ?)", (nome, ORA)).lastrowid

    def comparto(self, con, nome, cassa=None):
        cid = con.execute("INSERT INTO comparti (nome, cassa_id, creato_il) VALUES (?, ?, ?)", (nome, cassa, ORA)).lastrowid
        if cassa:
            con.execute("INSERT INTO comparti_casse VALUES (?, ?)", (cid, cassa))
        return cid

    def strumento(self, con, nome="ETF", valuta="EUR", classe="etf", **altro):
        campi = {"classe": classe, "nome": nome, "fonte": "manuale", "valuta": valuta, "creato_il": ORA, **altro}
        return con.execute(f"INSERT INTO strumenti ({', '.join(campi)}) VALUES ({', '.join('?' * len(campi))})",
                           tuple(campi.values())).lastrowid

    def operazione(self, con, sid, tipo, giorno, q, prezzo, comparto, *, commissioni="0", rateo="0", imposte="0", dest=None, cassa=None):
        oid = con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, commissioni, cambio,
                             creato_il, comparto_id, rateo, imposte, comparto_dest_id) VALUES (?, ?, ?, ?, ?, 'EUR', ?, '1', ?, ?, ?, ?, ?)""",
                          (sid, tipo, giorno, q, prezzo, commissioni, ORA, comparto, rateo, imposte, dest)).lastrowid
        if cassa:
            a = motore.Archivio(con)
            importo = a.totale_eur(a.op_per_id[oid])
            cent = int((-importo if tipo == "acquisto" else importo) * 100)
            con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il, operazione_id, natura)
                           VALUES (?, ?, ?, 'investimento', ?, ?, 'regolamento')""", (cassa, giorno, cent, ORA, oid))
        return oid

    def movimento(self, con, conto, giorno, euro, tipo="entrata", natura="", comparto=None, gruppo=None):
        con.execute("""INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il, natura, comparto_id, gruppo)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""", (conto, giorno, int(Decimal(euro) * 100), tipo, ORA, natura, comparto, gruppo))

    def prezzo(self, con, sid, giorno, prezzo):
        con.execute("INSERT INTO prezzi_manuali (strumento_id, data, prezzo, inserito_il) VALUES (?, ?, ?, ?)", (sid, giorno, prezzo, ORA))


class TestMigrazione32(unittest.TestCase):
    """Da 31 a 32: il PAC salvato resta com'era e nascono le colonne della quota minima, vuote."""

    def test_colonne_quota_minima(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "vecchio.db"
            db.inizializza()
            with db.apri() as con:
                con.execute("DROP TABLE pac_mensili")
                con.execute("CREATE TABLE pac_mensili (aggregazione_id INTEGER PRIMARY KEY, importo TEXT NOT NULL)")
                con.execute("INSERT INTO pac_mensili (aggregazione_id, importo) VALUES (0, '500')")
                con.execute("PRAGMA user_version = 31")
            db.inizializza()
            with db.apri() as con:
                self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(MIGRAZIONI))
                r = con.execute("SELECT * FROM pac_mensili").fetchone()
                self.assertEqual((r["importo"], r["quota_minima_pct"], r["quota_minima_strumento_id"]), ("500", None, None))


class TestMigrazione28(unittest.TestCase):
    """Da 27 a 28: nasce la tabella delle fasce, vuota; obiettivi e dati esistenti non cambiano."""

    def test_tabella_fasce(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "vecchio.db"
            db.inizializza()
            with db.apri() as con:
                sid = con.execute("INSERT INTO strumenti (classe, nome, fonte, valuta, creato_il) VALUES ('etf', 'Fondo', 'manuale', 'EUR', ?)", (ORA,)).lastrowid
                con.execute("INSERT INTO obiettivi_strumenti (aggregazione_id, strumento_id, pct) VALUES (0, ?, '100')", (sid,))
                con.execute("DROP TABLE fasce_classi")
                con.execute("PRAGMA user_version = 27")
            db.inizializza()
            with db.apri() as con:
                self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(MIGRAZIONI))
                self.assertEqual(con.execute("SELECT COUNT(*) FROM fasce_classi").fetchone()[0], 0)
                self.assertEqual(con.execute("SELECT pct FROM obiettivi_strumenti").fetchone()[0], "100")


class TestMigrazione27(unittest.TestCase):
    """Un database alla versione 26 con un conto Broker Demo: posizioni e saldi identici dopo l'aggiornamento."""

    def test_regolamenti_e_compensazione(self):
        with tempfile.TemporaryDirectory() as cartella:
            cfg.percorso_db = Path(cartella) / "vecchio.db"
            db.inizializza()
            with db.apri() as con:
                # riporta il database alla forma della versione 26: niente comparti, operazioni senza comparto
                con.execute("DELETE FROM comparti")
                con.execute("PRAGMA user_version = 26")
                k = con.execute("INSERT INTO conti (nome, tipo, creato_il) VALUES ('Broker Demo', 'conto_corrente', ?)", (ORA,)).lastrowid
                con.execute("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (?, '2026-01-10', 100000, 'saldo_iniziale', ?)", (k, ORA))
                con.execute("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (?, '2026-01-20', -50000, 'rettifica', ?)", (k, ORA))
                sid = con.execute("INSERT INTO strumenti (classe, nome, fonte, valuta, creato_il) VALUES ('etf', 'Physical Gold ETC', 'manuale', 'EUR', ?)", (ORA,)).lastrowid
                con.execute("DELETE FROM strumenti_classi")
                for g, tipo in (("2026-01-05", "acquisto"), ("2026-01-15", "acquisto"), ("2026-01-18", "vendita")):
                    con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, commissioni, creato_il)
                                   VALUES (?, ?, ?, '5', '100', 'EUR', '1', ?)""", (sid, tipo, g, ORA))
            db.inizializza()
            with db.apri() as con:
                self.assertEqual(con.execute("PRAGMA user_version").fetchone()[0], len(MIGRAZIONI))
                comparto = con.execute("SELECT * FROM comparti").fetchone()
                self.assertEqual(comparto["nome"], "Broker Demo")
                self.assertEqual(comparto["cassa_id"], k)
                self.assertEqual(con.execute("SELECT COUNT(*) FROM operazioni WHERE comparto_id = ?", (comparto["id"],)).fetchone()[0], 3)
                # solo le due operazioni dopo il saldo iniziale hanno il regolamento
                self.assertEqual(con.execute("SELECT COUNT(*) FROM movimenti WHERE natura = 'regolamento'").fetchone()[0], 2)
                self.assertEqual(con.execute("SELECT SUM(importo_cent) FROM movimenti WHERE conto_id = ?", (k,)).fetchone()[0], 50000)
                self.assertEqual(con.execute("SELECT classe FROM strumenti_classi").fetchone()[0], "materie_prime")


class TestRateo(unittest.TestCase):
    BTP = {"valuta": "EUR", "classe": "obbligazione", "cedola_pct": "4", "scadenza": "2030-03-01", "frequenza": 2, "convenzione": "ACT/ACT"}

    def test_periodo_cedolare(self):
        self.assertEqual(obbligazioni.periodo_cedolare(date(2026, 5, 10), date(2030, 3, 1), 2), (date(2026, 3, 1), date(2026, 9, 1)))
        # scadenza a fine mese: le date si fermano all'ultimo giorno del mese
        self.assertEqual(obbligazioni.periodo_cedolare(date(2026, 3, 10), date(2030, 8, 31), 2), (date(2026, 2, 28), date(2026, 8, 31)))

    def test_act_act(self):
        r = obbligazioni.rateo_per_cento(self.BTP, date(2026, 6, 1))          # 92 giorni su 184, metà di 4
        self.assertAlmostEqual(float(r), 2 * 92 / 184, places=10)

    def test_altre_convenzioni(self):
        for conv, atteso in (("ACT/360", 4 * 92 / 360), ("ACT/365", 4 * 92 / 365), ("30E/360", 4 * 90 / 360)):
            r = obbligazioni.rateo_per_cento({**self.BTP, "convenzione": conv}, date(2026, 6, 1))
            self.assertAlmostEqual(float(r), atteso, places=10)

    def test_non_determinabile(self):
        self.assertIsNone(obbligazioni.rateo_per_cento({**self.BTP, "valuta": "USD"}, date(2026, 6, 1)))
        self.assertIsNone(obbligazioni.rateo_per_cento({**self.BTP, "frequenza": 0}, date(2026, 6, 1)))
        self.assertEqual(obbligazioni.rateo_per_cento(self.BTP, date(2031, 1, 1)), 0)

    def test_giorni_30e(self):
        self.assertEqual(obbligazioni.giorni_30e360(date(2026, 1, 31), date(2026, 3, 1)), 31)


class TestXirr(unittest.TestCase):
    def test_dieci_per_cento_univoco(self):
        r = indicatori.xirr([(date(2025, 1, 1), -1000.0), (date(2026, 1, 1), 1100.0)])
        self.assertAlmostEqual(r["tasso"], 0.10, places=6)
        self.assertTrue(r["univoco"])

    def test_soluzioni_multiple(self):
        # −100, +230, −132: valore attuale nullo al 10% e al 20%
        r = indicatori.xirr([(date(2024, 1, 1), -100.0), (date(2025, 1, 1), 230.0), (date(2026, 1, 1), -132.0)])
        self.assertFalse(r["univoco"])

    def test_annualizza(self):
        self.assertAlmostEqual(indicatori.annualizza(0.21, 730), 0.10, places=6)


class TestPerimetriEFlussi(BaseDb):
    def test_bonifico_interno_non_e_un_apporto(self):
        with db.apri() as con:
            a, b = self.conto(con, "A"), self.conto(con, "B")
            self.movimento(con, a, "2026-01-01", "1000", tipo="saldo_iniziale")
            self.movimento(con, a, "2026-01-10", "-300", tipo="trasferimento", gruppo="g1")
            self.movimento(con, b, "2026-01-10", "300", tipo="trasferimento", gruppo="g1")
            arch = motore.Archivio(con, oggi=date(2026, 1, 31))
            tutto = struttura.perimetro(con, "tutto")
            self.assertEqual(sum(g.flusso for g in arch.serie(tutto)), 1000)
            solo_a = struttura.Perimetro("x", "A", set(), {a})
            self.assertEqual(sum(g.flusso for g in arch.serie(solo_a)), 700)

    def test_cassa_condivisa_e_acquisto_fuori_perimetro(self):
        with db.apri() as con:
            k = self.conto(con, "Broker")
            c1, c2 = self.comparto(con, "Nucleo", k), self.comparto(con, "Satellite", k)
            sid = self.strumento(con)
            self.movimento(con, k, "2026-01-01", "10000", tipo="saldo_iniziale")
            self.operazione(con, sid, "acquisto", "2026-01-05", "10", "100", c1, cassa=k)
            self.operazione(con, sid, "acquisto", "2026-01-06", "5", "100", c2, cassa=k)
            self.prezzo(con, sid, "2026-01-05", "100")
            self.assertEqual(struttura.tipo_cassa(con)[k]["tipo"], "condivisa")
            arch = motore.Archivio(con, oggi=date(2026, 1, 10))
            # Solo il comparto Nucleo (senza la cassa): l'acquisto pagato dalla cassa esterna è un apporto di 1000
            p = struttura.Perimetro("x", "Nucleo", {c1}, set())
            serie = arch.serie(p)
            self.assertEqual(sum(g.flusso for g in serie), 1000)
            self.assertEqual(serie[-1].valore, 1000)
            # Nucleo + cassa: l'acquisto di Satellite fa uscire 500 dal perimetro
            p = struttura.Perimetro("x", "Nucleo+cassa", {c1}, {k})
            self.assertEqual(sum(g.flusso for g in arch.serie(p)), 10000 - 500)

    def test_imposte_pagate_da_cassa_esterna(self):
        with db.apri() as con:
            k, banca = self.conto(con, "Broker"), self.conto(con, "Banca")
            c = self.comparto(con, "Nucleo", k)
            self.movimento(con, k, "2026-01-01", "1000", tipo="saldo_iniziale")
            self.movimento(con, banca, "2026-01-01", "1000", tipo="saldo_iniziale")
            self.movimento(con, banca, "2026-01-20", "-34.20", tipo="uscita", natura="imposta", comparto=c)
            arch = motore.Archivio(con, oggi=date(2026, 1, 31))
            p = struttura.perimetro(con, f"c{c}")
            r = indicatori.calcola(arch, p)
            self.assertEqual(r["indicatori"]["imposte"]["valore"], 34.2)
            self.assertEqual(r["indicatori"]["profitto"]["valore"], -34.2)     # il bollo pesa sul comparto
            self.assertEqual(r["indicatori"]["valore"]["valore"], 1000)

    def test_trasferimento_titoli_conserva_il_carico(self):
        with db.apri() as con:
            c1, c2 = self.comparto(con, "A"), self.comparto(con, "B")
            sid = self.strumento(con)
            self.operazione(con, sid, "acquisto", "2026-01-05", "10", "100", c1, commissioni="10")
            self.operazione(con, sid, "trasferimento", "2026-01-10", "4", "0", c1, dest=c2)
            self.operazione(con, sid, "vendita", "2026-01-15", "4", "120", c2)
            arch = motore.Archivio(con, oggi=date(2026, 1, 31))
            libro = arch.libro()
            self.assertEqual(libro[(sid, c1)].quantita, 6)
            self.assertEqual(libro[(sid, c1)].costo_eur, Decimal("606"))
            self.assertEqual(libro[(sid, c2)].quantita, 0)
            self.assertEqual(libro[(sid, c2)].realizzato_eur, Decimal("480") - Decimal("404"))


class TestRendimenti(BaseDb):
    def test_twrr_neutralizza_i_versamenti(self):
        with db.apri() as con:
            k = self.conto(con, "Broker")
            c = self.comparto(con, "Nucleo", k)
            sid = self.strumento(con)
            self.movimento(con, k, "2026-01-01", "1000", tipo="saldo_iniziale")
            self.operazione(con, sid, "acquisto", "2026-01-01", "10", "100", c, cassa=k)
            self.prezzo(con, sid, "2026-01-01", "100")
            self.prezzo(con, sid, "2026-01-09", "110")              # +10% (il giorno prima del nuovo versamento)
            self.movimento(con, k, "2026-01-10", "1100", tipo="entrata")
            self.operazione(con, sid, "acquisto", "2026-01-10", "10", "110", c, cassa=k)
            self.prezzo(con, sid, "2026-01-20", "99")               # −10%
            arch = motore.Archivio(con, oggi=date(2026, 1, 20))
            r = indicatori.calcola(arch, struttura.perimetro(con, "tutto"))
            i = r["indicatori"]
            self.assertAlmostEqual(i["twrr"]["valore"], -1.0, places=6)        # 1,1 × 0,9 − 1
            self.assertEqual(i["capitale_netto"]["valore"], 2100)
            self.assertEqual(i["valore"]["valore"], 1980)
            self.assertEqual(i["profitto"]["valore"], -120)
            self.assertLess(i["mwrr"]["valore"], i["twrr"]["valore"])          # più soldi messi prima del calo
            self.assertTrue(i["twrr_annuo"]["breve"])

    def test_grande_versamento_su_base_piccola(self):
        """Il giorno di un grande acquisto pesa poco: il fattore è diviso per base + metà del flusso."""
        punti = [motore.Giorno(date(2026, 1, 1), valore=Decimal(500), flusso=Decimal(500)),
                 motore.Giorno(date(2026, 1, 2), valore=Decimal(25470), flusso=Decimal(25000))]
        tw = indicatori.twrr(punti, Decimal(0))
        self.assertAlmostEqual(tw[-1], -30 / 13000, places=6)

    def test_obbligazione_tel_quel_e_secco(self):
        with db.apri() as con:
            c = self.comparto(con, "Bond")
            sid = self.strumento(con, "BTP", classe="obbligazione", quotazione="percentuale", cedola_pct="4",
                                 scadenza="2030-03-01", frequenza=2, convenzione="ACT/ACT")
            # 10.000 nominali a 98: rateo di acquisto (92/184 × 2% × 10.000 = 100)
            self.operazione(con, sid, "acquisto", "2026-06-01", "10000", "98", c, rateo="100", imposte="-2")
            self.prezzo(con, sid, "2026-06-01", "98")
            arch = motore.Archivio(con, oggi=date(2026, 6, 1))
            self.assertEqual(arch.totale_eur(arch.operazioni[0]), Decimal("9898"))     # 9.800 + 100 − 2
            p = struttura.perimetro(con, "tutto")
            tq = indicatori.calcola(arch, p, telquel=True)["indicatori"]
            sc = indicatori.calcola(arch, p, telquel=False)["indicatori"]
            self.assertAlmostEqual(tq["valore"]["valore"], 9900, places=2)
            self.assertAlmostEqual(tq["plusvalenze"]["valore"], 2, places=2)            # rateo pagato tolto dal guadagno
            self.assertAlmostEqual(sc["valore"]["valore"], 9800, places=2)
            self.assertAlmostEqual(sc["plusvalenze"]["valore"], 2, places=2)


if __name__ == "__main__":
    unittest.main()
