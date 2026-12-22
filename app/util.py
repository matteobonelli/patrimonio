"""Funzioni di supporto: numeri decimali, date, orari dei mercati."""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from zoneinfo import ZoneInfo

ROMA = ZoneInfo("Europe/Rome")
NEW_YORK = ZoneInfo("America/New_York")
UTC = timezone.utc
ZERO = Decimal(0)
UNO = Decimal(1)
CENTESIMO = Decimal("0.01")


class ErroreDati(Exception):
    """Dato non valido: il messaggio viene mostrato all'utente così com'è."""

    def __init__(self, messaggio: str, codice: str | None = None) -> None:
        super().__init__(messaggio)
        self.codice = codice


# ---------------------------------------------------------------- date e ore

def adesso() -> datetime:
    return datetime.now(UTC)


def oggi() -> date:
    """La data di oggi in Italia."""
    return datetime.now(ROMA).date()


def iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def da_iso(testo: str | None) -> datetime | None:
    if not testo:
        return None
    dt = datetime.fromisoformat(testo.replace("Z", "+00:00"))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def data_da(valore, campo: str = "Data", *, futuro: bool = False) -> date:
    """Legge una data in formato gg/mm/aaaa oppure aaaa-mm-gg."""
    testo = str(valore or "").strip()
    if not testo:
        raise ErroreDati(f"{campo}: valore mancante")
    try:
        if "/" in testo:
            g, m, a = testo.split("/")
            if len(a) != 4:
                raise ValueError
            d = date(int(a), int(m), int(g))
        else:
            d = date.fromisoformat(testo[:10])
    except ValueError:
        raise ErroreDati(f"{campo}: «{testo}» non è una data valida (usa gg/mm/aaaa)") from None
    if d.year < 1970:
        raise ErroreDati(f"{campo}: anno non valido")
    if not futuro and d > oggi():
        raise ErroreDati(f"{campo}: non può essere nel futuro")
    return d


def data_it(valore: date | str) -> str:
    d = valore if isinstance(valore, date) else date.fromisoformat(valore[:10])
    return d.strftime("%d/%m/%Y")


# ------------------------------------------------------------------- numeri

def D(valore) -> Decimal:
    """Converte in Decimal un valore già fidato (dal database o da un'API)."""
    if isinstance(valore, Decimal):
        return valore
    return Decimal(str(valore))


def dec(valore, campo: str = "Valore", *, obbligatorio: bool = True, positivo: bool = False,
        non_negativo: bool = False, italiano: bool = False) -> Decimal | None:
    """Legge un numero scritto dall'utente.

    Con la virgola presente (o con `italiano=True`, usato per i CSV) i punti
    sono separatori delle migliaia; altrimenti un punto singolo è il decimale.
    """
    testo = str(valore if valore is not None else "").strip()
    for carattere in (" ", " ", " ", "€", "%"):
        testo = testo.replace(carattere, "")
    if not testo:
        if obbligatorio:
            raise ErroreDati(f"{campo}: valore mancante")
        return None
    pulito = testo
    if "," in pulito or italiano:
        pulito = pulito.replace(".", "").replace(",", ".")
    elif pulito.count(".") > 1:
        pulito = pulito.replace(".", "")
    try:
        numero = Decimal(pulito)
    except InvalidOperation:
        raise ErroreDati(f"{campo}: «{testo}» non è un numero valido") from None
    if not numero.is_finite():
        raise ErroreDati(f"{campo}: «{testo}» non è un numero valido")
    if positivo and numero <= 0:
        raise ErroreDati(f"{campo}: deve essere maggiore di zero")
    if non_negativo and numero < 0:
        raise ErroreDati(f"{campo}: non può essere negativo")
    return numero


def testo_dec(numero: Decimal) -> str:
    """Forma canonica per il database: niente esponenti, niente zeri superflui."""
    testo = format(numero.normalize(), "f")
    return "0" if testo in ("-0", "") else testo


def dec_csv(numero: Decimal | None) -> str:
    """Numero per i CSV: virgola decimale, nessun separatore delle migliaia."""
    return "" if numero is None else testo_dec(numero).replace(".", ",")


def arrotonda(numero: Decimal, cifre: int = 2) -> Decimal:
    return numero.quantize(Decimal(1).scaleb(-cifre), rounding=ROUND_HALF_UP)


def in_cent(numero: Decimal) -> int:
    return int(arrotonda(numero, 2) * 100)


def da_cent(centesimi: int | None) -> Decimal:
    return Decimal(centesimi or 0) / 100


def virgola(numero: Decimal | None, cifre: int = 2) -> float | None:
    """Numero per il JSON destinato al browser (solo visualizzazione)."""
    return None if numero is None else float(arrotonda(numero, cifre))


# ------------------------------------------------------- orari dei mercati

APERTURA_USA = time(9, 30)
CHIUSURA_USA = time(16, 0)
CHIUSURA_CAMBI = time(17, 0)


def mercato_usa_aperto(ora: datetime | None = None) -> bool:
    """Seduta regolare di New York (non tiene conto delle festività)."""
    ny = (ora or adesso()).astimezone(NEW_YORK)
    return ny.weekday() < 5 and APERTURA_USA <= ny.time() < CHIUSURA_USA


def ultima_chiusura_usa(ora: datetime | None = None) -> datetime:
    """L'ultima chiusura (16:00 di New York) già avvenuta."""
    ny = (ora or adesso()).astimezone(NEW_YORK)
    giorno = ny.date()
    if ny.time() < CHIUSURA_USA:
        giorno -= timedelta(days=1)
    while giorno.weekday() >= 5:
        giorno -= timedelta(days=1)
    return datetime.combine(giorno, CHIUSURA_USA, NEW_YORK).astimezone(UTC)


# Borse europee: seduta regolare 9:00-17:30 ora italiana (anche Londra, 8:00-16:30 locali).
# Le borse regionali tedesche (Francoforte, Stoccarda, Monaco...) scambiano dalle 8 alle 22.
APERTURA_EUROPA = time(9, 0)
CHIUSURA_EUROPA = time(17, 30)
BORSE_SERALI = {"F", "DU", "HM", "MU", "SG", "BE", "HA"}


def orario_borsa(simbolo: str) -> tuple[time, time]:
    """Apertura e chiusura (ora italiana) della borsa di un simbolo Yahoo, es. MNDO.DE."""
    suffisso = simbolo.rsplit(".", 1)[1].upper() if "." in simbolo else ""
    return (time(8, 0), time(22, 0)) if suffisso in BORSE_SERALI else (APERTURA_EUROPA, CHIUSURA_EUROPA)


def borsa_aperta(simbolo: str, ora: datetime | None = None) -> bool:
    """Seduta regolare della borsa europea del simbolo (non tiene conto delle festività)."""
    apertura, chiusura = orario_borsa(simbolo)
    roma = (ora or adesso()).astimezone(ROMA)
    return roma.weekday() < 5 and apertura <= roma.time() < chiusura


def ultima_chiusura_borsa(simbolo: str, ora: datetime | None = None) -> datetime:
    """L'ultima chiusura già avvenuta della borsa europea del simbolo."""
    _, chiusura = orario_borsa(simbolo)
    roma = (ora or adesso()).astimezone(ROMA)
    giorno = roma.date()
    if roma.time() < chiusura:
        giorno -= timedelta(days=1)
    while giorno.weekday() >= 5:
        giorno -= timedelta(days=1)
    return datetime.combine(giorno, chiusura, ROMA).astimezone(UTC)


def cambi_aperti(ora: datetime | None = None) -> bool:
    """Il mercato dei cambi è aperto dalla domenica alle 17 al venerdì alle 17 (New York)."""
    ny = (ora or adesso()).astimezone(NEW_YORK)
    giorno = ny.weekday()
    if giorno == 5:
        return False
    if giorno == 4:
        return ny.time() < CHIUSURA_CAMBI
    if giorno == 6:
        return ny.time() >= CHIUSURA_CAMBI
    return True


def ultima_chiusura_cambi(ora: datetime | None = None) -> datetime:
    """L'ultimo venerdì alle 17:00 di New York già passato."""
    ny = (ora or adesso()).astimezone(NEW_YORK)
    giorno = ny.date()
    while True:
        chiusura = datetime.combine(giorno, CHIUSURA_CAMBI, NEW_YORK)
        if giorno.weekday() == 4 and chiusura <= ny:
            return chiusura.astimezone(UTC)
        giorno -= timedelta(days=1)
