"""Test dei calcoli: costo medio, guadagni, effetto cambio, variazione di oggi, stato dei prezzi."""
import sqlite3
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

from app import db
from app.portafoglio import calcoli, storico
from app.util import (UTC, ErroreDati, borsa_aperta, cambi_aperti, dec, iso, mercato_usa_aperto, testo_dec,
                      ultima_chiusura_borsa, ultima_chiusura_cambi, ultima_chiusura_usa)

USD = {"id": 1, "valuta": "USD", "quotazione": "unita"}
EUR = {"id": 2, "valuta": "EUR", "quotazione": "unita"}
BTP = {"id": 3, "valuta": "EUR", "quotazione": "percentuale"}


def op(ident, tipo, giorno, q, prezzo, valuta="USD", commissioni="0", cambio="1"):
    return {"id": ident, "tipo": tipo, "data": giorno, "quantita": q, "prezzo": prezzo,
            "valuta": valuta, "commissioni": commissioni, "cambio": cambio}


class TestCarico(unittest.TestCase):
    def test_costo_medio_con_commissioni(self):
        c = calcoli.carico(EUR, [op(1, "acquisto", "2026-01-10", "10", "100", "EUR", "5"),
                                 op(2, "acquisto", "2026-02-10", "10", "120", "EUR", "5")])
        self.assertEqual(c.quantita, 20)
        self.assertEqual(c.costo_eur, Decimal("2210"))
        self.assertEqual(c.costo_val / c.quantita, Decimal("110.5"))

    def test_vendita_parziale_mantiene_il_prezzo_medio(self):
        c = calcoli.carico(EUR, [op(1, "acquisto", "2026-01-10", "10", "100", "EUR"),
                                 op(2, "acquisto", "2026-02-10", "10", "120", "EUR"),
                                 op(3, "vendita", "2026-03-10", "5", "150", "EUR", "10")])
        self.assertEqual(c.quantita, 15)
        self.assertEqual(c.costo_eur, Decimal("1650"))               # 15 × 110
        self.assertEqual(c.realizzato_eur, Decimal("190"))           # 5×150 − 10 − 5×110

    def test_costo_in_euro_al_cambio_di_ogni_acquisto(self):
        c = calcoli.carico(USD, [op(1, "acquisto", "2026-01-10", "10", "100", cambio="1.25"),
                                 op(2, "acquisto", "2026-02-10", "10", "100", cambio="1.00")])
        self.assertEqual(c.costo_val, Decimal("2000"))
        self.assertEqual(c.costo_eur, Decimal("1800"))               # 800 + 1000

    def test_operazione_pagata_in_euro_su_strumento_in_dollari(self):
        c = calcoli.carico(USD, [op(1, "acquisto", "2026-01-10", "10", "80", "EUR", cambio="1.25")])
        self.assertEqual(c.costo_eur, Decimal("800"))
        self.assertEqual(c.costo_val, Decimal("1000"))

    def test_obbligazione_in_percentuale_del_nominale(self):
        c = calcoli.carico(BTP, [op(1, "acquisto", "2026-01-10", "10000", "98.5", "EUR", "12")])
        self.assertEqual(c.costo_eur, Decimal("9862"))
        self.assertEqual(c.costo_val / (c.quantita * calcoli.fattore(BTP)), Decimal("98.62"))

    def test_vendita_oltre_il_posseduto(self):
        with self.assertRaises(ErroreDati):
            calcoli.carico(EUR, [op(1, "acquisto", "2026-01-10", "10", "100", "EUR"),
                                 op(2, "vendita", "2026-01-09", "5", "100", "EUR")])

    def test_stesso_giorno_acquisto_prima_della_vendita(self):
        c = calcoli.carico(EUR, [op(1, "vendita", "2026-01-10", "5", "100", "EUR"),
                                 op(2, "acquisto", "2026-01-10", "10", "100", "EUR")])
        self.assertEqual(c.quantita, 5)

    def test_quantita_a_una_data_e_flussi_del_giorno(self):
        ops = [op(1, "acquisto", "2026-01-10", "10", "100", cambio="1.25"),
               op(2, "acquisto", "2026-03-01", "4", "50", cambio="1.00"),
               op(3, "vendita", "2026-03-01", "2", "60", cambio="1.00")]
        self.assertEqual(calcoli.carico(USD, ops, fino_a="2026-02-01").quantita, 10)
        c = calcoli.carico(USD, ops, giorno="2026-03-01")
        self.assertEqual((c.quantita, c.quantita_ieri), (12, 10))
        self.assertEqual((c.acquisti_oggi_eur, c.vendite_oggi_eur), (200, 120))


class TestNumeri(unittest.TestCase):
    def test_formati(self):
        self.assertEqual(dec("1.234,56"), Decimal("1234.56"))
        self.assertEqual(dec("1234.56"), Decimal("1234.56"))
        self.assertEqual(dec("0,005"), Decimal("0.005"))
        self.assertEqual(dec("1.234.567"), Decimal("1234567"))
        self.assertEqual(dec("1.234", italiano=True), Decimal("1234"))
        self.assertEqual(dec(" 12,5 € "), Decimal("12.5"))
        self.assertIsNone(dec("", obbligatorio=False))
        for sbagliato in ("abc", "1,2,3", "NaN", "Infinity"):
            with self.assertRaises(ErroreDati):
                dec(sbagliato)
        self.assertEqual(testo_dec(Decimal("3.44E-6")), "0.00000344")
        self.assertEqual(testo_dec(Decimal("100")), "100")


class TestOrari(unittest.TestCase):
    def test_mercato_usa(self):
        lunedi = datetime(2026, 11, 16, 15, 0, tzinfo=UTC)            # 10:00 a New York
        self.assertTrue(mercato_usa_aperto(lunedi))
        self.assertFalse(mercato_usa_aperto(lunedi.replace(hour=22)))  # 17:00 a New York
        self.assertFalse(mercato_usa_aperto(datetime(2026, 11, 14, 15, 0, tzinfo=UTC)))   # sabato
        self.assertEqual(ultima_chiusura_usa(lunedi), datetime(2026, 11, 13, 21, 0, tzinfo=UTC))
        self.assertEqual(ultima_chiusura_usa(lunedi.replace(hour=22)), datetime(2026, 11, 16, 21, 0, tzinfo=UTC))

    def test_borse_europee(self):
        lunedi = datetime(2026, 11, 16, 8, 30, tzinfo=UTC)             # 9:30 a Roma
        self.assertTrue(borsa_aperta("MNDO.DE", lunedi))
        self.assertFalse(borsa_aperta("MNDO.DE", lunedi.replace(hour=7)))      # 8:00 a Roma
        self.assertFalse(borsa_aperta("MNDO.MI", lunedi.replace(hour=17)))     # 18:00 a Roma
        self.assertTrue(borsa_aperta("MNDO.F", lunedi.replace(hour=17)))       # Francoforte fino alle 22
        self.assertFalse(borsa_aperta("MNDO.DE", datetime(2026, 11, 14, 10, 0, tzinfo=UTC)))  # sabato
        self.assertEqual(ultima_chiusura_borsa("MNDO.DE", lunedi), datetime(2026, 11, 13, 16, 30, tzinfo=UTC))
        self.assertEqual(ultima_chiusura_borsa("MNDO.DE", lunedi.replace(hour=17)), datetime(2026, 11, 16, 16, 30, tzinfo=UTC))
        # Con l'ora legale la chiusura delle 17:30 di Roma è alle 15:30 UTC.
        self.assertEqual(ultima_chiusura_borsa("MNDO.DE", datetime(2026, 7, 6, 18, 0, tzinfo=UTC)),
                         datetime(2026, 7, 6, 15, 30, tzinfo=UTC))

    def test_cambi(self):
        self.assertFalse(cambi_aperti(datetime(2026, 11, 14, 12, 0, tzinfo=UTC)))          # sabato
        self.assertTrue(cambi_aperti(datetime(2026, 11, 16, 12, 0, tzinfo=UTC)))
        self.assertEqual(ultima_chiusura_cambi(datetime(2026, 11, 14, 12, 0, tzinfo=UTC)),
                         datetime(2026, 11, 13, 22, 0, tzinfo=UTC))


class TestVariazioniDiPeriodo(unittest.TestCase):
    """Variazione del patrimonio nel mese e nell'anno, rispetto ai valori dello storico."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript(db.SCHEMA)

    def tearDown(self):
        self.con.close()

    def registra(self, *punti):
        self.con.executemany("INSERT INTO storico (data, totale_cent) VALUES (?, ?)", punti)

    def variazioni(self):
        """Oggi è il 16/11/2026 e il patrimonio vale 11.000 €."""
        return {v["id"]: v for v in storico.variazioni(self.con, Decimal("11000"), date(2026, 11, 16))}

    def test_confronto_con_la_fine_del_periodo_precedente(self):
        self.registra(("2025-12-30", 800000), ("2026-10-20", 990000), ("2026-10-31", 1000000),
                      ("2026-11-10", 1050000), ("2026-11-16", 1090000))
        v = self.variazioni()
        self.assertEqual(v["mese"], {"id": "mese", "dal": "2026-10-31", "intero": True,
                                     "variazione": 1000.0, "variazione_pct": 10.0})
        self.assertEqual(v["anno"], {"id": "anno", "dal": "2025-12-30", "intero": True,
                                     "variazione": 3000.0, "variazione_pct": 37.5})

    def test_storico_cominciato_a_periodo_in_corso(self):
        self.registra(("2026-11-10", 1050000), ("2026-11-16", 1090000))
        v = self.variazioni()
        self.assertEqual((v["mese"]["dal"], v["mese"]["intero"], v["mese"]["variazione"]), ("2026-11-10", False, 500.0))
        self.assertEqual((v["anno"]["dal"], v["anno"]["intero"]), ("2026-11-10", False))

        self.registra(("2026-09-15", 880000))               # il mese ha un valore precedente, l'anno no
        v = self.variazioni()
        self.assertEqual((v["mese"]["dal"], v["mese"]["intero"]), ("2026-09-15", True))
        self.assertEqual((v["anno"]["dal"], v["anno"]["intero"], v["anno"]["variazione_pct"]), ("2026-09-15", False, 25.0))

    def test_senza_valori_precedenti_a_oggi_non_c_e_confronto(self):
        self.assertEqual(self.variazioni(), {})
        self.registra(("2026-11-16", 1090000))              # solo il valore di oggi
        self.assertEqual(self.variazioni(), {})


class TestMesi(unittest.TestCase):
    """Mese per mese: variazione, effetto mercato e versamenti netti."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript(db.SCHEMA)
        self.con.execute("INSERT INTO strumenti (id, classe, nome, fonte, valuta, creato_il) VALUES (1, 'etf', 'ETF', 'yahoo', 'EUR', 'x')")

    def tearDown(self):
        self.con.close()

    def punto(self, giorno, liquidita, etf):
        self.con.execute("""INSERT INTO storico (data, totale_cent, liquidita_cent, etf_cent, completo, origine)
                            VALUES (?, ?, ?, ?, 1, 'prova')""", (giorno, liquidita + etf, liquidita, etf))

    def acquisto(self, giorno, euro_, tipo="acquisto"):
        self.con.execute("""INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, cambio, creato_il)
                            VALUES (1, ?, ?, '1', ?, 'EUR', '1', 'x')""", (tipo, giorno, str(euro_)))

    def test_mercato_e_versamenti_si_separano(self):
        # Fine ottobre: 1.000 € di liquidità e 9.000 € di ETF. In novembre arrivano 2.000 € di stipendio,
        # se ne investono 500 (pagati dal conto) e il mercato fa +300.
        self.punto("2026-10-31", 100000, 900000)
        self.acquisto("2026-11-05", 500)
        self.punto("2026-11-16", 100000 + 200000 - 50000, 900000 + 50000 + 30000)
        [nov] = storico.mesi(self.con)
        self.assertEqual((nov["mese"], nov["dal"], nov["al"], nov["intero"]), ("2026-11", "2026-10-31", "2026-11-16", True))
        self.assertEqual(nov["variazione"], 2300.0)
        self.assertEqual(nov["mercato"], 300.0)
        self.assertEqual(nov["versamenti"], 2000.0)
        self.assertEqual(nov["acquisti_netti"], 500.0)
        self.assertEqual(nov["rendimento_pct"], round(300 / (9000 + 250) * 100, 2))

    def test_una_vendita_conta_come_acquisto_negativo_e_il_primo_mese_e_parziale(self):
        self.punto("2026-11-10", 0, 1000000)
        self.acquisto("2026-11-12", 400, "vendita")
        self.punto("2026-11-16", 40000, 1000000 - 40000 + 20000)     # +400 € in conto, −400 € di ETF, +200 € di mercato
        [nov] = storico.mesi(self.con)
        self.assertFalse(nov["intero"])
        self.assertEqual((nov["mercato"], nov["versamenti"], nov["acquisti_netti"]), (200.0, 0.0, -400.0))
    def test_senza_almeno_due_valori_non_c_e_nulla(self):
        self.assertEqual(storico.mesi(self.con), [])
        self.punto("2026-11-16", 100, 100)
        self.assertEqual(storico.mesi(self.con), [])


class TestPanoramica(unittest.TestCase):
    """Usa un database in memoria con una posizione in dollari, una cripto, un BTP e un conto."""

    def setUp(self):
        self.con = sqlite3.connect(":memory:")
        self.con.row_factory = sqlite3.Row
        self.con.executescript(db.SCHEMA)
        self.ora = datetime(2026, 11, 16, 15, 30, tzinfo=UTC)         # lunedì, mercato USA aperto
        e = self.con.execute
        e("INSERT INTO conti (id, nome, tipo, creato_il) VALUES (1, 'Conto', 'conto_corrente', 'x')")
        e("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (1, '2026-11-01', 100000, 'saldo_iniziale', 'x')")
        e("INSERT INTO movimenti (conto_id, data, importo_cent, tipo, creato_il) VALUES (1, '2026-11-16', 50000, 'entrata', 'x')")
        for ident, classe, nome, fonte, valuta, quotazione in (
                (1, "azione", "Acme", "finnhub", "USD", "unita"), (2, "cripto", "Bitcoin", "kraken", "EUR", "unita"),
                (3, "obbligazione", "BTP", "manuale", "EUR", "percentuale")):
            e("INSERT INTO strumenti (id, classe, nome, simbolo, fonte, valuta, quotazione, creato_il) VALUES (?,?,?,?,?,?,?,'x')",
              (ident, classe, nome, nome.upper(), fonte, valuta, quotazione))
        for sid, giorno, q, prezzo, valuta, cambio in (
                (1, "2026-10-01", "10", "100", "USD", "1.25"), (2, "2026-10-01", "0.5", "40000", "EUR", "1"),
                (3, "2026-10-01", "10000", "98", "EUR", "1"), (1, "2026-11-16", "5", "108", "USD", "1.08")):
            e("INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, cambio, creato_il) VALUES (?, 'acquisto', ?, ?, ?, ?, ?, 'x')",
              (sid, giorno, q, prezzo, valuta, cambio))
        self.prezzo(1, "110", "105", self.ora - timedelta(seconds=30))
        self.prezzo(2, "50000", "49000", self.ora - timedelta(seconds=30))
        e("INSERT INTO prezzi_manuali (strumento_id, data, prezzo, inserito_il) VALUES (3, '2026-11-10', '99', 'x')")
        e("INSERT INTO cambi_attuali VALUES ('USD', '1.10', '1.05', '2026-11-16', ?, ?)", (iso(self.ora), iso(self.ora)))

    def tearDown(self):
        self.con.close()

    def prezzo(self, sid, prezzo, prec, scaricato, quotato=None):
        self.con.execute("INSERT OR REPLACE INTO prezzi_attuali VALUES (?, ?, ?, ?, ?, 1, NULL)",
                         (sid, prezzo, prec, iso(quotato or scaricato), iso(scaricato)))

    def ctx(self, **modifiche):
        base = dict(ora=self.ora, oggi=date(2026, 11, 16), aperto=True, ultima_chiusura=ultima_chiusura_usa(self.ora),
                    cambi_aperti=True, ultima_chiusura_cambi=ultima_chiusura_cambi(self.ora), cambi_live=True)
        return calcoli.Contesto(**{**base, **modifiche})

    def pos(self, pan, nome):
        return next(p for p in pan["posizioni"] if p["nome"] == nome)

    def test_valori_guadagni_e_totale(self):
        pan = calcoli.panoramica(self.con, self.ctx())
        acme = self.pos(pan, "Acme")
        self.assertEqual(acme["valore_eur"], 1500.0)                       # 15 × 110 / 1,10
        self.assertEqual(acme["costo_eur"], 1300.0)                        # 1000/1,25 + 540/1,08
        self.assertEqual(acme["guadagno_eur"], 200.0)
        self.assertEqual(acme["stato"], "ok")
        self.assertEqual(self.pos(pan, "Bitcoin")["valore_eur"], 25000.0)
        btp = self.pos(pan, "BTP")
        self.assertEqual((btp["valore_eur"], btp["stato"], btp["data_manuale"]), (9900.0, "manuale", "2026-11-10"))
        self.assertEqual(pan["liquidita"], 1500.0)
        self.assertEqual(pan["totale"], 1500 + 1500 + 25000 + 9900)
        self.assertFalse(pan["parziale"] or pan["dati_vecchi"])
        quote = {r["classe"]: r["quota"] for r in pan["ripartizione"]}
        self.assertAlmostEqual(sum(quote.values()), 100, delta=0.2)

    def test_guadagno_totale_degli_investimenti(self):
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual((pan["investimenti"], pan["costo_investimenti"]), (36400.0, 31100.0))   # costo: 1300 + 20000 + 9800
        self.assertEqual((pan["guadagno_investimenti"], pan["guadagno_investimenti_pct"]), (5300.0, 17.04))
        self.assertEqual(pan["realizzato_investimenti"], 0.0)

        # Una vendita sposta parte del guadagno tra quello già realizzato.
        self.con.execute("INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, cambio, creato_il) "
                         "VALUES (2, 'vendita', '2026-11-10', '0.1', '45000', 'EUR', '1', 'x')")
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual(pan["realizzato_investimenti"], 500.0)             # 4500 incassati, 4000 di costo
        self.assertEqual((pan["costo_investimenti"], pan["guadagno_investimenti"]), (27100.0, 4300.0))

        # Una posizione senza prezzo resta fuori sia dal valore sia dal costo.
        self.con.execute("DELETE FROM prezzi_manuali")
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual((pan["costo_investimenti"], pan["guadagno_investimenti"]), (17300.0, 4200.0))

    def test_variazione_di_oggi_esclude_entrate_e_acquisti(self):
        pan = calcoli.panoramica(self.con, self.ctx())
        # Acme: 15×110/1,10 − 10×105/1,05 − acquisto di oggi (5×108/1,08) = 1500 − 1000 − 500 = 0
        # Bitcoin: 0,5 × (50000 − 49000) = 500. BTP e conto (con l'entrata di oggi): 0.
        self.assertEqual(pan["variazione_oggi"], 500.0)
        bitcoin = self.pos(pan, "Bitcoin")
        self.assertEqual((bitcoin["var_giorno_eur"], bitcoin["var_giorno_pct"]), (500.0, 2.04))   # 500 / 24.500
        acme = self.pos(pan, "Acme")
        self.assertEqual((acme["var_giorno_eur"], acme["var_giorno_pct"]), (0.0, 0.0))

    def test_acquisto_di_oggi_misurato_dal_prezzo_di_acquisto(self):
        self.con.execute("INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, cambio, creato_il) "
                         "VALUES (2, 'acquisto', '2026-11-16', '0.5', '48000', 'EUR', '1', 'x')")
        bitcoin = self.pos(calcoli.panoramica(self.con, self.ctx()), "Bitcoin")
        # Già posseduto: 0,5 × (50000 − 49000) = 500. Comprato oggi: 0,5 × (50000 − 48000) = 1000.
        self.assertEqual(bitcoin["var_giorno_eur"], 1500.0)
        self.assertEqual(bitcoin["var_giorno_pct"], 3.09)                 # 1500 / (24.500 + 24.000)

    def test_prezzo_vecchio_a_mercato_aperto_e_in_ritardo(self):
        self.prezzo(1, "110", "105", self.ora - timedelta(minutes=6))
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual(self.pos(pan, "Acme")["stato"], "ritardo")
        self.assertTrue(pan["dati_vecchi"])
        self.assertEqual(pan["in_ritardo"], ["Acme"])

    def test_mercato_chiuso(self):
        sera = datetime(2026, 11, 16, 22, 30, tzinfo=UTC)                  # 17:30 a New York
        self.prezzo(1, "110", "105", sera - timedelta(minutes=5), quotato=sera - timedelta(minutes=90))
        pan = calcoli.panoramica(self.con, self.ctx(ora=sera, aperto=False, ultima_chiusura=ultima_chiusura_usa(sera)))
        self.assertEqual(self.pos(pan, "Acme")["stato"], "chiuso")
        # Un prezzo scaricato prima della chiusura non è «l'ultima chiusura».
        self.prezzo(1, "110", "105", sera - timedelta(hours=3))
        pan = calcoli.panoramica(self.con, self.ctx(ora=sera, aperto=False, ultima_chiusura=ultima_chiusura_usa(sera)))
        self.assertEqual(self.pos(pan, "Acme")["stato"], "ritardo")

    def test_etf_europeo_segue_l_orario_della_sua_borsa(self):
        e = self.con.execute
        e("INSERT INTO strumenti (id, classe, nome, simbolo, fonte, valuta, creato_il) VALUES (4, 'etf', 'MNDO', 'MNDO.DE', 'yahoo', 'EUR', 'x')")
        e("INSERT INTO operazioni (strumento_id, tipo, data, quantita, prezzo, valuta, cambio, creato_il) "
          "VALUES (4, 'acquisto', '2026-10-01', '10', '160', 'EUR', '1', 'x')")
        # Lunedì alle 16:30 di Roma: Xetra è aperta (anche se per New York conta solo l'orario USA).
        self.prezzo(4, "170", "168", self.ora - timedelta(minutes=2))
        mndo = self.pos(calcoli.panoramica(self.con, self.ctx(aperto=False)), "MNDO")
        self.assertEqual((mndo["stato"], mndo["valore_eur"], mndo["var_giorno_eur"]), ("ok", 1700.0, 20.0))
        self.prezzo(4, "170", "168", self.ora - timedelta(minutes=12))
        self.assertEqual(self.pos(calcoli.panoramica(self.con, self.ctx()), "MNDO")["stato"], "ritardo")
        # Alle 23:30: chiusura definitiva se scaricata dopo le 17:30, altrimenti in ritardo.
        sera = datetime(2026, 11, 16, 22, 30, tzinfo=UTC)
        self.prezzo(4, "170", "168", datetime(2026, 11, 16, 16, 45, tzinfo=UTC), quotato=datetime(2026, 11, 16, 16, 30, tzinfo=UTC))
        self.assertEqual(self.pos(calcoli.panoramica(self.con, self.ctx(ora=sera)), "MNDO")["stato"], "chiuso")
        self.prezzo(4, "170", "168", datetime(2026, 11, 16, 16, 0, tzinfo=UTC))
        self.assertEqual(self.pos(calcoli.panoramica(self.con, self.ctx(ora=sera)), "MNDO")["stato"], "ritardo")

    def test_prezzo_mancante_rende_il_totale_parziale(self):
        self.con.execute("DELETE FROM prezzi_attuali WHERE strumento_id = 2")
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual(self.pos(pan, "Bitcoin")["stato"], "non_disponibile")
        self.assertTrue(pan["parziale"])
        self.assertEqual(pan["totale"], 1500 + 1500 + 9900)

    def test_cambio_vecchio_o_mancante(self):
        vecchio = iso(self.ora - timedelta(hours=2))
        self.con.execute("UPDATE cambi_attuali SET ora_scaricamento = ?", (vecchio,))
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual(self.pos(pan, "Acme")["cambio_stato"], "ritardo")
        self.assertTrue(pan["dati_vecchi"])
        self.con.execute("DELETE FROM cambi_attuali")
        pan = calcoli.panoramica(self.con, self.ctx())
        self.assertEqual(self.pos(pan, "Acme")["stato"], "non_disponibile")
        self.assertTrue(pan["parziale"])
        # Solo cambio BCE, senza fonte durante la giornata: usato e segnalato come tale.
        self.con.execute("INSERT INTO cambi VALUES ('USD', '2026-11-13', '1.10')")
        pan = calcoli.panoramica(self.con, self.ctx(cambi_live=False))
        acme = self.pos(pan, "Acme")
        self.assertEqual((acme["cambio_stato"], acme["cambio_data"], acme["valore_eur"]), ("bce", "2026-11-13", 1500.0))

    def test_seduta_non_di_oggi_non_conta_come_variazione_di_oggi(self):
        venerdi = datetime(2026, 11, 13, 20, 59, tzinfo=UTC)
        self.con.execute("DELETE FROM operazioni WHERE data = '2026-11-16'")
        self.con.execute("UPDATE cambi_attuali SET chiusura_prec = tasso")
        mattina = datetime(2026, 11, 16, 8, 0, tzinfo=UTC)
        self.prezzo(1, "110", "105", mattina - timedelta(minutes=1), quotato=venerdi)
        self.prezzo(2, "50000", "50000", mattina - timedelta(seconds=30))
        self.con.execute("UPDATE cambi_attuali SET ora_scaricamento = ?", (iso(mattina),))
        pan = calcoli.panoramica(self.con, self.ctx(ora=mattina, aperto=False, ultima_chiusura=ultima_chiusura_usa(mattina)))
        acme = self.pos(pan, "Acme")
        self.assertEqual(acme["stato"], "chiuso")
        self.assertFalse(acme["seduta_oggi"])
        self.assertEqual(pan["variazione_oggi"], 0.0)
        self.assertAlmostEqual(acme["var_giorno_pct"], 4.76, places=2)      # variazione dell'ultima seduta


if __name__ == "__main__":
    unittest.main()
