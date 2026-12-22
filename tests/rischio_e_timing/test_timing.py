"""Test degli indicatori di timing (serie finte con risultati calcolabili a mano) e dello scaricamento."""
import asyncio
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app import db
from app.rischio_e_timing import timing
from app.config import cfg
from app.fornitori import ErroreFornitore

OGGI = date(2026, 11, 17)










class FornitoreFinto:
    attivo = True

    def __init__(self, esito):
        self.esito, self.chiamate = esito, 0

    async def chiusure(self, simbolo, dal, al):
        self.chiamate += 1
        if isinstance(self.esito, Exception):
            raise self.esito
        return self.esito


class MercatoFinto:
    def __init__(self, twelvedata):
        self.twelvedata = twelvedata


class TestArchivio(unittest.TestCase):
    def setUp(self):
        self.cartella = tempfile.TemporaryDirectory()
        cfg.percorso_db = Path(self.cartella.name) / "prova.db"
        db.inizializza()
        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, fonte, simbolo, valuta, ruolo, creato_il)
                           VALUES (1, 'azione', 'Titolo', 'TIT', 'finnhub', 'TIT', 'USD', 'satellite', 'x'),
                                  (2, 'azione', 'A mano', '', 'manuale', '', 'EUR', '', 'x')""")
            self.strumenti = db.tutte(con, "SELECT * FROM strumenti")

    def tearDown(self):
        self.cartella.cleanup()

    def esegui(self, archivio, m, forzato=False):
        asyncio.run(archivio.aggiorna(m, self.strumenti, forzato))

    def test_scarica_una_volta_al_giorno_e_salta_i_manuali(self):
        prezzi = {(OGGI - timedelta(days=i)).isoformat(): Decimal(100 + i) for i in range(40)}
        fornitore = FornitoreFinto(prezzi)
        archivio, m = timing.Archivio(), MercatoFinto(fornitore)
        self.esegui(archivio, m)
        self.esegui(archivio, m)
        self.assertEqual(fornitore.chiamate, 1)
        self.esegui(archivio, m, forzato=True)
        self.assertEqual(fornitore.chiamate, 2)
        with db.apri() as con:
            self.assertEqual(con.execute("SELECT COUNT(*) FROM chiusure WHERE strumento_id = 1").fetchone()[0], 40)
            self.assertEqual(con.execute("SELECT COUNT(*) FROM chiusure WHERE strumento_id = 2").fetchone()[0], 0)

    def test_errore_senza_riprovare_subito(self):
        fornitore = FornitoreFinto(ErroreFornitore("Twelve Data: troppe richieste"))
        archivio, m = timing.Archivio(), MercatoFinto(fornitore)
        self.esegui(archivio, m)
        self.esegui(archivio, m)
        self.assertEqual(fornitore.chiamate, 1)                       # pausa di 30 minuti dopo l'errore
        self.assertIn("troppe richieste", archivio.errore(1))

    def test_errore_imprevisto_su_un_titolo_non_ferma_gli_altri(self):
        class Strano:
            attivo = True

            def __init__(self):
                self.simboli = []

            async def chiusure(self, simbolo, dal, al):
                self.simboli.append(simbolo)
                if len(self.simboli) == 1:
                    raise RuntimeError("risposta inattesa")
                return {(OGGI - timedelta(days=i)).isoformat(): Decimal(100) for i in range(30)}

        with db.apri() as con:
            con.execute("""INSERT INTO strumenti (id, classe, nome, sigla, fonte, simbolo, valuta, ruolo, creato_il)
                           VALUES (4, 'azione', 'Altro', 'ALT', 'finnhub', 'ALT', 'USD', 'satellite', 'x')""")
            strumenti = db.tutte(con, "SELECT * FROM strumenti WHERE fonte = 'finnhub' ORDER BY id")
        fornitore, archivio = Strano(), timing.Archivio()
        asyncio.run(archivio.aggiorna(MercatoFinto(fornitore), strumenti))
        self.assertEqual(fornitore.simboli, ["TIT", "ALT"])                      # il secondo titolo è stato scaricato lo stesso
        self.assertIn("imprevisto", archivio.errore(1))
        self.assertEqual(archivio.errore(4), "")

    def test_due_richieste_insieme_scaricano_il_titolo_una_volta_sola(self):
        class Lento(FornitoreFinto):
            async def chiusure(self, simbolo, dal, al):
                await asyncio.sleep(0.05)
                return await super().chiusure(simbolo, dal, al)

        fornitore = Lento({(OGGI - timedelta(days=i)).isoformat(): Decimal(100) for i in range(30)})
        archivio, m = timing.Archivio(), MercatoFinto(fornitore)

        async def insieme():
            await asyncio.gather(archivio.aggiorna(m, self.strumenti), archivio.aggiorna(m, self.strumenti))

        asyncio.run(insieme())
        self.assertEqual(fornitore.chiamate, 1)                                   # la seconda ha aspettato e ha trovato tutto fatto

    def test_forza_ripetuto_entro_un_minuto_conta_una_volta(self):
        fornitore = FornitoreFinto({(OGGI - timedelta(days=i)).isoformat(): Decimal(100) for i in range(30)})
        archivio, m = timing.Archivio(), MercatoFinto(fornitore)
        self.esegui(archivio, m, forzato=True)
        self.esegui(archivio, m, forzato=True)
        self.assertEqual(fornitore.chiamate, 1)



if __name__ == "__main__":
    unittest.main()
