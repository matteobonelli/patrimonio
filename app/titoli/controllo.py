"""Controllo di un titolo in sei passi (metodo del video «The 10-Minute Check», Capital Growth).

Questo file è solo CALCOLO: riceve i dati già letti (bilanci SEC, stime degli analisti, prezzo) e restituisce la scheda da
mostrare. Non legge la rete, non tocca il database e non usa le regole di investimento dell'app: ogni numero è un dato o
un rapporto semplice tra dati. Le rotte che leggono i dati stanno in `app/api/titoli/controllo.py`.

Ogni passo è una funzione `passo_...` che restituisce un elenco di «voci». Una voce è un dizionario:
    id        nome corto per il codice
    etichetta cosa mostra («Crescita dei ricavi»)
    valore    il numero (o il testo); None se il dato manca
    tipo      come scriverlo: dollari, dollari_azione, percentuale (una quota), crescita (con il segno), punti, volte,
              numero, testo
    tono      neutro, buono, attenzione o manca (serve solo al colore nella pagina)
    nota      una frase che spiega da dove viene o come leggerlo

I toni «buono» e «attenzione» sono segnali di lettura, non verdetti: le soglie sono qui sotto, ognuna dice da dove viene.
"""
from __future__ import annotations

from datetime import date

from app.titoli import bilanci_sec, bilanci_yahoo, peg_valore_teorico, valore_equo_semplice

# --------------------------------------------------------------------------- soglie di lettura (cambiano solo i colori)
PEG_BUONO = 1.0            # dal video: «idealmente pago un PEG intorno a 1»
PEG_CARO = 1.5             # dal video: un PEG di 1,5 è «un po' caro»
SCARTO_UTILE_PUNTI = 10    # ipotesi mia: l'utile netto cresce di oltre 10 punti più di quello operativo → guarda perché (video: 31% contro 21%)
DILUIZIONE_ALTA_PCT = 5    # ipotesi mia: oltre +5% di azioni in un anno è molto (video: 60% per Ondas, quasi 0% per Microsoft)
COMPENSI_ALTI_PCT = 15     # ipotesi mia: compensi in azioni oltre il 15% dei ricavi (video: 35% Ondas, meno del 4% Microsoft)
CRESCITA_TROPPO_ALTA_PCT = 40   # ipotesi mia: sopra questa crescita il PEG è troppo basso per essere un segnale (il colore resta neutro)
GIORNI_VECCHIO = 150       # un bilancio più vecchio di così probabilmente non è l'ultimo uscito

NON_DISPONIBILE = "Non disponibile con questi dati"


# --------------------------------------------------------------------------- piccole funzioni di aiuto
def voce(id: str, etichetta: str, valore, tipo: str, tono: str = "neutro", nota: str = "") -> dict:
    """Una voce della scheda. Se il valore manca il tono diventa «manca», qualunque fosse."""
    if valore is None:
        tono = "manca"
    return {"id": id, "etichetta": etichetta, "valore": valore, "tipo": tipo, "tono": tono, "nota": nota}


def crescita_pct(ora: float | None, prima: float | None) -> float | None:
    """Di quanto è cambiato un valore, in %. Vuoto se la base non è positiva (la percentuale non avrebbe senso)."""
    if ora is None or prima is None or prima <= 0:
        return None
    return (ora / prima - 1) * 100


def rapporto_pct(parte: float | None, tutto: float | None) -> float | None:
    """Quanta parte del totale è, in %. Vuoto se il totale non è positivo."""
    if parte is None or tutto is None or tutto <= 0:
        return None
    return parte / tutto * 100


def dividi(a: float | None, b: float | None) -> float | None:
    """a diviso b, solo se b è positivo (un multiplo con un denominatore negativo non vuol dire niente)."""
    if a is None or b is None or b <= 0:
        return None
    return a / b


def confronto(t: dict, chiave: str) -> tuple[float | None, float | None]:
    """La coppia (ora, prima) da cui si calcola la crescita di una voce (ricavi, utile_netto, utile_operativo).
    Per la SEC sono gli ultimi 12 mesi contro i 12 mesi di un anno prima; per Yahoo la coppia la sceglie `bilanci_yahoo`
    (12 mesi, oppure anno fiscale contro anno fiscale precedente, sempre la stessa base per tutte le voci)."""
    if "confronto" in t:
        return t["confronto"].get(chiave, (None, None))
    return t[chiave], t.get(chiave + "_prima")


def _frase_base(t: dict) -> str:
    """Come si legge la crescita: dipende dalla base del confronto."""
    if t.get("base") == "anno_fiscale":
        return f"Ultimo anno fiscale (chiuso il {t.get('fine_anno_fiscale')}) contro l'anno fiscale precedente: con i dati di Yahoo non si ricostruiscono i 12 mesi di un anno prima."
    return "Ultimi 12 mesi contro i 12 mesi di un anno prima."


# --------------------------------------------------------------------------- passo 1: che azienda è
def passo_azienda(s: dict) -> list[dict]:
    """Settore, paese e la nota scritta da te: il video parte da «capisco cosa fa questa azienda?»."""
    nota = (s.get("nota_libera") or "").strip()
    return [
        voce("settore", "Settore", s.get("settore") or None, "testo"),
        voce("paese", "Paese", s.get("paese") or None, "testo"),
        voce("cosa_fa", "Cosa fa e come guadagna", nota or None, "testo",
             nota="Scritta da te in «Profilo e nota» della posizione." if nota else
             "Scrivi tu tre righe (cosa fa, chi sono i concorrenti, come guadagna) in «Profilo e nota» della posizione."),
    ]


# --------------------------------------------------------------------------- passo 2: i ricavi crescono?
def passo_ricavi(t: dict, trimestre: dict | None, origine: str = "sec") -> list[dict]:
    crescita = crescita_pct(*confronto(t, "ricavi"))
    voci = [voce("ricavi", "Ricavi ultimi 12 mesi", t["ricavi"], "dollari")]
    if t.get("base") == "anno_fiscale":
        ora, prima = confronto(t, "ricavi")
        voci += [voce("ricavi_fiscale", "Ricavi dell'ultimo anno fiscale", ora, "dollari"),
                 voce("ricavi_fiscale_prima", "Ricavi dell'anno fiscale precedente", prima, "dollari")]
    else:
        voci.append(voce("ricavi_prima", "Ricavi dei 12 mesi di un anno prima", t["ricavi_prima"], "dollari"))
    voci.append(voce("crescita_ricavi", "Crescita dei ricavi", crescita, "crescita", nota=_frase_base(t)))
    sede = "nei dati della SEC" if origine == "sec" else "nei dati di Yahoo"
    voci.append(voce("crescita_trimestre", "Ultimo trimestre contro lo stesso di un anno prima",
                     crescita_pct(trimestre.get("utile"), trimestre.get("utile_anno_prima")) if trimestre else None, "crescita",
                     nota=f"Trimestre chiuso il {trimestre['fine']}." if trimestre else
                     f"Non trovo l'ultimo trimestre completo {sede}."))
    voci.append(voce("organica", "Crescita organica (senza acquisizioni)", None, "crescita",
                     nota=f"Non è {sede} che usiamo: se l'azienda compra altre società, la crescita vera è più bassa. "
                          "Si legge nel comunicato trimestrale."))
    return voci


# --------------------------------------------------------------------------- passo 3: l'utile è vero?
def passo_utile(t: dict, eps: dict | None, origine: str = "sec") -> list[dict]:
    netto, operativo = t["utile_netto"], t["utile_operativo"]
    crescita_netto = crescita_pct(*confronto(t, "utile_netto"))
    crescita_operativo = crescita_pct(*confronto(t, "utile_operativo"))
    base = _frase_base(t) if origine == "yahoo" else ""
    scarto = None if crescita_netto is None or crescita_operativo is None else crescita_netto - crescita_operativo
    tono_scarto = "attenzione" if scarto is not None and scarto > SCARTO_UTILE_PUNTI else "neutro"
    compensi = abs(t["sbc"]) if t["sbc"] is not None else None
    sbc_su_ricavi = rapporto_pct(compensi, t["ricavi"])
    sbc_su_utile = rapporto_pct(compensi, netto)
    return [
        voce("utile_netto", "Utile netto ultimi 12 mesi", netto, "dollari", nota="Quello «ufficiale»: comprende anche i guadagni una tantum."),
        voce("utile_operativo", "Utile operativo ultimi 12 mesi", operativo, "dollari", nota="Dal lavoro vero dell'azienda, senza interessi e investimenti finanziari."),
        voce("crescita_netto", "Crescita dell'utile netto", crescita_netto, "crescita", nota=base),
        voce("crescita_operativo", "Crescita dell'utile operativo", crescita_operativo, "crescita", nota=base),
        voce("scarto_utile", "Scarto tra le due crescite", scarto, "punti", tono_scarto,
             "Se l'utile netto cresce molto più di quello operativo, di solito ci sono guadagni una tantum (nel video: Microsoft 31% contro 21%)."),
        voce("eps", "Utile per azione (ultimi 12 mesi)", eps.get("eps") if eps else None, "dollari_azione",
             nota=("Utile ufficiale (GAAP), dai bilanci." if origine == "sec" else "Somma degli utili per azione degli ultimi 4 trimestri, da Yahoo (non ufficiale).")
             + " Non è confrontabile con l'utile atteso dagli analisti, che di solito esclude le voci una tantum."),
        voce("crescita_eps", "Crescita dell'utile per azione", eps.get("crescita_pct") if eps else None, "crescita", nota=base),
        voce("compensi", "Compensi in azioni (costo vero per chi possiede il titolo)", compensi, "dollari",
             nota="Non sono soldi che escono, ma ogni azione data ai dipendenti riduce la quota di chi già possiede il titolo."),
        voce("compensi_ricavi", "Compensi in azioni sui ricavi", sbc_su_ricavi, "percentuale",
             "attenzione" if sbc_su_ricavi is not None and sbc_su_ricavi > COMPENSI_ALTI_PCT else "neutro"),
        voce("compensi_utile", "Compensi in azioni sull'utile netto", sbc_su_utile, "percentuale"),
    ]


# --------------------------------------------------------------------------- passo 4: cassa, debito, numero di azioni
def passo_bilancio(t: dict) -> list[dict]:
    debito, cassa = t["debito"], t["cassa"]
    netto = debito - cassa if debito is not None and cassa is not None else None
    ora, prima = t["azioni_diluite"], t["azioni_diluite_prima"]
    diluizione = None if not ora or not prima else (ora / prima - 1) * 100
    tono_diluizione = "neutro" if diluizione is None else "attenzione" if diluizione > DILUIZIONE_ALTA_PCT else "buono"
    return [
        voce("cassa", "Cassa e equivalenti", cassa, "dollari", nota="Senza gli investimenti a breve termine: per chi ne ha molti il quadro reale è migliore."),
        voce("debito", "Debito finanziario", debito, "dollari", nota="Ai leasing (per esempio i data center) potrebbe non essere sommato: controlla nel comunicato."),
        voce("debito_netto", "Debito meno cassa", netto, "dollari", "buono" if netto is not None and netto <= 0 else "neutro",
             "Sotto zero vuol dire più cassa che debito."),
        voce("azioni", "Azioni in circolazione", t["azioni"], "numero", nota="Dalla copertina dell'ultimo bilancio depositato."),
        voce("diluizione", "Azioni diluite, ultimo periodo contro un anno prima", diluizione, "crescita", tono_diluizione,
             "Se il numero di azioni sale, la tua quota dell'azienda si riduce."),
    ]


# --------------------------------------------------------------------------- passo 5: il flusso di cassa libero
def passo_cassa_libera(t: dict, capitalizzazione: float | None) -> list[dict]:
    operativo = t["operativo"]
    investimenti = abs(t["investimenti"]) if t["investimenti"] is not None else None
    libero = operativo - investimenti if operativo is not None and investimenti is not None else None
    compensi = abs(t["sbc"]) if t["sbc"] is not None else None
    dopo_compensi = libero - compensi if libero is not None and compensi is not None else None
    prezzo_flusso = dividi(capitalizzazione, libero)
    prezzo_utile = dividi(capitalizzazione, t["utile_netto"])
    return [
        voce("flusso_operativo", "Flusso di cassa dalla gestione", operativo, "dollari"),
        voce("investimenti", "Investimenti in impianti e macchinari (capex)", investimenti, "dollari"),
        voce("investimenti_ricavi", "Investimenti sui ricavi", rapporto_pct(investimenti, t["ricavi"]), "percentuale"),
        voce("flusso_libero", "Flusso di cassa libero", libero, "dollari", "attenzione" if libero is not None and libero < 0 else "neutro",
             "Gestione meno investimenti: i soldi che restano all'azienda."),
        voce("flusso_dopo_compensi", "Flusso libero dopo i compensi in azioni", dopo_compensi, "dollari",
             nota="Il video sottrae i compensi in azioni quando valuta l'azienda."),
        voce("prezzo_utile_ttm", "Capitalizzazione ÷ utile degli ultimi 12 mesi", prezzo_utile, "volte"),
        voce("prezzo_flusso", "Capitalizzazione ÷ flusso di cassa libero", prezzo_flusso, "volte",
             nota="Se è molto più alto del precedente, l'azienda sta investendo molto: il costo arriva negli utili più avanti (ammortamenti)."),
    ]


# --------------------------------------------------------------------------- passo 6: quanto costa rispetto alla crescita
def crescita_attesa(stima: dict | None) -> float | None:
    """Di quanto gli analisti si aspettano che cresca l'utile per azione: anno dopo contro anno in corso.

    Si usano SOLO le stime degli analisti, tutte sulla stessa base. Non si confronta con l'utile dei bilanci: quello è l'utile
    ufficiale (GAAP), le stime di solito escludono le voci una tantum, e il confronto darebbe una crescita falsa."""
    if not stima:
        return None
    return crescita_pct(stima.get("utile_1y"), stima.get("utile_0y"))


def tono_peg(peg: float | None) -> str:
    if peg is None:
        return "neutro"
    return "buono" if peg <= PEG_BUONO else "neutro" if peg <= PEG_CARO else "attenzione"


def passo_valutazione(prezzo: float | None, capitalizzazione: float | None, stima: dict | None,
                      crescita_ricavi: float | None) -> list[dict]:
    atteso = stima["utile"] if stima else None
    ricavi_attesi = stima["ricavi"] if stima else None
    in_perdita = stima is not None and (atteso is None or atteso <= 0)
    pe_atteso = dividi(prezzo, atteso)
    crescita = crescita_attesa(stima)
    peg = dividi(pe_atteso, crescita)
    peg_ricavi = dividi(pe_atteso, crescita_ricavi)
    tono_del_peg = "neutro" if crescita is not None and crescita > CRESCITA_TROPPO_ALTA_PCT else tono_peg(peg)
    tono_peg_ricavi = "neutro" if crescita_ricavi is not None and crescita_ricavi > CRESCITA_TROPPO_ALTA_PCT else tono_peg(peg_ricavi)
    voci = [
        voce("prezzo", "Prezzo", prezzo, "dollari_azione"),
        voce("capitalizzazione", "Capitalizzazione (prezzo × azioni)", capitalizzazione, "dollari",
             nota="Quanto vale l'intera azienda in Borsa: è il numero da guardare, non il prezzo di una singola azione."),
        voce("utile_atteso", "Utile per azione atteso dagli analisti", atteso if not in_perdita else None, "dollari_azione",
             nota=_nota_stima(stima, "l'utile atteso")),
        voce("pe_atteso", "P/E atteso (prezzo ÷ utile atteso)", pe_atteso, "volte"),
        voce("crescita_attesa", "Crescita attesa dell'utile per azione", crescita, "crescita",
             nota="Secondo gli analisti: utile dell'anno dopo contro quello dell'anno in corso. Serve Yahoo; se non risponde, manca."),
        voce("peg", "PEG (P/E atteso ÷ crescita)", peg, "volte", tono_del_peg,
             "Il video cerca un PEG intorno a 1: il P/E uguale alla crescita. Sopra 1,5 lo considera un po' caro. "
             "Con una crescita attesa molto alta (oltre il 40%) il PEG viene bassissimo, ma è una crescita che raramente dura: per questo il colore resta neutro."),
        voce("peg_ricavi", "PEG sulla crescita dei ricavi", peg_ricavi, "volte", tono_peg_ricavi,
             "Stesso calcolo, ma con la crescita dei ricavi degli ultimi 12 mesi al posto di quella dell'utile."),
    ]
    if in_perdita:
        ps_atteso = dividi(capitalizzazione, ricavi_attesi)
        voci.append(voce("ps_atteso", "Capitalizzazione ÷ ricavi attesi (P/S)", ps_atteso, "volte",
                         nota="Il titolo non ha un utile atteso positivo: il video usa il prezzo sui ricavi e un margine futuro realistico."))
    return voci


def _affidabilita(stima: dict) -> str | None:
    """Quanto fidarsi delle stime EPS: dal numero di analisti dell'esercizio prossimo (stessa regola delle stime salvate)."""
    from app.titoli.stime import fiducia
    n = stima.get("analisti_1y")
    return fiducia(n, 1) if n is not None else None


def _nota_stima(stima: dict | None, cosa: str) -> str:
    if not stima:
        return "Nessuna stima degli analisti disponibile per questo titolo."
    origine = "salvata dall'app" if stima.get("origine") == "salvata" else "letta ora da Yahoo"
    return f"Media di {stima['analisti']} analisti per {stima['periodo']} ({origine}, {stima['giorno']}); {cosa}."


# --------------------------------------------------------------------------- la scheda intera
def non_disponibile(s: dict, motivo: str) -> dict:
    return {"titolo": {"id": s["id"], "nome": s["nome"], "sigla": s.get("sigla", "")}, "disponibile": False, "motivo": motivo}


def trimestre_recente(trimestre: dict | None, fine_bilancio: str) -> dict | None:
    """Il trimestre dei ricavi vale solo se finisce intorno alla fine del bilancio che stiamo mostrando.
    Un'azienda può aver smesso anni fa di usare un nome di voce: allora il «trimestre» sarebbe di un'altra epoca."""
    if not trimestre:
        return None
    scarto = abs((date.fromisoformat(trimestre["fine"]) - date.fromisoformat(fine_bilancio)).days)
    return trimestre if scarto <= bilanci_sec.TOLLERANZA else None


def numeri_chiave(per_id: dict) -> tuple[str, ...]:
    """I quattro numeri in cima alla pagina. Un titolo in perdita non ha P/E né PEG: al loro posto il prezzo sui ricavi."""
    if "ps_atteso" in per_id:
        return ("prezzo", "capitalizzazione", "ps_atteso", "crescita_ricavi")
    return ("prezzo", "pe_atteso", "peg", "crescita_ricavi")


def costruisci(s: dict, fatti: dict | None, prezzo: float | None, stima: dict | None, oggi: date, scelte: dict | None = None,
               yahoo: dict | None = None, capitalizzazione: float | None = None, avvisi: list[str] | None = None) -> dict:
    """La scheda di controllo di un titolo.

    s       la riga dello strumento (nome, sigla, settore, paese, nota_libera...)
    fatti   i fatti della SEC (`Sec.fatti`), o None se non ci sono
    prezzo  l'ultimo prezzo salvato, nella valuta dei bilanci, o None
    stima   la stima degli analisti (utile, ricavi, analisti, periodo, fine, giorno, origine, utile_0y, utile_1y), o None
    scelte  il margine scelto dall'utente per il valore equo di un titolo in perdita (`valore_equo_semplice.carica`), o None
    yahoo   i bilanci di Yahoo (`Yahoo.bilanci`) per un titolo che non è alla SEC: al posto di `fatti`; valori in valuta originale
    capitalizzazione  quella già verificata (per i titoli Yahoo: la dà Yahoo, così gli ADR non sbagliano), altrimenti prezzo × azioni
    avvisi  frasi in più per «avvisi_dati» (valuta diversa, ADR...)
    """
    origine = "yahoo" if yahoo is not None else "sec"
    if origine == "yahoo":
        t = bilanci_yahoo.ultimi_12_mesi(yahoo)
        eps = bilanci_yahoo.utile_per_azione(yahoo, t) if t else None
        trimestre = trimestre_recente(bilanci_yahoo.ricavi_trimestre(yahoo, t), t["fine"]) if t else None
    else:
        t = bilanci_sec.ultimi_12_mesi(fatti) if fatti else None
        eps = bilanci_sec.utile_per_azione(fatti) if t else None
        trimestre = trimestre_recente(bilanci_sec.utili_trimestrali(fatti, bilanci_sec.RICAVI), t["fine"]) if t else None
    if not t:
        return non_disponibile(s, "Non trovo bilanci di questa società: il controllo funziona per le azioni." if origine == "yahoo"
                               else "La SEC non ha i bilanci di questa società: il controllo funziona per le azioni USA.")
    valuta = t.get("valuta") or s.get("valuta", "USD")
    azioni = t["azioni"] or t["azioni_diluite"]
    if capitalizzazione is None and origine == "sec":
        capitalizzazione = prezzo * azioni if prezzo and azioni else None
    crescita_ricavi = crescita_pct(*confronto(t, "ricavi"))

    passi = [
        ("azienda", "Che azienda è?", "Capisci cosa fa e come guadagna?", passo_azienda(s)),
        ("ricavi", "I ricavi crescono?", "Un'azienda non può far crescere i profitti a lungo se non crescono le vendite.", passo_ricavi(t, trimestre, origine)),
        ("utile", "L'utile è vero?", "Cerca i guadagni una tantum e tratta i compensi in azioni come un costo.", passo_utile(t, eps, origine)),
        ("bilancio", "Cassa, debito e azioni", "Quanto ha in cassa, quanto deve, e se il numero di azioni sale.", passo_bilancio(t)),
        ("cassa", "Il flusso di cassa libero", "I soldi che restano davvero all'azienda dopo gli investimenti.", passo_cassa_libera(t, capitalizzazione)),
        ("valutazione", "Quanto costa rispetto alla crescita?", "P/E atteso, crescita e PEG.", passo_valutazione(prezzo, capitalizzazione, stima, crescita_ricavi)),
    ]
    elenco = [{"id": i, "numero": n, "titolo": titolo, "domanda": domanda, "voci": voci}
              for n, (i, titolo, domanda, voci) in enumerate(passi, start=1)]
    tutte = [(p["titolo"], v) for p in elenco for v in p["voci"]]
    per_id = {v["id"]: v for _, v in tutte}
    eta = (oggi - date.fromisoformat(t["fine"])).days
    avvisi_dati = list(avvisi or [])
    if origine == "yahoo":
        avvisi_dati.insert(0, f"Bilanci letti da Yahoo Finance: non sono ufficiali e sono meno completi di quelli della SEC (circa 5 trimestri). "
                              f"Gli importi sono in {valuta}, la valuta dei bilanci. Dove un dato manca c'è un trattino: non lo sostituisco con stime.")
    if eta > GIORNI_VECCHIO:
        avvisi_dati.append(f"L'ultimo bilancio depositato è di {eta} giorni fa: controlla se l'azienda ne ha pubblicato uno più recente.")
    if t["classi_azioni"] > 1:
        avvisi_dati.append(f"Azioni in circolazione: somma di {t['classi_azioni']} classi di azioni.")
    return {
        "titolo": {"id": s["id"], "nome": s["nome"], "sigla": s.get("sigla", ""), "valuta": valuta},
        "disponibile": True,
        "origine_bilanci": origine,
        "motivo": None,
        "bilancio": {"fine": t["fine"], "tipo": t["tipo"], "eta_giorni": eta},
        "riepilogo": [per_id[i] for i in numeri_chiave(per_id)],
        "attenzioni": [{"passo": passo, "etichetta": v["etichetta"], "nota": v["nota"]} for passo, v in tutte if v["tono"] == "attenzione"],
        "mancanti": sum(1 for _, v in tutte if v["tono"] == "manca"),
        "avvisi_dati": avvisi_dati,
        "passi": elenco,
        "peg_valore_teorico": peg_valore_teorico.valutazione(
            prezzo, stima, affidabilita=_affidabilita(stima)) if stima and stima.get("utile_1y") is not None else None,
        "valore_equo": valore_equo_semplice.calcola(prezzo, stima, capitalizzazione, crescita_attesa(stima), crescita_ricavi, scelte,
                                                    CRESCITA_TROPPO_ALTA_PCT),
        "fonti": [("Bilanci: moduli depositati alla SEC (EDGAR), calcoli dai prospetti da verificare sul comunicato." if origine == "sec" else
                   "Bilanci: Yahoo Finance (dati non ufficiali, meno completi): da verificare sul comunicato dell'azienda."),
                  "Stime: media degli analisti letta da Yahoo Finance.", "Prezzo: ultimo prezzo salvato dall'app."],
    }
