"""Validación compartida de enlaces externos configurados por comercios."""

import ipaddress
import re
from urllib.parse import urlsplit, urlunsplit


_ETIQUETA_DOMINIO = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_SUFIJOS_LOCALES = (".localhost", ".local", ".internal", ".home", ".lan")


class EnlaceExternoInvalido(ValueError):
    """La URL no es apta para una redirección pública de ClickLocal."""


def normalizar_enlace_externo(valor):
    """Devuelve una URL HTTPS normalizada o lanza EnlaceExternoInvalido."""
    enlace = str(valor or "").strip()
    if not enlace:
        raise EnlaceExternoInvalido("Ingresá el enlace de tu tienda o menú.")
    if len(enlace) > 2048 or any(ord(caracter) < 32 for caracter in enlace):
        raise EnlaceExternoInvalido("El enlace no es válido.")
    try:
        partes = urlsplit(enlace)
        puerto = partes.port
    except ValueError as error:
        raise EnlaceExternoInvalido("El enlace no es válido.") from error
    if partes.scheme.lower() != "https":
        raise EnlaceExternoInvalido("El enlace debe comenzar con https://")
    if not partes.hostname or partes.username or partes.password:
        raise EnlaceExternoInvalido("El enlace no es válido.")
    if any(caracter.isspace() for caracter in partes.netloc):
        raise EnlaceExternoInvalido("El enlace no es válido.")
    if puerto is not None and not 1 <= puerto <= 65535:
        raise EnlaceExternoInvalido("El enlace no es válido.")
    try:
        host = partes.hostname.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError as error:
        raise EnlaceExternoInvalido("Ingresá un dominio web válido.") from error
    try:
        direccion_ip = ipaddress.ip_address(host)
    except ValueError:
        direccion_ip = None
    if direccion_ip is not None:
        if not direccion_ip.is_global:
            raise EnlaceExternoInvalido("El enlace debe usar una dirección pública.")
    else:
        etiquetas = host.split(".")
        if (
            host == "localhost"
            or host.endswith(_SUFIJOS_LOCALES)
            or len(host) > 253
            or len(etiquetas) < 2
            or any(not _ETIQUETA_DOMINIO.fullmatch(etiqueta) for etiqueta in etiquetas)
            or etiquetas[-1].isdigit()
        ):
            raise EnlaceExternoInvalido("Ingresá un dominio web válido.")
    netloc = f"[{host}]" if ":" in host and not host.startswith("[") else host
    if puerto is not None:
        netloc = f"{netloc}:{puerto}"
    return urlunsplit(("https", netloc, partes.path or "", partes.query, partes.fragment))
