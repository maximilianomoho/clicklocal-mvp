"""Web Push separado para cuentas comerciales de ClickLocal."""

import hashlib
import json
import logging
import os
import requests
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import BoundedSemaphore
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from push_notifications import configuracion_vapid, validar_suscripcion

TABLA_SUSCRIPCIONES_COMERCIO = "comercio_push_suscripciones"
TABLA_EVENTOS_COMERCIO = "comercio_push_eventos"
TIPO_EVENTO_APERTURA_EXTERNA = "apertura_tienda_externa"
VENTANA_DEDUPLICACION_SEGUNDOS = 2
TIMEOUT_PUSH_SEGUNDOS = 3
_ZONA_ESTADISTICAS = ZoneInfo("America/Argentina/Buenos_Aires")
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="clicklocal-push")
_ENVIO_SEMAFORO = BoundedSemaphore(2)
_PROVEEDORES_PUSH_AUTORIZADOS = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
    "notify.windows.com",
)
_LOGGER = logging.getLogger("clicklocal.commercial_push")


class _SesionPushSinRedirecciones(requests.Session):
    """Mantiene el control de redirecciones sin pasarlo a pywebpush."""

    def post(self, url, **kwargs):
        kwargs["allow_redirects"] = False
        return super().post(url, **kwargs)


def comercial_webpush_habilitado():
    valor = os.getenv("CLICKLOCAL_COMMERCIAL_WEBPUSH_ENABLED", "0")
    return str(valor).strip().lower() in {"1", "true", "yes", "on"} and all(
        configuracion_vapid().values()
    )


def mensaje_apertura_externa(aperturas_hoy):
    mensaje = {
        "title": "¡ClickLocal te acercó un cliente!",
        "body": "Un usuario acaba de ingresar a tu tienda online.",
        "url": "/panel#notificaciones-comerciales",
    }
    if aperturas_hoy is not None:
        mensaje["body"] += f"\nHoy: {int(aperturas_hoy)} aperturas."
    return mensaje


def _clave_privada_compatible(config):
    clave = config["private_key"]
    if "BEGIN" not in clave:
        return clave
    from py_vapid import Vapid
    return Vapid.from_pem(clave.encode("ascii"))


def _clave_deduplicacion(comercio_id, actor_id, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    ventana = int(ahora.timestamp() // VENTANA_DEDUPLICACION_SEGUNDOS)
    material = f"{comercio_id}|{actor_id or 'anonimo'}|{ventana}"
    return hashlib.sha256(
        f"{TIPO_EVENTO_APERTURA_EXTERNA}|{material}".encode("utf-8")
    ).hexdigest()


def _validar_suscripcion_comercial(datos):
    suscripcion = validar_suscripcion(datos)
    if not suscripcion:
        return None
    try:
        endpoint = urlparse(suscripcion["endpoint"])
        host = (endpoint.hostname or "").lower().rstrip(".")
        if (
            endpoint.username or endpoint.password or not host
            or endpoint.path == ""
            or endpoint.query or endpoint.fragment
            or (endpoint.port not in (None, 443))
            or not any(
                host == proveedor or host.endswith("." + proveedor)
                for proveedor in _PROVEEDORES_PUSH_AUTORIZADOS
            )
        ):
            return None
    except ValueError:
        return None
    return suscripcion


def guardar_suscripcion_comercial(supabase, comercio_id, datos):
    suscripcion = _validar_suscripcion_comercial(datos)
    if not comercio_id or not suscripcion:
        raise ValueError("Suscripción Web Push inválida")
    fila = {
        **suscripcion,
        "comercio_id": str(comercio_id),
        "activo": True,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }
    try:
        supabase.table(TABLA_SUSCRIPCIONES_COMERCIO).insert(fila).execute()
    except Exception:
        # El UNIQUE global del endpoint decide atómicamente quién lo posee.
        # Nunca se actualiza comercio_id mediante upsert.
        pass
    return (
        supabase.table(TABLA_SUSCRIPCIONES_COMERCIO)
        .update({
            "p256dh": suscripcion["p256dh"],
            "auth": suscripcion["auth"],
            "activo": True,
            "updated_at": fila["updated_at"],
        })
        .eq("comercio_id", str(comercio_id))
        .eq("endpoint", suscripcion["endpoint"])
        .execute()
    )


def desactivar_suscripcion_comercial(supabase, comercio_id, endpoint):
    if not comercio_id or not isinstance(endpoint, str) or not endpoint.strip():
        raise ValueError("Endpoint Web Push inválido")
    return (
        supabase.table(TABLA_SUSCRIPCIONES_COMERCIO)
        .update({"activo": False, "updated_at": datetime.now(timezone.utc).isoformat()})
        .eq("comercio_id", str(comercio_id))
        .eq("endpoint", endpoint.strip())
        .execute()
    )


def _aperturas_hoy(supabase, comercio_id, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    ahora_local = ahora.astimezone(_ZONA_ESTADISTICAS)
    inicio_local = ahora_local.replace(hour=0, minute=0, second=0, microsecond=0)
    fin_local = inicio_local + timedelta(days=1)
    inicio = inicio_local.astimezone(timezone.utc)
    fin = fin_local.astimezone(timezone.utc)
    try:
        respuesta = (
            supabase.table("eventos_analytics")
            .select("id", count="exact")
            .eq("tipo_evento", "click_tienda_externa")
            .eq("comercio_id", str(comercio_id))
            .gte("created_at", inicio.isoformat())
            .lt("created_at", fin.isoformat())
            .execute()
        )
        total = getattr(respuesta, "count", None)
        if isinstance(total, int):
            return total
        return len(respuesta.data or [])
    except Exception as error:
        _LOGGER.warning(
            "No se pudo contar aperturas comerciales: comercio=%s tipo=%s",
            comercio_id,
            type(error).__name__,
        )
        return None


def notificar_apertura_tienda_externa(supabase, comercio_id, actor_id=None, ahora=None):
    ahora = ahora or datetime.now(timezone.utc)
    dedupe_key = _clave_deduplicacion(comercio_id, actor_id, ahora)
    try:
        supabase.table(TABLA_EVENTOS_COMERCIO).insert({
            "comercio_id": str(comercio_id),
            "tipo_evento": TIPO_EVENTO_APERTURA_EXTERNA,
            "dedupe_key": dedupe_key,
            "created_at": ahora.isoformat(),
        }).execute()
    except Exception:
        return {"estado": "duplicado_o_no_registrado", "enviadas": 0}

    aperturas = _aperturas_hoy(supabase, comercio_id, ahora)
    if not comercial_webpush_habilitado():
        return {
            "estado": "deshabilitado",
            "enviadas": 0,
            "aperturas_hoy": aperturas,
        }

    suscripciones = (
        supabase.table(TABLA_SUSCRIPCIONES_COMERCIO)
        .select("id,endpoint,p256dh,auth")
        .eq("comercio_id", str(comercio_id))
        .eq("activo", True)
        .execute().data or []
    )
    config = configuracion_vapid()
    payload = json.dumps(mensaje_apertura_externa(aperturas), ensure_ascii=False)
    from pywebpush import webpush

    enviadas = 0
    sesion_push = _SesionPushSinRedirecciones()
    for suscripcion in suscripciones:
        try:
            respuesta_push = webpush(
                subscription_info={
                    "endpoint": suscripcion["endpoint"],
                    "keys": {
                        "p256dh": suscripcion["p256dh"],
                        "auth": suscripcion["auth"],
                    },
                },
                data=payload,
                vapid_private_key=_clave_privada_compatible(config),
                vapid_claims={"sub": config["subject"]},
                timeout=TIMEOUT_PUSH_SEGUNDOS,
                requests_session=sesion_push,
            )
            enviadas += 1
            _LOGGER.info(
                "Web Push comercial enviado: comercio=%s estado=%s",
                comercio_id,
                getattr(respuesta_push, "status_code", "ok"),
            )
        except Exception as error:
            respuesta = getattr(error, "response", None)
            _LOGGER.warning(
                "Web Push comercial falló: comercio=%s tipo=%s estado=%s",
                comercio_id,
                type(error).__name__,
                getattr(respuesta, "status_code", "sin_respuesta"),
            )
            if getattr(respuesta, "status_code", None) in {404, 410}:
                desactivar_suscripcion_comercial(
                    supabase, comercio_id, suscripcion.get("endpoint")
                )
    return {"estado": "enviado", "enviadas": enviadas, "aperturas_hoy": aperturas}


def programar_apertura_tienda_externa(supabase, comercio_id, actor_id=None):
    """Programa el aviso y devuelve inmediatamente sin bloquear la redirección."""
    if not _ENVIO_SEMAFORO.acquire(blocking=False):
        return {"estado": "ocupado", "enviadas": 0}

    def ejecutar():
        try:
            return notificar_apertura_tienda_externa(supabase, comercio_id, actor_id)
        finally:
            _ENVIO_SEMAFORO.release()

    _EXECUTOR.submit(ejecutar)
    return {"estado": "programado", "enviadas": 0}
