from datetime import datetime, timedelta, timezone
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from flask import Flask

from beneficios.errors import BeneficioNoVigenteError
from beneficios.routes import crear_blueprint_publico_beneficios
from beneficios.identity import CLAVE_CONSUMIDOR, CLAVE_IDEMPOTENCIAS
from beneficios.types import (
    Beneficio,
    CodigoBeneficio,
    ModalidadBeneficio,
    ObjetivoBeneficio,
    TipoDescuento,
    TipoObjetivo,
)


BENEFICIO_ID = "10000000-0000-4000-8000-000000000001"
COMERCIO_ID = "20000000-0000-4000-8000-000000000001"
AHORA = datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)


def beneficio():
    return Beneficio(
        id=BENEFICIO_ID,
        comercio_id=COMERCIO_ID,
        titulo="20% OFF",
        objetivo=ObjetivoBeneficio(TipoObjetivo.COMERCIO, COMERCIO_ID),
        tipo_descuento=TipoDescuento.PORCENTAJE,
        valor_descuento=Decimal("20"),
        vigente_desde=AHORA - timedelta(days=1),
        vigente_hasta=AHORA + timedelta(days=1),
    )


class ServicioFalso:
    def __init__(self, error=None):
        self.error = error
        self.solicitudes = []
        self.consumos = []
        self.ventas = []

    def obtener_detalle(self, beneficio_id):
        assert beneficio_id == BENEFICIO_ID
        return beneficio()

    def generar_codigo(self, solicitud):
        if self.error:
            raise self.error
        self.solicitudes.append(solicitud)
        return CodigoBeneficio(
            beneficio_id=BENEFICIO_ID,
            codigo="ABCD-EFGH-IJKL-MNOP",
            emitido_en=AHORA,
            vence_en=AHORA + timedelta(hours=8),
        )


def aplicacion(
    servicio,
    whatsapp="https://wa.me/5493430000000?text=codigo",
    llamadas_whatsapp=None,
    comercio_habilitado=True,
    resolver_titulo_visible=None,
    resolver_nombre_comercio=None,
    codigos_habilitados=True,
):
    app = Flask(__name__)
    app.secret_key = "secreto-ficticio-de-prueba"

    def construir_whatsapp(comercio_id, mensaje):
        if llamadas_whatsapp is not None:
            llamadas_whatsapp.append((comercio_id, mensaje))
        return whatsapp

    app.register_blueprint(crear_blueprint_publico_beneficios(
        lambda: servicio,
        lambda: "csrf-publico",
        construir_whatsapp,
        lambda comercio_id: comercio_habilitado,
        resolver_titulo_visible,
        resolver_nombre_comercio,
        codigos_habilitados,
    ))
    return app


def test_emision_de_codigos_esta_desactivada_por_defecto():
    servicio = ServicioFalso()
    respuesta = aplicacion(
        servicio,
        codigos_habilitados=False,
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 410
    assert servicio.solicitudes == []


def test_publico_exige_csrf():
    respuesta = aplicacion(ServicioFalso()).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo"
    )
    assert respuesta.status_code == 403


def test_whatsapp_directo_solicita_oferta_sin_generar_codigo():
    class ServicioVigente(ServicioFalso):
        def obtener_detalle(self, beneficio_id):
            ahora = datetime.now(timezone.utc)
            return replace(
                super().obtener_detalle(beneficio_id),
                vigente_desde=ahora - timedelta(minutes=1),
                vigente_hasta=ahora + timedelta(minutes=1),
            )

    servicio = ServicioVigente()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_titulo_visible=lambda _beneficio: "20% OFF en Hamburguesa",
        resolver_nombre_comercio=lambda _comercio_id: "Bodegón del Parque",
    ).test_client().get(f"/beneficios/{BENEFICIO_ID}/solicitar-whatsapp")

    assert respuesta.status_code == 302
    assert respuesta.location.startswith("https://wa.me/")
    assert servicio.solicitudes == []
    assert llamadas_whatsapp == [(
        COMERCIO_ID,
        "Hola, quiero solicitar en Bodegón del Parque la oferta ClickLocal "
        "20% OFF en Hamburguesa.",
    )]
    assert "código" not in llamadas_whatsapp[0][1].lower()


def test_whatsapp_directo_rechaza_promocion_exclusivamente_presencial():
    class ServicioPresencial(ServicioFalso):
        def obtener_detalle(self, beneficio_id):
            ahora = datetime.now(timezone.utc)
            return replace(
                super().obtener_detalle(beneficio_id),
                modalidades=frozenset({ModalidadBeneficio.PRESENCIAL}),
                vigente_desde=ahora - timedelta(minutes=1),
                vigente_hasta=ahora + timedelta(minutes=1),
            )

    servicio = ServicioPresencial()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio, llamadas_whatsapp=llamadas_whatsapp
    ).test_client().get(f"/beneficios/{BENEFICIO_ID}/solicitar-whatsapp")

    assert respuesta.status_code == 400
    assert servicio.solicitudes == []
    assert llamadas_whatsapp == []


def test_whatsapp_directo_rechaza_promocion_vencida_sin_generar_codigo():
    servicio = ServicioFalso()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio, llamadas_whatsapp=llamadas_whatsapp
    ).test_client().get(f"/beneficios/{BENEFICIO_ID}/solicitar-whatsapp")

    assert respuesta.status_code == 409
    assert respuesta.get_json()["mensaje"] == "El beneficio no está vigente."
    assert servicio.solicitudes == []
    assert llamadas_whatsapp == []


def test_publico_emite_con_identidad_e_idempotencia_estables():
    servicio = ServicioFalso()
    llamadas_whatsapp = []
    cliente = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
    ).test_client()
    cabeceras = {"X-CSRF-Token": "csrf-publico"}

    primera = cliente.post(f"/beneficios/{BENEFICIO_ID}/codigo", headers=cabeceras)
    segunda = cliente.post(f"/beneficios/{BENEFICIO_ID}/codigo", headers=cabeceras)

    assert primera.status_code == segunda.status_code == 200
    assert primera.get_json()["codigo"] == "ABCD-EFGH-IJKL-MNOP"
    assert primera.get_json()["whatsapp_url"].startswith("https://wa.me/")
    assert servicio.solicitudes[0].consumidor_id == servicio.solicitudes[1].consumidor_id
    assert servicio.solicitudes[0].idempotency_key == servicio.solicitudes[1].idempotency_key
    assert llamadas_whatsapp[0][0] == COMERCIO_ID
    assert "ABCD-EFGH-IJKL-MNOP" in llamadas_whatsapp[0][1]
    assert "20% OFF" in llamadas_whatsapp[0][1]
    assert primera.get_json()["titulo"] == "20% OFF"


def test_publico_usa_titulo_visible_resuelto_sin_alterar_emision():
    servicio = ServicioFalso()
    llamadas_whatsapp = []
    titulo_visible = "20% OFF en Hamburguesa artesanal"
    cliente = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_titulo_visible=lambda beneficio: (
            titulo_visible if beneficio.id == BENEFICIO_ID else None
        ),
        resolver_nombre_comercio=lambda comercio_id: (
            "Bodegón del Parque" if comercio_id == COMERCIO_ID else None
        ),
    ).test_client()

    respuesta = cliente.post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["titulo"] == titulo_visible
    assert "Bodegón del Parque" in llamadas_whatsapp[0][1]
    assert titulo_visible in llamadas_whatsapp[0][1]
    assert "ABCD-EFGH-IJKL-MNOP" in llamadas_whatsapp[0][1]
    assert servicio.solicitudes[0].beneficio_id == BENEFICIO_ID


def test_publico_conserva_titulo_persistido_si_falla_resolucion_visible():
    servicio = ServicioFalso()
    llamadas_whatsapp = []

    def resolver_fallido(_beneficio):
        raise RuntimeError("fallo ficticio")

    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_titulo_visible=resolver_fallido,
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["titulo"] == "20% OFF"
    assert "20% OFF" in llamadas_whatsapp[0][1]
    assert len(servicio.solicitudes) == 1


def test_publico_conserva_mensaje_anterior_si_falla_nombre_comercial():
    servicio = ServicioFalso()
    llamadas_whatsapp = []

    def resolver_comercio_fallido(_comercio_id):
        raise RuntimeError("fallo ficticio")

    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_nombre_comercio=resolver_comercio_fallido,
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert llamadas_whatsapp[0][1] == (
        "Hola, quiero usar el beneficio 20% OFF. "
        "Mi código ClickLocal es ABCD-EFGH-IJKL-MNOP."
    )
    assert len(servicio.solicitudes) == 1


def test_beneficio_directo_conserva_titulo_y_agrega_comercio_resuelto():
    servicio = ServicioFalso()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_nombre_comercio=lambda comercio_id: (
            "Comercio de prueba" if comercio_id == COMERCIO_ID else None
        ),
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["titulo"] == "20% OFF"
    assert llamadas_whatsapp[0][1] == (
        "Hola, quiero usar en Comercio de prueba el beneficio 20% OFF. "
        "Mi código ClickLocal es ABCD-EFGH-IJKL-MNOP."
    )


def test_publicacion_conserva_titulo_y_agrega_comercio_resuelto():
    class ServicioPublicacionFalso(ServicioFalso):
        def obtener_detalle(self, beneficio_id):
            assert beneficio_id == BENEFICIO_ID
            return replace(
                beneficio(),
                titulo="20% OFF en publicación",
                objetivo=ObjetivoBeneficio(
                    TipoObjetivo.PUBLICACION,
                    "30000000-0000-4000-8000-000000000001",
                ),
            )

    servicio = ServicioPublicacionFalso()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
        resolver_nombre_comercio=lambda _comercio_id: "Comercio de prueba",
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert respuesta.get_json()["titulo"] == "20% OFF en publicación"
    assert "Comercio de prueba" in llamadas_whatsapp[0][1]
    assert "20% OFF en publicación" in llamadas_whatsapp[0][1]


def test_comercio_desactivado_responde_404_sin_emitir_ni_crear_identidad():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio, comercio_habilitado=False).test_client()

    respuesta = cliente.post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 404
    assert servicio.solicitudes == []
    with cliente.session_transaction() as sesion:
        assert CLAVE_CONSUMIDOR not in sesion
        assert CLAVE_IDEMPOTENCIAS not in sesion


def test_comercio_gastronomico_no_publicado_responde_404_sin_emitir():
    servicio = ServicioFalso()
    respuesta = aplicacion(
        servicio,
        comercio_habilitado=False,
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 404
    assert servicio.solicitudes == []


def test_publico_sin_whatsapp_permite_presentacion_presencial():
    servicio = ServicioFalso()
    respuesta = aplicacion(servicio, whatsapp="").test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )
    datos = respuesta.get_json()
    assert datos["whatsapp_url"] is None
    assert datos["permite_presentar"] is True
    assert len(servicio.solicitudes) == 1


def test_publico_no_convierte_emision_en_consumo():
    rutas = Path("beneficios/routes.py").read_text(encoding="utf-8")
    bloque = rutas.split("def crear_blueprint_publico_beneficios", 1)[1]
    assert "generar_codigo" in bloque
    assert "consumir_codigo" not in bloque
    assert "activacion_whatsapp" not in bloque


def test_app_resuelve_nombre_comercial_en_servidor_y_lo_inyecta_en_emision():
    aplicacion = Path("app.py").read_text(encoding="utf-8")
    assert "def _nombre_comercio_beneficio_publico(comercio_id):" in aplicacion
    assert "comercio = _cargar_comercio_publico(comercio_id)" in aplicacion
    assert 'comercio.get("nombre_negocio")' in aplicacion
    assert "_nombre_comercio_beneficio_publico," in aplicacion


def test_obtener_o_compartir_codigo_no_registra_consumo_ni_venta():
    servicio = ServicioFalso()
    llamadas_whatsapp = []
    respuesta = aplicacion(
        servicio,
        llamadas_whatsapp=llamadas_whatsapp,
    ).test_client().post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )

    assert respuesta.status_code == 200
    assert llamadas_whatsapp
    assert servicio.consumos == []
    assert servicio.ventas == []


def test_publico_oculta_error_interno_y_controla_no_vigente():
    cliente = aplicacion(ServicioFalso(BeneficioNoVigenteError())).test_client()
    respuesta = cliente.post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )
    assert respuesta.status_code == 409
    assert respuesta.get_json()["mensaje"] == "El beneficio no está vigente."

    cliente = aplicacion(ServicioFalso(RuntimeError("dato sensible"))).test_client()
    respuesta = cliente.post(
        f"/beneficios/{BENEFICIO_ID}/codigo",
        headers={"X-CSRF-Token": "csrf-publico"},
    )
    assert respuesta.status_code == 503
    assert "dato sensible" not in respuesta.get_data(as_text=True)


def test_presentacion_publica_usa_acciones_directas_sin_codigos():
    detalle = Path("templates/detalle.html").read_text(encoding="utf-8")
    html = Path("templates/beneficios/_publico_modal.html").read_text(
        encoding="utf-8"
    )
    javascript = Path("static/beneficios/publico.js").read_text(encoding="utf-8")

    assert "{% include 'beneficios/_publico_modal.html' %}" in detalle
    assert "Cancelar" in html
    assert "Ver comercio" in html
    assert "Solicitar por WhatsApp" in html
    assert "Mostrar oferta en el comercio" in html
    assert "solicitar-whatsapp" in html
    assert "solicitar-whatsapp" in Path("beneficios/routes.py").read_text(encoding="utf-8")
    assert "/codigo" not in html
    assert "Tu código individual" not in html
    assert "Presentá tu código individual" not in html
    assert "Condiciones de la promoción" in html
    assert "<h3>Modalidades</h3>" in html
    assert "<h3>Formas de pago</h3>" in html
    assert "Hasta agotar stock" in html
    assert "fetch(" not in javascript
    assert "generar_codigo" not in javascript
    assert '"Quedan "' in javascript
    assert '"Finaliza el "' in javascript
    assert '"Finaliza en "' not in javascript
    assert '" (" + zona + ")"' not in javascript


def test_app_conecta_beneficios_con_configuracion_explicita_del_entorno():
    fuente = Path("app.py").read_text(encoding="utf-8")

    assert "ConfiguracionBeneficios.desde_entorno" in fuente
    assert "_configuracion_beneficios.parametros_conexion()" in fuente
    assert "secreto_codigos=_configuracion_beneficios.secreto_codigos" in fuente
    assert "clicklocal_beneficios_ui_test" not in fuente
    assert "crear_blueprint_publico_beneficios" in fuente
    assert "_cargar_comercio_publico(comercio_id) is not None" in fuente
