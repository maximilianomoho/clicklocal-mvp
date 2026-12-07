from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
import hashlib
import json
import math
import unicodedata

from config.supabase_config import supabase_admin
from beneficios.errors import ValidacionBeneficioError
from beneficios.rules import desglosar_total_con_beneficio, esta_dentro_de_condiciones
from beneficios.types import (
    ConsultaBeneficios,
    FormaPagoBeneficio,
    ModalidadBeneficio,
    ObjetivoBeneficio,
    TipoObjetivo,
)

from .delivery import DeliveryError, seleccionar_franja


ESTADOS_PEDIDO = (
    "pendiente",
    "marchando",
    "preparado",
    "cerrado",
    "cancelado",
)

ESTADOS_PAGO = (
    "pendiente",
    "pagado",
)

MODALIDADES_GESTION_BASE = (
    "solo_whatsapp",
    "bandeja",
)

FORMAS_PAGO = (
    "efectivo",
    "transferencia",
    "qr",
    "debito",
    "credito",
)

ETIQUETAS_FORMAS_PAGO = {
    "efectivo": "Efectivo",
    "transferencia": "Transferencia",
    "qr": "QR",
    "debito": "Débito",
    "credito": "Crédito",
}

ORIGENES_PEDIDO = (
    "clicklocal",
    "pos",
    "whatsapp",
    "telefono",
    "qr_mesa",
)

TIPOS_ENTREGA = (
    "delivery",
    "retiro",
    "mesa",
    "mostrador",
)

ORIGENES_CON_CLIENTE_OBLIGATORIO = ("clicklocal",)

SIGUIENTE_ESTADO_PEDIDO = {
    "pendiente": "marchando",
    "marchando": "preparado",
    "preparado": "cerrado",
}

ESTADO_ANTERIOR_PEDIDO = {
    "marchando": "pendiente",
    "preparado": "marchando",
    "cerrado": "preparado",
}


class PedidoError(Exception):
    def __init__(self, mensaje, status_code=400):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.status_code = status_code


def validar_modalidad_gestion_base(valor, permite_none=False):
    """Valida el snapshot de gestión sin inferirlo desde estados u origen."""
    if valor is None and permite_none:
        return None

    modalidad = str(valor or "").strip().lower()
    if modalidad not in MODALIDADES_GESTION_BASE:
        raise PedidoError("Modalidad de gestión inválida.")
    return modalidad


def _texto_canonico(valor, limite=None, minusculas=False):
    texto = unicodedata.normalize("NFKC", str(valor or "")).strip()
    if limite is not None:
        texto = texto[:limite]
    return texto.casefold() if minusculas else texto


def _numero_canonico(valor):
    if valor is None or valor == "":
        return None
    try:
        numero = Decimal(str(valor).strip())
    except (InvalidOperation, TypeError, ValueError):
        return _texto_canonico(valor)
    if not numero.is_finite():
        return _texto_canonico(valor)
    return format(numero.normalize(), "f")


def _detalle_canonico(items):
    if not isinstance(items, list):
        return {"valor_invalido": _texto_canonico(items)}

    detalle = []
    for item in items:
        if not isinstance(item, dict):
            detalle.append({"valor_invalido": _texto_canonico(item)})
            continue

        opciones = item.get("opciones") or []
        if isinstance(opciones, list):
            opciones_canonicas = sorted(
                _texto_canonico(opcion.get("id"))
                if isinstance(opcion, dict)
                else _texto_canonico(opcion)
                for opcion in opciones
            )
        else:
            opciones_canonicas = [_texto_canonico(opciones)]

        detalle.append({
            "id": _texto_canonico(item.get("id")),
            "cantidad": _numero_canonico(item.get("cantidad")),
            "nota": _texto_canonico(item.get("nota"), limite=180),
            "opciones": opciones_canonicas,
        })

    return sorted(
        detalle,
        key=lambda item: json.dumps(
            item,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ),
    )


def construir_idempotency_fingerprint(
    comercio_id,
    nombre,
    apellido,
    telefono_normalizado,
    modalidad,
    direccion,
    forma_pago,
    paga_con,
    observaciones,
    items,
    cotizacion_delivery,
):
    """Identifica una intención sin usar importes calculados en el navegador."""
    representacion = {
        "comercio_id": _texto_canonico(comercio_id),
        "nombre": _texto_canonico(nombre),
        "apellido": _texto_canonico(apellido),
        "telefono_normalizado": _texto_canonico(telefono_normalizado),
        "modalidad": _texto_canonico(modalidad, minusculas=True),
        "direccion": _texto_canonico(direccion),
        "forma_pago": _texto_canonico(forma_pago, minusculas=True),
        "paga_con": _numero_canonico(paga_con),
        "observaciones": _texto_canonico(observaciones, limite=220),
        "detalle": _detalle_canonico(items),
        "cotizacion_delivery": _texto_canonico(cotizacion_delivery),
    }
    serializado = json.dumps(
        representacion,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(serializado.encode("utf-8")).hexdigest()


def buscar_pedido_idempotente(
    comercio_id,
    idempotency_key,
    idempotency_fingerprint,
    cliente_supabase=None,
):
    if not idempotency_key:
        return None

    db = cliente_supabase or supabase_admin
    configuracion_res = (
        db.table("gastronomia_configuracion")
        .select("comercio_id,activo")
        .eq("comercio_id", comercio_id)
        .eq("activo", True)
        .limit(1)
        .execute()
    )
    if not (configuracion_res.data or []):
        raise PedidoError("El comercio no está recibiendo pedidos.", 403)

    respuesta = (
        db.table("gastronomia_pedidos")
        .select(
            "id,numero_pedido,created_at,texto_pedido,"
            "idempotency_fingerprint"
        )
        .eq("comercio_id", comercio_id)
        .eq("idempotency_key", idempotency_key)
        .limit(1)
        .execute()
    )
    pedidos = respuesta.data or []
    if not pedidos:
        return None

    pedido = pedidos[0]
    if pedido.get("idempotency_fingerprint") != idempotency_fingerprint:
        raise PedidoError(
            "La solicitud de pedido ya fue utilizada con otros datos.",
            409,
        )

    comercio_res = (
        db.table("comercios")
        .select("whatsapp")
        .eq("id", comercio_id)
        .limit(1)
        .execute()
    )
    comercios = comercio_res.data or []
    return {
        "id": pedido.get("id"),
        "numero_pedido": pedido.get("numero_pedido"),
        "created_at": pedido.get("created_at"),
        "texto_pedido": pedido.get("texto_pedido"),
        "whatsapp_comercio": (
            comercios[0].get("whatsapp") if comercios else ""
        ) or "",
        "idempotent_replay": True,
    }


def validar_estado_pedido(estado):
    valor = str(estado or "").strip().lower()
    if valor not in ESTADOS_PEDIDO:
        raise PedidoError("Estado de pedido inválido.")
    return valor


def validar_estado_pago(estado_pago):
    valor = str(estado_pago or "").strip().lower()
    if valor not in ESTADOS_PAGO:
        raise PedidoError("Estado de pago inválido.")
    return valor


def validar_forma_pago(forma_pago):
    valor = str(forma_pago or "").strip().lower()
    if valor not in FORMAS_PAGO:
        raise PedidoError("Forma de pago inválida.")
    return valor


def preparar_actualizacion_estados(
    estado=None,
    estado_pago=None,
    ahora=None,
):
    """Construye un cambio de estados y mantiene sus timestamps asociados."""
    cambios = {}
    instante = ahora or datetime.now(timezone.utc)
    timestamp = (
        instante.isoformat()
        if isinstance(instante, datetime)
        else str(instante)
    )

    if estado is not None:
        estado = validar_estado_pedido(estado)
        cambios["estado"] = estado
        cambios["cerrado_at"] = timestamp if estado == "cerrado" else None

    if estado_pago is not None:
        estado_pago = validar_estado_pago(estado_pago)
        cambios["estado_pago"] = estado_pago
        cambios["pagado_at"] = timestamp if estado_pago == "pagado" else None

    if not cambios:
        raise PedidoError("No se indicó ningún estado para actualizar.")

    return cambios


def preparar_transicion_pedido(estado_actual, accion, ahora=None):
    """Valida una acción operativa y devuelve el cambio de estado permitido."""
    estado_actual = validar_estado_pedido(estado_actual)
    accion = str(accion or "").strip().lower()

    if accion == "avanzar":
        estado_nuevo = SIGUIENTE_ESTADO_PEDIDO.get(estado_actual)
        if not estado_nuevo:
            raise PedidoError("El pedido no puede avanzar desde su estado actual.")
    elif accion == "retroceder":
        estado_nuevo = ESTADO_ANTERIOR_PEDIDO.get(estado_actual)
        if not estado_nuevo:
            raise PedidoError("El pedido no puede retroceder desde su estado actual.")
    elif accion == "cancelar":
        if estado_actual in {"cerrado", "cancelado"}:
            raise PedidoError("El pedido no puede cancelarse desde su estado actual.")
        estado_nuevo = "cancelado"
    else:
        raise PedidoError("Acción de pedido inválida.")

    return preparar_actualizacion_estados(
        estado=estado_nuevo,
        ahora=ahora,
    )


def pedido_es_venta(pedido):
    """Una venta es un pedido pagado que no fue cancelado."""
    return (
        str(pedido.get("estado_pago") or "").strip().lower() == "pagado"
        and str(pedido.get("estado") or "").strip().lower() != "cancelado"
    )


def confirmar_cobro_pedido_base(
    db,
    comercio_id,
    pedido_id,
    modalidad_gestion,
    ahora=None,
):
    """Confirma un cobro Base con condiciones atómicas sobre el snapshot."""
    modalidad_gestion = validar_modalidad_gestion_base(modalidad_gestion)
    consulta = (
        db.table("gastronomia_pedidos")
        .select(
            "id,numero_pedido,estado,estado_pago,total,pagado_at,"
            "modalidad_gestion,origen"
        )
        .eq("id", pedido_id)
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .eq("modalidad_gestion", modalidad_gestion)
        .limit(1)
        .execute()
    )
    filas = consulta.data or []
    if not filas:
        return {"ok": False, "estado": "no_encontrado"}

    pedido = filas[0]
    base = {
        "pedido_id": pedido_id,
        "numero_pedido": pedido.get("numero_pedido"),
        "importe": pedido.get("total") or 0,
    }
    if pedido.get("estado") == "cancelado":
        return {**base, "ok": False, "estado": "cancelado"}
    if pedido.get("estado_pago") == "pagado":
        return {
            **base,
            "ok": True,
            "estado": "ya_confirmado",
            "pagado_at": pedido.get("pagado_at"),
        }

    cambios = preparar_actualizacion_estados(
        estado_pago="pagado",
        ahora=ahora,
    )
    actualizado = (
        db.table("gastronomia_pedidos")
        .update(cambios)
        .eq("id", pedido_id)
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .eq("modalidad_gestion", modalidad_gestion)
        .eq("estado_pago", pedido.get("estado_pago") or "pendiente")
        .neq("estado", "cancelado")
        .execute()
    )
    if actualizado.data or []:
        return {
            **base,
            "ok": True,
            "estado": "confirmado",
            "pagado_at": cambios["pagado_at"],
        }

    verificacion = (
        db.table("gastronomia_pedidos")
        .select("estado,estado_pago,pagado_at")
        .eq("id", pedido_id)
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .eq("modalidad_gestion", modalidad_gestion)
        .limit(1)
        .execute()
    )
    filas_verificacion = verificacion.data or []
    if not filas_verificacion:
        return {**base, "ok": False, "estado": "no_encontrado"}
    actual = filas_verificacion[0]
    if actual.get("estado") == "cancelado":
        return {**base, "ok": False, "estado": "cancelado"}
    if actual.get("estado_pago") == "pagado":
        return {
            **base,
            "ok": True,
            "estado": "ya_confirmado",
            "pagado_at": actual.get("pagado_at"),
        }
    return {**base, "ok": False, "estado": "conflicto"}


def consultar_pedidos_solo_whatsapp(
    db,
    comercio_id,
    filtro,
    pagina,
    columnas="*",
    por_pagina=25,
    ahora=None,
):
    """Consulta un filtro paginado sin cargar las otras categorías."""
    if filtro not in {"pendientes", "cobrados", "cancelados"}:
        raise PedidoError("Filtro de pedidos inválido.")
    pagina = max(1, int(pagina))
    consulta = (
        db.table("gastronomia_pedidos")
        .select(columnas, count="exact")
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .eq("modalidad_gestion", "solo_whatsapp")
    )
    if filtro == "pendientes":
        instante_actual = ahora or datetime.now(timezone.utc)
        if instante_actual.tzinfo is None:
            instante_actual = instante_actual.replace(tzinfo=timezone.utc)
        corte_pendientes = instante_actual.astimezone(timezone.utc) - timedelta(
            hours=168
        )
        consulta = consulta.neq("estado", "cancelado").neq(
            "estado_pago", "pagado"
        ).gte("created_at", corte_pendientes.isoformat())
    elif filtro == "cobrados":
        consulta = consulta.neq("estado", "cancelado").eq(
            "estado_pago", "pagado"
        )
    else:
        consulta = consulta.eq("estado", "cancelado")
    desde = (pagina - 1) * por_pagina
    respuesta = (
        consulta.order("created_at", desc=True)
        .order("id", desc=True)
        .range(desde, desde + por_pagina - 1)
        .execute()
    )
    filas = respuesta.data or []
    total = respuesta.count if isinstance(respuesta.count, int) else len(filas)
    return filas, {
        "pagina": pagina,
        "total": total,
        "total_paginas": max(1, (total + por_pagina - 1) // por_pagina),
    }


def consultar_pedidos_recibidos_base(
    db,
    comercio_id,
    pagina,
    columnas="*",
    por_pagina=25,
):
    """Lista pedidos públicos de un comercio sin inferir su modalidad."""
    pagina = max(1, int(pagina))
    desde = (pagina - 1) * por_pagina
    respuesta = (
        db.table("gastronomia_pedidos")
        .select(columnas, count="exact")
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .order("created_at", desc=True)
        .order("id", desc=True)
        .range(desde, desde + por_pagina - 1)
        .execute()
    )
    filas = respuesta.data or []
    total = respuesta.count if isinstance(respuesta.count, int) else len(filas)
    return filas, {
        "pagina": pagina,
        "total": total,
        "total_paginas": max(1, (total + por_pagina - 1) // por_pagina),
    }


def actualizar_estado_pedido_base(
    db,
    comercio_id,
    pedido_id,
    estado_actual,
    cambios,
    es_cancelacion=False,
):
    """Actualiza Bandeja sin permitir cancelar un cobro ya confirmado."""
    actualizacion = (
        db.table("gastronomia_pedidos")
        .update(cambios)
        .eq("id", pedido_id)
        .eq("comercio_id", comercio_id)
        .eq("origen", "clicklocal")
        .eq("modalidad_gestion", "bandeja")
        .eq("estado", estado_actual)
    )
    if es_cancelacion:
        actualizacion = actualizacion.neq("estado_pago", "pagado")
    return actualizacion.execute().data or []


def _pesos(valor):
    return "$" + f"{round(float(valor)):,.0f}".replace(",", ".")


def generar_texto_whatsapp(
    comercio,
    nombre,
    apellido,
    telefono,
    modalidad,
    direccion,
    forma_pago,
    paga_con,
    observaciones,
    detalle,
    subtotal,
    costo_envio,
    descuento,
    descuento_pct_aplicado,
    total,
    descuento_beneficios=0,
    descuento_pago=0,
):
    lineas = [
        f'Pedido para {comercio.get("nombre_negocio") or ""}',
        "",
        f"Cliente: {nombre} {apellido}",
        f"WhatsApp: {telefono}",
        "",
    ]

    for item in detalle:
        lineas.append(
            f'{item["cantidad"]}x {item["nombre"]} - '
            f'{_pesos(item["subtotal"])}'
        )

        for opcion in item["opciones"]:
            linea_opcion = "  + " + opcion["nombre"]
            if opcion["precio"] > 0:
                linea_opcion += " (" + _pesos(opcion["precio"]) + ")"
            lineas.append(linea_opcion)

        if item["nota"]:
            lineas.append("  Aclaración: " + item["nota"])
        lineas.append("")

    lineas.append("Productos: " + _pesos(subtotal))

    if descuento_beneficios > 0:
        lineas.append(
            "Beneficios ClickLocal: -" + _pesos(descuento_beneficios)
        )

    if descuento_pago > 0:
        medio_descuento = (
            "efectivo" if forma_pago == "efectivo" else "transferencia"
        )
        lineas.append(
            "Descuento "
            + medio_descuento
            + " ("
            + f"{descuento_pct_aplicado:g}"
            + "%): -"
            + _pesos(descuento_pago)
        )

    if modalidad == "delivery":
        lineas.append(
            "Envío: "
            + (_pesos(costo_envio) if costo_envio > 0 else "Gratis")
        )

    lineas.extend([
        "Total: " + _pesos(total),
        "",
        "Modalidad: " + ("Delivery" if modalidad == "delivery" else "Retiro"),
    ])

    if modalidad == "delivery":
        lineas.append("Dirección: " + direccion)

    lineas.append(
        "Forma de pago: "
        + ETIQUETAS_FORMAS_PAGO.get(forma_pago, forma_pago.capitalize())
    )

    if forma_pago == "efectivo" and paga_con is not None:
        lineas.append("Paga con: " + _pesos(paga_con))
        lineas.append("Cambio aproximado: " + _pesos(paga_con - total))

    if observaciones:
        lineas.extend(["", "Aclaración general: " + observaciones])

    return "\n".join(lineas)


def crear_pedido(
    comercio_id,
    nombre,
    apellido,
    telefono,
    telefono_normalizado,
    modalidad,
    direccion,
    forma_pago,
    paga_con,
    observaciones,
    items,
    visitante_id=None,
    sesion_id=None,
    cliente_supabase=None,
    origen="clicklocal",
    aplicar_condiciones_comerciales=True,
    estado_inicial="pendiente",
    estado_pago_inicial="pendiente",
    cotizacion_delivery=None,
    idempotency_key=None,
    idempotency_fingerprint=None,
    modalidad_gestion=None,
    servicio_beneficios=None,
    solo_cotizar=False,
):
    """Crea pedidos sobre un modelo único; ClickLocal conserva sus validaciones."""
    db = cliente_supabase or supabase_admin

    if bool(idempotency_key) != bool(idempotency_fingerprint):
        raise PedidoError("La identificación de la solicitud es inválida.")

    pedido_existente = buscar_pedido_idempotente(
        comercio_id,
        idempotency_key,
        idempotency_fingerprint,
        cliente_supabase=db,
    )
    if pedido_existente:
        return pedido_existente

    origen = str(origen or "").strip().lower()
    if origen not in ORIGENES_PEDIDO:
        raise PedidoError("Origen de pedido inválido.")

    modalidad_gestion = validar_modalidad_gestion_base(
        modalidad_gestion,
        permite_none=True,
    )
    if modalidad_gestion is not None and origen != "clicklocal":
        raise PedidoError(
            "La modalidad de gestión Base solo corresponde a pedidos ClickLocal."
        )

    modalidad = str(modalidad or "").strip().lower()
    if modalidad not in TIPOS_ENTREGA:
        raise PedidoError("Tipo de entrega inválido.")

    forma_pago = validar_forma_pago(forma_pago)
    estados_iniciales = preparar_actualizacion_estados(
        estado=estado_inicial,
        estado_pago=estado_pago_inicial,
    )

    nombre = str(nombre or "").strip()
    apellido = str(apellido or "").strip()
    telefono = str(telefono or "").strip()
    telefono_normalizado = str(telefono_normalizado or "").strip()
    if origen in ORIGENES_CON_CLIENTE_OBLIGATORIO:
        if not nombre:
            raise PedidoError("Ingresá tu nombre.")
        if not telefono or not telefono_normalizado:
            raise PedidoError("Ingresá tu WhatsApp.")

    if not isinstance(items, list) or not items:
        raise PedidoError("El pedido no contiene productos válidos.")
    if any(not isinstance(item, dict) for item in items):
        raise PedidoError("El pedido contiene un producto inválido.")
    for item in items:
        opciones_item = item.get("opciones") or []
        if not isinstance(opciones_item, list):
            raise PedidoError("Las opciones del producto no son válidas.")
        if any(not isinstance(opcion, dict) for opcion in opciones_item):
            raise PedidoError("Las opciones del producto no son válidas.")

    comercio_res = (
        db.table("comercios")
        .select("id,nombre_negocio,whatsapp")
        .eq("id", comercio_id)
        .limit(1)
        .execute()
    )
    comercios = comercio_res.data or []
    if not comercios:
        raise PedidoError("Comercio no encontrado.", 404)
    comercio = comercios[0]

    config_res = (
        db.table("gastronomia_configuracion")
        .select(
            "comercio_id,activo,acepta_delivery,acepta_retiro,"
            "pedido_minimo,costo_envio,descuento_efectivo_pct,"
            "descuento_transferencia_pct,delivery_distancia_activo,"
            "delivery_franjas,delivery_origen_direccion,modalidad_pedidos"
        )
        .eq("comercio_id", comercio_id)
        .eq("activo", True)
        .limit(1)
        .execute()
    )
    configuraciones = config_res.data or []
    if not configuraciones:
        raise PedidoError("El comercio no está recibiendo pedidos.")
    configuracion = configuraciones[0]

    descuento_pago_pct = 0.0
    try:
        if aplicar_condiciones_comerciales and forma_pago == "efectivo":
            descuento_pago_pct = float(
                configuracion.get("descuento_efectivo_pct") or 0
            )
        elif aplicar_condiciones_comerciales and forma_pago == "transferencia":
            descuento_pago_pct = float(
                configuracion.get("descuento_transferencia_pct") or 0
            )
    except (TypeError, ValueError):
        descuento_pago_pct = 0.0
    descuento_pago_pct = min(max(descuento_pago_pct, 0.0), 100.0)

    if origen == "clicklocal":
        modalidad_configurada = validar_modalidad_gestion_base(
            configuracion.get("modalidad_pedidos"),
            permite_none=True,
        )
        if modalidad_configurada is None:
            modalidad_configurada = "solo_whatsapp"
        if (
            modalidad_gestion is not None
            and modalidad_gestion != modalidad_configurada
        ):
            raise PedidoError("La modalidad del pedido cambió; intentá nuevamente.", 409)
        modalidad_gestion = modalidad_configurada

    if modalidad == "delivery" and not configuracion.get("acepta_delivery"):
        raise PedidoError("El comercio no tiene Delivery habilitado.")
    if modalidad == "retiro" and not configuracion.get("acepta_retiro"):
        raise PedidoError("El comercio no tiene Retiro habilitado.")

    producto_ids = []
    for item in items:
        producto_id = str(item.get("id") or "").strip()
        if producto_id and producto_id not in producto_ids:
            producto_ids.append(producto_id)

    if not producto_ids:
        raise PedidoError("El pedido no contiene productos válidos.")

    productos_res = (
        db.table("gastronomia_productos")
        .select("id,nombre,precio,precio_promocional,activo,disponible")
        .eq("comercio_id", comercio_id)
        .in_("id", producto_ids)
        .execute()
    )
    productos_por_id = {
        str(producto.get("id")): producto
        for producto in (productos_res.data or [])
        if producto.get("id")
    }

    beneficios_por_producto = {}
    if (
        origen == "clicklocal"
        and aplicar_condiciones_comerciales
        and servicio_beneficios is not None
    ):
        instante_beneficios = datetime.now(timezone.utc)
        modalidad_beneficio = {
            "delivery": ModalidadBeneficio.DELIVERY,
            "retiro": ModalidadBeneficio.RETIRO,
        }.get(modalidad)
        try:
            vigentes = servicio_beneficios.consultar_vigentes(
                ConsultaBeneficios(
                    tuple(
                        ObjetivoBeneficio(TipoObjetivo.GASTRONOMIA_PRODUCTO, producto_id)
                        for producto_id in producto_ids
                    ),
                    instante_beneficios,
                )
            )
        except Exception as error:
            raise PedidoError("No pudimos validar las promociones.", 503) from error
        for beneficio in vigentes:
            if (
                beneficio.comercio_id == str(comercio_id)
                and beneficio.objetivo.tipo is TipoObjetivo.GASTRONOMIA_PRODUCTO
                and beneficio.objetivo.id in productos_por_id
                and modalidad_beneficio in beneficio.modalidades
                and esta_dentro_de_condiciones(beneficio, instante_beneficios)
            ):
                beneficios_por_producto.setdefault(
                    beneficio.objetivo.id, []
                ).append(beneficio)
        if any(len(items) > 1 for items in beneficios_por_producto.values()):
            raise PedidoError(
                "Hay más de una promoción vigente para el mismo producto.", 409
            )

    opcion_ids = []
    for item in items:
        for opcion in item.get("opciones") or []:
            opcion_id = str(opcion.get("id") or "").strip()
            if opcion_id and opcion_id not in opcion_ids:
                opcion_ids.append(opcion_id)

    opciones_por_id = {}
    grupos_por_id = {}
    if opcion_ids:
        opciones_res = (
            db.table("gastronomia_opciones")
            .select("id,grupo_id,nombre,precio_extra,activo,disponible")
            .in_("id", opcion_ids)
            .execute()
        )
        opciones_db = opciones_res.data or []
        opciones_por_id = {
            str(opcion.get("id")): opcion
            for opcion in opciones_db
            if (
                opcion.get("id")
                and opcion.get("activo") is not False
                and opcion.get("disponible") is not False
            )
        }

    grupos_res = (
        db.table("gastronomia_grupos_opciones")
        .select("id,producto_id,nombre,minimo,maximo,activo")
        .in_("producto_id", producto_ids)
        .execute()
    )
    grupos_por_id = {
        str(grupo.get("id")): grupo
        for grupo in (grupos_res.data or [])
        if (
            grupo.get("id")
            and grupo.get("producto_id")
            and grupo.get("activo") is not False
        )
    }
    grupos_por_producto = {}
    for grupo_id, grupo in grupos_por_id.items():
        grupos_por_producto.setdefault(
            str(grupo.get("producto_id")), []
        ).append((grupo_id, grupo))

    detalle_final = []
    subtotal = 0.0
    subtotal_descuento_pago = 0.0
    descuento_beneficios = 0.0
    conflicto_descuentos = False
    for item in items:
        producto_id = str(item.get("id") or "").strip()
        producto = productos_por_id.get(producto_id)
        if not producto:
            raise PedidoError("Uno de los productos ya no está disponible.")
        if (
            producto.get("activo") is False
            or producto.get("disponible") is False
        ):
            raise PedidoError(
                f'{producto.get("nombre") or "Un producto"} '
                "ya no está disponible."
            )

        cantidad_raw = item.get("cantidad")
        try:
            cantidad = int(cantidad_raw)
            if isinstance(cantidad_raw, bool) or float(cantidad_raw) != cantidad:
                cantidad = 0
        except (TypeError, ValueError):
            cantidad = 0
        if cantidad <= 0 or cantidad > 99:
            raise PedidoError("Cantidad de producto inválida.")

        precio_promocional = producto.get("precio_promocional")
        precio_base = (
            precio_promocional
            if precio_promocional is not None
            else producto.get("precio")
        )
        try:
            precio_base_unitario = float(precio_base or 0)
        except (TypeError, ValueError):
            precio_base_unitario = 0.0
        precio_unitario = precio_base_unitario

        opciones_finales = []
        opciones_vistas = set()
        cantidad_por_grupo = {}
        for opcion_cliente in item.get("opciones") or []:
            opcion_id = str(opcion_cliente.get("id") or "").strip()
            if opcion_id in opciones_vistas:
                raise PedidoError("Una opción está repetida en el producto.")
            opciones_vistas.add(opcion_id)
            opcion = opciones_por_id.get(opcion_id)
            if not opcion:
                raise PedidoError("Una opción del producto ya no está disponible.")
            grupo_id = str(opcion.get("grupo_id") or "")
            grupo = grupos_por_id.get(grupo_id)
            if not grupo or str(grupo.get("producto_id")) != producto_id:
                raise PedidoError("Una opción no corresponde al producto.")
            cantidad_por_grupo[grupo_id] = cantidad_por_grupo.get(grupo_id, 0) + 1
            try:
                precio_extra = float(opcion.get("precio_extra") or 0)
            except (TypeError, ValueError):
                precio_extra = 0.0
            precio_unitario += precio_extra
            opciones_finales.append({
                "id": opcion_id,
                "nombre": str(opcion.get("nombre") or ""),
                "precio": precio_extra,
            })

        for grupo_id, grupo in grupos_por_producto.get(producto_id, []):
            seleccionadas = cantidad_por_grupo.get(grupo_id, 0)
            try:
                minimo = max(int(grupo.get("minimo") or 0), 0)
                maximo = max(int(grupo.get("maximo") or 0), 0)
            except (TypeError, ValueError):
                raise PedidoError("La configuración de opciones no es válida.")
            nombre_grupo = str(grupo.get("nombre") or "Opciones")
            if seleccionadas < minimo:
                raise PedidoError(
                    f"En {nombre_grupo} tenés que elegir al menos {minimo}."
                )
            if maximo > 0 and seleccionadas > maximo:
                raise PedidoError(
                    f"En {nombre_grupo} podés elegir hasta {maximo}."
                )

        nota = str(item.get("nota") or "").strip()[:180]
        subtotal_item = precio_unitario * cantidad
        descuento_item_beneficio = 0.0
        subtotal_item_final = subtotal_item
        candidatas = beneficios_por_producto.get(producto_id, ())
        beneficio = candidatas[0] if candidatas else None
        if beneficio is not None and precio_promocional is None:
            try:
                forma_pago_beneficio = FormaPagoBeneficio(forma_pago)
            except ValueError:
                forma_pago_beneficio = None
            if forma_pago_beneficio not in beneficio.formas_pago:
                raise PedidoError(
                    "La promoción no corresponde a la forma de pago seleccionada."
                )
            try:
                desglose = desglosar_total_con_beneficio(
                    Decimal(str(precio_base_unitario)),
                    cantidad,
                    beneficio,
                )
            except ValidacionBeneficioError as error:
                raise PedidoError(str(error)) from error
            descuento_item_beneficio = float(desglose.descuento)
            subtotal_item_final = round(
                subtotal_item - descuento_item_beneficio, 2
            )
            descuento_beneficios += descuento_item_beneficio
        subtotal += subtotal_item
        if descuento_item_beneficio <= 0:
            subtotal_descuento_pago += subtotal_item
        detalle_item = {
            "id": producto_id,
            "nombre": str(producto.get("nombre") or ""),
            "cantidad": cantidad,
            "precio_unitario": precio_unitario,
            "subtotal": subtotal_item,
            "opciones": opciones_finales,
            "nota": nota,
        }
        if descuento_item_beneficio > 0:
            detalle_item.update({
                "subtotal_original": subtotal_item,
                "descuento_beneficio": descuento_item_beneficio,
                "subtotal_final": subtotal_item_final,
                "beneficio_id": beneficio.id,
            })
        detalle_final.append(detalle_item)

    subtotal = round(subtotal, 2)
    try:
        pedido_minimo = float(configuracion.get("pedido_minimo") or 0)
    except (TypeError, ValueError):
        pedido_minimo = 0.0
    pedido_minimo = round(pedido_minimo, 2)
    if (
        aplicar_condiciones_comerciales
        and pedido_minimo > 0
        and subtotal < pedido_minimo
    ):
        raise PedidoError(
            "El pedido mínimo de este comercio es "
            "$" + f"{round(pedido_minimo):,.0f}".replace(",", ".") + "."
        )

    costo_envio = 0.0
    delivery_distancia_m = None
    if aplicar_condiciones_comerciales and modalidad == "delivery":
        if configuracion.get("delivery_distancia_activo"):
            if not isinstance(cotizacion_delivery, dict) and solo_cotizar:
                costo_envio = 0.0
            elif not isinstance(cotizacion_delivery, dict):
                raise PedidoError("Calculá el envío antes de confirmar el pedido.")
            elif isinstance(cotizacion_delivery, dict):
              try:
                delivery_distancia_m = int(
                    cotizacion_delivery["distancia_m"]
                )
                costo_envio = float(
                    cotizacion_delivery["costo_envio"]
                )
              except (KeyError, TypeError, ValueError) as exc:
                raise PedidoError(
                    "La cotización no es válida. Calculá el envío nuevamente."
                ) from exc
            if delivery_distancia_m is not None and (
                delivery_distancia_m < 0
                or not math.isfinite(costo_envio)
                or costo_envio < 0
            ):
                raise PedidoError(
                    "La cotización no es válida. Calculá el envío nuevamente."
                )
            costo_envio = round(costo_envio, 2)
            if delivery_distancia_m is not None:
              try:
                franja_actual = seleccionar_franja(
                    configuracion.get("delivery_franjas"),
                    delivery_distancia_m,
                )
              except (DeliveryError, ValueError) as exc:
                raise PedidoError("La configuración de delivery no es válida.") from exc
            if delivery_distancia_m is not None and (
                franja_actual is None
                or round(float(franja_actual["precio"]), 2) != costo_envio
            ):
                raise PedidoError(
                    "La cotización cambió. Calculá el envío nuevamente."
                )
        else:
            try:
                costo_envio = float(configuracion.get("costo_envio") or 0)
            except (TypeError, ValueError):
                costo_envio = 0.0
            costo_envio = max(round(costo_envio, 2), 0.0)

    descuento_pct_aplicado = 0.0
    try:
        if aplicar_condiciones_comerciales and forma_pago == "efectivo":
            descuento_pct_aplicado = float(
                configuracion.get("descuento_efectivo_pct") or 0
            )
        elif aplicar_condiciones_comerciales and forma_pago == "transferencia":
            descuento_pct_aplicado = float(
                configuracion.get("descuento_transferencia_pct") or 0
            )
    except (TypeError, ValueError):
        descuento_pct_aplicado = 0.0
    descuento_pct_aplicado = min(max(descuento_pct_aplicado, 0.0), 100.0)
    descuento_pago = round(
        subtotal_descuento_pago * descuento_pct_aplicado / 100, 2
    )
    descuento = round(descuento_pago + descuento_beneficios, 2)
    total = round(subtotal + costo_envio - descuento, 2)

    aviso_descuentos = (
        "La promoción de Beneficios no se combinó con el descuento de la forma de pago. "
        "Se conservó el descuento de pago existente."
        if conflicto_descuentos else ""
    )
    if solo_cotizar:
        return {
            "detalle": detalle_final,
            "subtotal": subtotal,
            "costo_envio": costo_envio,
            "descuento_beneficios": round(descuento_beneficios, 2),
            "descuento_pago": descuento_pago,
            "descuento": descuento,
            "total": total,
            "conflicto_descuentos": conflicto_descuentos,
            "aviso_descuentos": aviso_descuentos,
        }

    paga_con_final = None
    if forma_pago == "efectivo" and aplicar_condiciones_comerciales:
        try:
            paga_con_final = float(paga_con or 0)
        except (TypeError, ValueError):
            paga_con_final = 0
        if paga_con_final < total:
            raise PedidoError("El importe con el que pagás es menor al total.")

    texto_pedido = generar_texto_whatsapp(
        comercio, nombre, apellido, telefono, modalidad, direccion,
        forma_pago, paga_con_final, observaciones, detalle_final, subtotal,
        costo_envio, descuento, descuento_pct_aplicado, total,
        descuento_beneficios, descuento_pago,
    )

    datos_pedido = {
        "numero_pedido": 0,
        "comercio_id": comercio_id,
        "origen": origen,
        "visitante_id": visitante_id,
        "sesion_id": sesion_id,
        "nombre_cliente": nombre,
        "apellido_cliente": apellido,
        "telefono_cliente": telefono,
        "telefono_normalizado": telefono_normalizado,
        "tipo_entrega": modalidad,
        "direccion_entrega": direccion if modalidad == "delivery" else None,
        "forma_pago": forma_pago,
        "paga_con": paga_con_final,
        "subtotal": subtotal,
        "costo_envio": costo_envio,
        "delivery_distancia_m": delivery_distancia_m,
        "descuento": descuento,
        "total": total,
        "observaciones": observaciones or None,
        "detalle": detalle_final,
        "texto_pedido": texto_pedido,
        "estado": estados_iniciales["estado"],
        "estado_pago": estados_iniciales["estado_pago"],
    }
    if estados_iniciales["cerrado_at"] is not None:
        datos_pedido["cerrado_at"] = estados_iniciales["cerrado_at"]
    if estados_iniciales["pagado_at"] is not None:
        datos_pedido["pagado_at"] = estados_iniciales["pagado_at"]
    if idempotency_key:
        datos_pedido["idempotency_key"] = idempotency_key
        datos_pedido["idempotency_fingerprint"] = idempotency_fingerprint
    if modalidad_gestion is not None:
        datos_pedido["modalidad_gestion"] = modalidad_gestion

    try:
        pedido_res = db.table("gastronomia_pedidos").insert(datos_pedido).execute()
    except Exception as error:
        if idempotency_key:
            pedido_existente = buscar_pedido_idempotente(
                comercio_id,
                idempotency_key,
                idempotency_fingerprint,
                cliente_supabase=db,
            )
            if pedido_existente:
                return pedido_existente
        print(
            "ERROR REGISTRANDO PEDIDO GASTRONOMICO:",
            type(error),
            error,
            flush=True,
        )
        raise PedidoError("No se pudo registrar el pedido.", 500) from error

    pedidos = pedido_res.data or []
    if not pedidos:
        raise PedidoError("No se pudo confirmar el pedido.", 500)
    pedido = pedidos[0]
    return {
        "id": pedido.get("id"),
        "numero_pedido": pedido.get("numero_pedido"),
        "created_at": pedido.get("created_at"),
        "detalle": detalle_final,
        "subtotal": subtotal,
        "costo_envio": costo_envio,
        "descuento": descuento,
        "descuento_beneficios": round(descuento_beneficios, 2),
        "descuento_pago": descuento_pago,
        "conflicto_descuentos": conflicto_descuentos,
        "aviso_descuentos": aviso_descuentos,
        "total": total,
        "texto_pedido": texto_pedido,
        "whatsapp_comercio": comercio.get("whatsapp") or "",
        "idempotent_replay": False,
    }
