"""Avvio del server: `python -m app` (di norma tramite avvia.py)."""
from __future__ import annotations

import argparse
import logging
import socket
import sys
import threading
import webbrowser
from pathlib import Path

from .config import cfg


def indirizzo_rete_locale() -> str | None:
    """L'indirizzo di questo computer nella rete di casa (non viene inviato alcun dato)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 80))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def apri_porte(porta: int, rete_locale: bool) -> list[socket.socket]:
    """Apre le porte di ascolto. Solleva OSError se la porta è già occupata.

    Di norma l'app ascolta solo su questo computer (127.0.0.1 e ::1, così «localhost»
    risponde subito anche quando il sistema prova prima l'indirizzo IPv6).
    Con l'accesso dalla rete locale attivo ascolta su tutte le interfacce IPv4.
    """
    principale = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        principale.bind(("0.0.0.0" if rete_locale else "127.0.0.1", porta))
    except OSError:
        principale.close()
        raise
    porte = [principale]
    if socket.has_ipv6:
        locale6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        try:
            locale6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            locale6.bind(("::1", porta))
            porte.append(locale6)
        except OSError:
            locale6.close()         # IPv6 non disponibile: basta l'indirizzo IPv4
    return porte


def main() -> int:
    for flusso in (sys.stdout, sys.stderr):
        try:
            flusso.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(prog="patrimonio", description="Gestione locale del patrimonio personale")
    parser.add_argument("--porta", type=int, help="porta su cui rispondere (predefinita: 8000)")
    dati = parser.add_mutually_exclusive_group()
    dati.add_argument("--db", help="percorso del file dei dati (predefinito: dati/patrimonio.db)")
    dati.add_argument("--demo", action="store_true", help="prova con dati inventati (in dati/demo, rifatti a ogni avvio)")
    parser.add_argument("--no-browser", action="store_true", help="non aprire il browser all'avvio")
    parser.add_argument("--web", help="cartella dell'interfaccia (predefinita: web/); per provare un'interfaccia nuova")
    argomenti = parser.parse_args()
    if argomenti.web:
        cfg.cartella_web = Path(argomenti.web).resolve()
    if argomenti.porta:
        cfg.porta = argomenti.porta
    if argomenti.db:
        cfg.percorso_db = Path(argomenti.db).resolve()

    logging.basicConfig(level=logging.WARNING, format="%(asctime)s  %(message)s", datefmt="%H:%M:%S")
    try:
        porte = apri_porte(cfg.porta, cfg.rete_locale)
    except OSError:
        print(f"\nLa porta {cfg.porta} è già occupata: forse l'app è già aperta in un'altra finestra.")
        print("Chiudi l'altra finestra oppure cambia PORTA nel file .env.\n")
        return 1

    import uvicorn

    from .main import app, avvisa_chiusura

    class Servitore(uvicorn.Server):
        def handle_exit(self, sig, frame):
            avvisa_chiusura()
            super().handle_exit(sig, frame)

    indirizzo = f"http://localhost:{cfg.porta}"
    print("\n  Patrimonio è in funzione.")
    print(f"  Apri nel browser:   {indirizzo}")
    if cfg.rete_locale:
        ip = indirizzo_rete_locale()
        if ip:
            print(f"  Dal telefono (stessa rete Wi-Fi):   http://{ip}:{cfg.porta}")
        print("  ATTENZIONE: l'accesso dalla rete locale è attivo e non richiede password.")
    if argomenti.demo:
        # Solo dopo aver preso la porta: se un'altra demo è aperta, i suoi dati non si toccano.
        from .dimostrativo import prepara
        prepara()
        print("  DIMOSTRAZIONE: dati inventati, rifatti a ogni avvio. I tuoi dati veri non vengono toccati.")
    mancanti = [nome for nome, chiave in (("Finnhub", cfg.finnhub_key), ("Twelve Data", cfg.twelvedata_key)) if not chiave]
    if mancanti and not argomenti.demo:
        print(f"  Chiavi API non configurate: {', '.join(mancanti)} (vedi README.md).")
    print(f"  Dati salvati in:    {cfg.percorso_db}")
    print("  Per chiudere l'app: premi Ctrl+C in questa finestra.\n")

    if not argomenti.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(indirizzo,)).start()
    configurazione = uvicorn.Config(app, log_level="warning", timeout_graceful_shutdown=2)
    try:
        Servitore(configurazione).run(sockets=porte)
    except KeyboardInterrupt:
        pass
    print("\n  Patrimonio chiuso. I dati sono salvati.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
