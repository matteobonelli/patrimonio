"""Protezione delle richieste: indirizzi consentiti, origine delle richieste e password dalla rete locale."""
from __future__ import annotations

import ipaddress
import socket
from http.cookies import SimpleCookie
from urllib.parse import urlparse

from fastapi.responses import JSONResponse

from app.sicurezza import accesso
from app.config import cfg
from app.db import apri


def _host_consentito(host: str) -> bool:
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    if not cfg.rete_locale:
        return False
    try:
        return ipaddress.ip_address(host).is_private
    except ValueError:
        nome = socket.gethostname().lower()
        return host in (nome, f"{nome}.local", f"{nome}.lan", f"{nome}.home")


LOCALI = ("127.0.0.1", "::1", "localhost")


# Raggiungibili anche dalla rete locale senza accesso: servono a entrare.
SENZA_ACCESSO = ("/api/accesso", "/api/esci")


def dal_computer(scope) -> bool:
    cliente = scope.get("client")
    return bool(cliente) and cliente[0] in LOCALI


def cookie_accesso(intestazioni: dict) -> str:
    try:
        jar = SimpleCookie(intestazioni.get("cookie", ""))
    except Exception:
        return ""
    return jar[accesso.NOME_COOKIE].value if accesso.NOME_COOKIE in jar else ""


class Protezione:
    """Accetta solo richieste rivolte a questo computer e fatte dall'interfaccia dell'app.

    Impedisce a un sito aperto nel browser di leggere o modificare i dati di nascosto. Dalla rete
    locale (telefono), se è impostata una password, chiede di essere entrati.
    """

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        intestazioni = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        host = intestazioni.get("host", "")
        nome = host[1:host.index("]")] if host.startswith("[") and "]" in host else host.split(":")[0]
        rifiuto = None
        if not _host_consentito(nome.lower()):
            rifiuto = (403, "Indirizzo non consentito")
        elif scope["method"] not in ("GET", "HEAD", "OPTIONS") and scope["path"].startswith("/api/"):
            origine = intestazioni.get("origin")
            if origine and urlparse(origine).netloc != host:
                rifiuto = (403, "Richiesta proveniente da un altro sito")
            elif not intestazioni.get("content-type", "").startswith("application/json"):
                rifiuto = (415, "Formato della richiesta non valido")
        percorso = scope["path"]
        if (not rifiuto and percorso.startswith("/api/") and percorso not in SENZA_ACCESSO
                and not dal_computer(scope)):
            with apri() as con:
                if not accesso.cookie_valido(con, cookie_accesso(intestazioni)):
                    rifiuto = (401, "Serve la password per entrare", "accesso")
        if rifiuto:
            return await JSONResponse({"errore": rifiuto[1], "codice": rifiuto[2] if len(rifiuto) > 2 else None},
                                      status_code=rifiuto[0])(scope, receive, send)
        await self.app(scope, receive, send)
