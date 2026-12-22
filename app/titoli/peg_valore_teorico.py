"""Formule del PEG e del valore teorico per la scheda «Controllo» (metodo a PEG dei comparabili).

Solo calcolo: riceve numeri già letti e restituisce numeri (niente rete, niente database). Tutte le crescite sono in PERCENTUALE
(88,16 vuol dire 88,16%): Yahoo le dà in decimale (0,8816) e la conversione si fa in un solo punto, `decimale_in_pct`.

Regole:
- non si inventa niente: se manca un dato o è negativo o nullo, il risultato è None («non significativo»);
- il PEG mediano dei comparabili NON si ricava dal target degli analisti (sarebbe un ragionamento circolare): arriva da fuori;
- il PEG = 1 è solo una simulazione teorica secondaria, mai il valore equo principale.
"""
from __future__ import annotations

from statistics import median

PEG_SIMULAZIONE = 1.0       # solo come simulazione secondaria


def decimale_in_pct(valore: float | None) -> float | None:
    """Da decimale a percentuale: 0,2903 → 29,03. Yahoo dà le crescite in decimale."""
    return None if valore is None else valore * 100


def pe_forward(prezzo: float | None, eps_prossimo: float | None) -> float | None:
    """Prezzo ÷ EPS del prossimo esercizio. Vuoto se l'EPS non è positivo."""
    if prezzo is None or eps_prossimo is None or prezzo <= 0 or eps_prossimo <= 0:
        return None
    return prezzo / eps_prossimo


def crescita_annuale_pct(eps_prossimo: float | None, eps_corrente: float | None) -> float | None:
    """[(EPS prossimo ÷ EPS corrente) − 1] × 100. Vuoto se la base non è positiva o il risultato non è positivo."""
    if eps_prossimo is None or eps_corrente is None or eps_corrente <= 0 or eps_prossimo <= 0:
        return None
    crescita = (eps_prossimo / eps_corrente - 1) * 100
    return crescita if crescita > 0 else None


def cagr_pct(eps_iniziale: float | None, eps_finale: float | None, anni: float | None) -> float | None:
    """[(EPS finale ÷ EPS iniziale)^(1 ÷ anni) − 1] × 100. Vuoto se un EPS non è positivo, gli anni non sono positivi o il tasso non è positivo."""
    if eps_iniziale is None or eps_finale is None or anni is None or eps_iniziale <= 0 or eps_finale <= 0 or anni <= 0:
        return None
    tasso = ((eps_finale / eps_iniziale) ** (1 / anni) - 1) * 100
    return tasso if tasso > 0 else None


def peg(pe: float | None, crescita_pct: float | None) -> float | None:
    """P/E ÷ crescita in %. «Non significativo» (None) se il P/E o la crescita non sono positivi."""
    if pe is None or crescita_pct is None or pe <= 0 or crescita_pct <= 0:
        return None
    return pe / crescita_pct


def crescita_pluriennale(crescita_5_anni_pct: float | None, eps_per_anno: dict[int, float] | None = None,
                         anno_iniziale: int | None = None) -> dict | None:
    """Il tasso di crescita da usare, con la gerarchia: 1) crescita quinquennale attesa dagli analisti; 2) CAGR dalle stime EPS
    di più esercizi (dal `anno_iniziale` all'ultimo anno disponibile, almeno 2 anni di distanza); 3) niente.
    Restituisce {"pct", "anni", "origine"} oppure None."""
    if crescita_5_anni_pct is not None and crescita_5_anni_pct > 0:
        return {"pct": crescita_5_anni_pct, "anni": 5, "origine": "analisti_5_anni"}
    if eps_per_anno and anno_iniziale in eps_per_anno:
        finale = max(eps_per_anno)
        anni = finale - anno_iniziale
        if anni >= 2:
            tasso = cagr_pct(eps_per_anno[anno_iniziale], eps_per_anno[finale], anni)
            if tasso is not None:
                return {"pct": tasso, "anni": anni, "origine": "cagr_eps"}
    return None


def peg_mediano(peg_comparabili: list[float | None]) -> float | None:
    """Mediana dei PEG dei comparabili, scartando quelli mancanti o non positivi. Vuoto se non ne resta nessuno."""
    validi = [p for p in peg_comparabili if p is not None and p > 0]
    return median(validi) if validi else None


def valore_teorico(eps_prossimo: float | None, crescita_pct: float | None, peg_obiettivo: float | None) -> float | None:
    """Target teorico = EPS prossimo esercizio × crescita (%) × PEG obiettivo (cioè il P/E = crescita × PEG)."""
    if eps_prossimo is None or crescita_pct is None or peg_obiettivo is None:
        return None
    if eps_prossimo <= 0 or crescita_pct <= 0 or peg_obiettivo <= 0:
        return None
    return eps_prossimo * crescita_pct * peg_obiettivo


def simulazione_peg_1(eps_prossimo: float | None, crescita_pct: float | None) -> float | None:
    """La simulazione teorica a PEG = 1: solo un confronto secondario, non il valore equo."""
    return valore_teorico(eps_prossimo, crescita_pct, PEG_SIMULAZIONE)


def potenziale_pct(riferimento: float | None, prezzo: float | None) -> float | None:
    """Di quanto un valore (target o valore teorico) sta sopra (+) o sotto (−) il prezzo, in %."""
    if riferimento is None or prezzo is None or prezzo <= 0:
        return None
    return (riferimento / prezzo - 1) * 100


# --------------------------------------------------------------------------- il blocco per la scheda
def pe_anomalo(pe_implicito: float | None, pe_comparabili: list[float | None]) -> str | None:
    """Confronta il P/E implicito dal valore teorico con i P/E forward dei concorrenti. Segnala se sta fuori dalla loro
    forchetta. Con meno di 3 P/E validi il confronto non ha senso: nessun giudizio."""
    validi = sorted(x for x in pe_comparabili if x is not None and x > 0)
    if pe_implicito is None or len(validi) < 3:
        return None
    if pe_implicito > validi[-1]:
        return f"Il P/E implicito ({pe_implicito:.1f}) è più alto di tutti i comparabili (massimo {validi[-1]:.1f}): valutazione anomala."
    if pe_implicito < validi[0]:
        return f"Il P/E implicito ({pe_implicito:.1f}) è più basso di tutti i comparabili (minimo {validi[0]:.1f}): valutazione anomala."
    return None


MINIMO_COMPARABILI = 3      # sotto questo numero la mediana dei comparabili non si usa


def riga_comparabile(dati: dict) -> dict:
    """Da prezzo e utili attesi di un titolo simile: il suo P/E forward e il PEG annuale (stesse formule del titolo).
    Il PEG annuale del comparabile è solo informativo: NON entra nel PEG mediano pluriennale (metodo diverso)."""
    pe = pe_forward(dati.get("prezzo"), dati.get("utile_1y"))
    return {"simbolo": dati.get("simbolo", ""), "pe_forward": pe,
            "peg_annuale": peg(pe, crescita_annuale_pct(dati.get("utile_1y"), dati.get("utile_0y")))}


def valutazione(prezzo: float | None, stima: dict | None, peg_comparabili: list[float | None] | None = None,
                comparabili: list[dict] | None = None, affidabilita: str | None = None) -> dict:
    """Il blocco «PEG e valore teorico» della scheda. Tutte le crescite in %, tutti i dati dichiarati o assenti (None).

    stima: utile_0y / utile_1y (EPS dell'esercizio corrente e prossimo), eps_per_anno {anno: EPS}, crescita_5_anni_pct,
    obiettivi {media, mediana, minimo, massimo, analisti}, analisti_1y, giorno. Il metodo usato è dichiarato in `metodo`:
    - «peg_comparabili»: valore teorico = EPS prossimo × crescita pluriennale × PEG mediano dei comparabili;
    - «relativo_pe»: metodo DISTINTO, senza crescita pluriennale: EPS prossimo × mediana dei P/E forward dei comparabili;
    - «solo_peg_annuale»: si mostra il PEG annuale ma NON si ricava un valore equo (manca la crescita pluriennale o i comparabili);
    - «non_disponibile»: mancano gli EPS.
    """
    stima = stima or {}
    comparabili = comparabili if comparabili is not None else stima.get("comparabili")
    eps_corrente, eps_prossimo = stima.get("utile_0y"), stima.get("utile_1y")
    pe = pe_forward(prezzo, eps_prossimo)
    crescita_annuale = crescita_annuale_pct(eps_prossimo, eps_corrente)
    peg_annuale = peg(pe, crescita_annuale)
    eps_anni = stima.get("eps_per_anno") or {}
    pluriennale = crescita_pluriennale(stima.get("crescita_5_anni_pct"), eps_anni, _anno_prossimo(eps_anni))
    peg_plur = peg(pe, pluriennale["pct"]) if pluriennale else None
    mediano = peg_mediano(peg_comparabili or [])      # PEG pluriennali dei comparabili (Yahoo non li dà: per ora vuoto)
    righe = [riga_comparabile(c) if "pe_forward" not in c else c for c in (comparabili or [])]
    pe_comp = [r["pe_forward"] for r in righe if r["pe_forward"] is not None]
    pe_mediano = median(pe_comp) if len(pe_comp) >= MINIMO_COMPARABILI else None
    relativo = eps_prossimo * pe_mediano if pe_mediano is not None and eps_prossimo and eps_prossimo > 0 else None
    teorico = valore_teorico(eps_prossimo, pluriennale["pct"], mediano) if pluriennale else None
    pe_implicito = teorico / eps_prossimo if teorico is not None and eps_prossimo else None

    if eps_prossimo is None or eps_prossimo <= 0 or pe is None:
        metodo, motivo = "non_disponibile", "Mancano gli utili per azione attesi (o non sono positivi): il PEG non è significativo."
    elif teorico is not None:
        metodo, motivo = "peg_comparabili", "EPS prossimo esercizio × crescita pluriennale × PEG mediano dei comparabili."
    elif relativo is not None:
        metodo = "relativo_pe"
        motivo = ("Senza crescita pluriennale il PEG non dà un valore equo: si mostra una valutazione relativa, metodo diverso "
                  "(utile atteso × mediana dei P/E forward dei comparabili). Non tiene conto della crescita.")
    else:
        mancano = []
        if pluriennale is None:
            mancano.append("la crescita pluriennale (Yahoo non dà né la crescita a 5 anni né gli EPS di più esercizi)")
        if mediano is None:
            mancano.append("il PEG dei comparabili")
        metodo, motivo = "solo_peg_annuale", "Valore teorico non calcolato: manca " + " e ".join(mancano) + ". Il PEG annuale non basta per un valore equo."

    obiettivi = stima.get("obiettivi")
    target = None
    if obiettivi:
        target = {k: {"valore": obiettivi.get(k), "potenziale_pct": potenziale_pct(obiettivi.get(k), prezzo)}
                  for k in ("media", "mediana", "minimo", "massimo")}
        target["analisti"] = obiettivi.get("analisti", 0)
    return {
        "metodo": metodo, "motivo": motivo,
        "prezzo": prezzo, "eps_corrente": eps_corrente, "eps_prossimo": eps_prossimo,
        "pe_forward": pe, "crescita_annuale_pct": crescita_annuale, "peg_annuale": peg_annuale,
        "crescita_usata": pluriennale, "peg_pluriennale": peg_plur,
        "peg_mediano_comparabili": mediano, "n_peg_comparabili": len([x for x in (peg_comparabili or []) if x is not None and x > 0]),
        "valore_teorico": teorico, "potenziale_teorico_pct": potenziale_pct(teorico, prezzo),
        "pe_implicito": pe_implicito, "avviso_pe": pe_anomalo(pe_implicito, pe_comp),
        "comparabili": righe, "pe_mediano_comparabili": pe_mediano,
        "valore_relativo": relativo, "potenziale_relativo_pct": potenziale_pct(relativo, prezzo),
        "target_analisti": target,
        "fonte": "Yahoo Finance", "data": stima.get("giorno"), "affidabilita": affidabilita,
        "analisti_eps": stima.get("analisti_1y"),
    }


def _anno_prossimo(eps_per_anno: dict[int, float]) -> int | None:
    """L'anno da cui parte il CAGR: il primo anno con EPS stimato dopo quello corrente (l'EPS «prossimo esercizio»)."""
    return sorted(eps_per_anno)[1] if len(eps_per_anno) >= 2 else None
