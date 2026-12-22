"""Titoli USA con quotazione europea: prezzo di Francoforte a mercato USA chiuso."""
import unittest
from datetime import datetime, timezone
from decimal import Decimal

from app.portafoglio.calcoli import Contesto, con_quotazione_europea

UTC = timezone.utc
CHIUSURA_USA = datetime(2026, 11, 16, 21, 0, tzinfo=UTC)          # lunedì
ADESSO = datetime(2026, 11, 17, 12, 44, tzinfo=UTC)               # martedì 13:44 a Roma, USA in pre-mercato


def contesto(aperto=False):
    return Contesto(ora=ADESSO, oggi=ADESSO.date(), aperto=aperto, ultima_chiusura=CHIUSURA_USA)


def strumento(**campi):
    return {"fonte": "finnhub", "simbolo": "ZETX", "simbolo_eu": "F8P.F", "valuta": "USD", **campi}


def info_usa():
    return {"stato": "chiuso", "prezzo": Decimal("14.25"), "prec": Decimal("15.80"), "ora_quotazione": "2026-11-16T21:00:00Z",
            "ora_scaricamento": "2026-11-17T12:21:54Z", "seduta_oggi": False, "data_manuale": None, "motivo": None}


def europeo(quando="2026-11-17T12:40:00Z", prezzo="15.50"):
    return {"prezzo": prezzo, "ora_quotazione": quando, "ora_scaricamento": "2026-11-17T12:41:00Z", "errore": None}


CAMBIO = {"tasso": Decimal("1.10"), "prec": Decimal("1.10"), "stato": "ok", "fonte": "twelvedata"}


class TestQuotazioneEuropea(unittest.TestCase):
    def test_usa_il_prezzo_europeo_convertito_e_la_chiusura_usa_come_riferimento(self):
        r = con_quotazione_europea(strumento(), info_usa(), europeo(), CAMBIO, contesto())
        self.assertEqual(r["prezzo"], Decimal("15.50") * Decimal("1.10"))
        self.assertEqual(r["prec"], Decimal("14.25"))
        self.assertTrue(r["seduta_oggi"])
        self.assertEqual(r["stato"], "ok")                       # Francoforte è aperta alle 13:44 e il dato è di 3 minuti fa
        self.assertEqual(r["europeo"]["simbolo"], "F8P.F")

    def test_con_gli_usa_aperti_resta_il_prezzo_usa(self):
        self.assertIsNone(con_quotazione_europea(strumento(), info_usa(), europeo(), CAMBIO, contesto(aperto=True)))

    def test_se_la_quotazione_usa_e_piu_recente_resta_quella(self):
        self.assertIsNone(con_quotazione_europea(strumento(), info_usa(), europeo(quando="2026-11-16T20:00:00Z"),
                                                 CAMBIO, contesto()))

    def test_senza_sigla_o_senza_prezzo_o_senza_cambio_non_cambia_nulla(self):
        self.assertIsNone(con_quotazione_europea(strumento(simbolo_eu=""), info_usa(), europeo(), CAMBIO, contesto()))
        self.assertIsNone(con_quotazione_europea(strumento(), info_usa(), None, CAMBIO, contesto()))
        self.assertIsNone(con_quotazione_europea(strumento(), info_usa(), europeo(), None, contesto()))

    def test_solo_per_i_titoli_finnhub(self):
        self.assertIsNone(con_quotazione_europea(strumento(fonte="yahoo"), info_usa(), europeo(), CAMBIO, contesto()))


if __name__ == "__main__":
    unittest.main()
