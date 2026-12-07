from dataclasses import replace
from pathlib import Path
from datetime import datetime, timezone

from flask import Flask

from beneficios.errors import (
    BeneficioActivoExistenteError,
    BeneficioNoEncontradoError,
    CodigoInvalidoError,
)
from beneficios.routes import crear_blueprint_administracion_beneficios
from beneficios.types import ValidacionCodigo


PUBLICACION = "a1000000-0000-4000-8000-000000000002"
PRODUCTO_GASTRONOMICO = "a1000000-0000-4000-8000-000000000003"


def datos_validos():
    return {
        "titulo": "20% OFF", "tipo_descuento": "porcentaje",
        "valor_descuento": "20", "vigente_desde": "2026-11-20T00:00:00-03:00",
        "vigente_hasta": "2026-11-27T00:00:00-03:00",
        "dias_modo": "todos", "dias_semana": [0, 1, 2, 3, 4, 5, 6],
        "horario_modo": "todo", "hora_desde": None, "hora_hasta": None,
        "cupo_maximo": None, "maximo_unidades_codigo": 1,
        "mostrar_codigos_restantes": False, "tema_etiqueta": "clara",
        "metodos": ["whatsapp"],
        "modalidades": ["delivery", "retiro", "presencial"],
        "formas_pago": ["efectivo", "transferencia"],
        "hasta_agotar_stock": False,
        "mostrar_cuenta_regresiva": False,
    }


class ServicioFalso:
    def __init__(self, *, pertenece=True, codigo_valido=True):
        self.pertenece = pertenece
        self.codigo_valido = codigo_valido
        self.recibido = None
        self.validaciones = []
        self.consumos = []
        self.ya_consumido = False
        self.beneficios = []

    def crear_para_publicacion(self, beneficio):
        if not self.pertenece:
            raise BeneficioNoEncontradoError(beneficio.objetivo.id)
        if any(item.activo and item.objetivo == beneficio.objetivo for item in self.beneficios):
            raise BeneficioActivoExistenteError()
        self.recibido = beneficio
        self.beneficios.append(beneficio)
        return beneficio

    def crear_para_producto(self, beneficio):
        if not self.pertenece:
            raise BeneficioNoEncontradoError(beneficio.objetivo.id)
        if any(item.activo and item.objetivo == beneficio.objetivo for item in self.beneficios):
            raise BeneficioActivoExistenteError()
        self.recibido = beneficio
        self.beneficios.append(beneficio)
        return beneficio

    def crear_para_comercio(self, beneficio):
        if not self.pertenece:
            raise BeneficioNoEncontradoError(beneficio.objetivo.id)
        self.recibido = beneficio
        self.beneficios.append(beneficio)
        return beneficio

    def listar_del_comercio(self, comercio_id):
        return tuple(self.beneficios)

    def obtener_detalle(self, beneficio_id):
        for beneficio in self.beneficios:
            if beneficio.id == beneficio_id:
                return beneficio
        raise BeneficioNoEncontradoError(beneficio_id)

    def editar_del_comercio(self, beneficio_id, comercio_id, beneficio):
        if not self.pertenece:
            raise BeneficioNoEncontradoError(beneficio_id)
        self.recibido = beneficio
        editado = replace(
            beneficio,
            serie_id=beneficio_id,
            numero_edicion=2,
        )
        self.beneficios = [editado]
        return editado

    def desactivar_del_comercio(self, beneficio_id, comercio_id):
        if not self.pertenece or not self.beneficios:
            raise BeneficioNoEncontradoError(beneficio_id)
        desactivado = replace(self.beneficios[0], activo=False)
        self.beneficios = [desactivado]
        return desactivado

    def _validacion(self, comercio_id, *, utilizado=False):
        instante = datetime(2026, 11, 23, 15, 0, tzinfo=timezone.utc)
        return ValidacionCodigo(
            codigo_id="codigo-1", beneficio_id="beneficio-1",
            comercio_id=comercio_id, titulo="20% OFF",
            emitido_en=instante, vence_en=datetime(2026, 11, 30, tzinfo=timezone.utc),
            utilizado_en=instante if utilizado else None,
        )

    def validar_codigo_comercio(self, codigo, comercio_id):
        self.validaciones.append((codigo, comercio_id))
        if not self.codigo_valido or self.ya_consumido:
            raise CodigoInvalidoError()
        return self._validacion(comercio_id)

    def consumir_codigo_comercio(self, codigo, comercio_id):
        self.consumos.append((codigo, comercio_id))
        if not self.codigo_valido or self.ya_consumido:
            raise CodigoInvalidoError()
        self.ya_consumido = True
        return self._validacion(comercio_id, utilizado=True)


def aplicacion(
    servicio,
    comercio="a1000000-0000-4000-8000-000000000001",
    *,
    codigos_habilitados=True,
):
    app = Flask(__name__)
    app.secret_key = "prueba"
    app.register_blueprint(crear_blueprint_administracion_beneficios(
        lambda: servicio, lambda: comercio, lambda: "csrf-seguro",
        codigos_habilitados=codigos_habilitados,
    ))
    return app


def test_validacion_y_consumo_de_codigos_estan_desactivados_por_defecto():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio, codigos_habilitados=False).test_client()

    for ruta in (
        "/panel/beneficios/codigos/validar",
        "/panel/beneficios/codigos/consumir",
    ):
        respuesta = cliente.post(ruta, json={"codigo": "HISTORICO"})
        assert respuesta.status_code == 410

    assert servicio.validaciones == []
    assert servicio.consumos == []


def test_ruta_exige_sesion_y_csrf():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio, comercio=None).test_client()
    assert cliente.post(f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos_validos()).status_code == 401
    cliente = aplicacion(servicio).test_client()
    assert cliente.post(f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos_validos()).status_code == 403


def test_ruta_guarda_solo_whatsapp_configurado():
    servicio = ServicioFalso()
    respuesta = aplicacion(servicio).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos_validos(),
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert respuesta.get_json()["beneficio"]["etiqueta"] == "20% OFF"
    assert respuesta.get_json()["mensaje"] == "Beneficio creado correctamente."
    assert [item.value for item in servicio.recibido.metodos] == ["whatsapp"]
    assert {item.value for item in servicio.recibido.modalidades} == {
        "delivery", "retiro", "presencial",
    }


def test_ruta_rechaza_segundo_beneficio_activo_con_conflicto():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio).test_client()
    ruta = f"/panel/publicaciones/{PUBLICACION}/beneficios"
    cabeceras = {"X-CSRF-Token": "csrf-seguro"}
    assert cliente.post(ruta, json=datos_validos(), headers=cabeceras).status_code == 201

    respuesta = cliente.post(ruta, json=datos_validos(), headers=cabeceras)

    assert respuesta.status_code == 409
    assert "ya tiene un beneficio activo" in respuesta.get_json()["mensaje"]


def test_ruta_gastronomica_asocia_el_beneficio_al_producto_correcto():
    servicio = ServicioFalso()
    respuesta = aplicacion(servicio).test_client().post(
        f"/panel/gastronomia/productos/{PRODUCTO_GASTRONOMICO}/beneficios",
        json=datos_validos(),
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    datos = respuesta.get_json()["beneficio"]
    assert respuesta.status_code == 201
    assert servicio.recibido.objetivo.tipo.value == "gastronomia_producto"
    assert servicio.recibido.objetivo.id == PRODUCTO_GASTRONOMICO
    assert datos["objetivo_tipo"] == "gastronomia_producto"
    assert datos["gastronomia_producto_id"] == PRODUCTO_GASTRONOMICO
    assert datos["publicacion_id"] is None
    assert respuesta.get_json()["mensaje"] == "Beneficio creado correctamente."


def test_oferta_gastronomica_externa_no_crea_producto_ni_habilita_carrito():
    comercio = "a1000000-0000-4000-8000-000000000001"
    servicio = ServicioFalso()
    app = Flask(__name__)
    app.register_blueprint(crear_blueprint_administracion_beneficios(
        lambda: servicio, lambda: comercio, lambda: "csrf-seguro",
        lambda comercio_id: comercio_id == comercio,
    ))
    datos = datos_validos()
    datos.update({
        "objetivo_tipo": "gastronomia_producto",
        "objetivo_id": PRODUCTO_GASTRONOMICO,
        "metodos": ["whatsapp", "carrito"],
        "oferta_externa": True,
        "oferta_imagen_url": "https://imagenes.example/oferta.jpg",
        "oferta_nombre": "Menú ejecutivo",
        "oferta_precio_original": "15000",
    })
    respuesta = app.test_client().post(
        "/panel/gastronomia/beneficios-externos", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert servicio.recibido.objetivo.tipo.value == "comercio"
    assert servicio.recibido.objetivo.id == comercio
    assert {item.value for item in servicio.recibido.metodos} == {"whatsapp"}
    assert respuesta.get_json()["beneficio"]["gastronomia_producto_id"] is None
    creado = respuesta.get_json()["beneficio"]
    datos["valor_descuento"] = "25"
    editada = app.test_client().put(
        f"/panel/beneficios/{creado['id']}", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert editada.status_code == 200
    assert editada.get_json()["beneficio"]["oferta_externa"] is True
    assert editada.get_json()["beneficio"]["metodos"] == ["whatsapp"]
    desactivada = app.test_client().post(
        f"/panel/beneficios/{editada.get_json()['beneficio']['id']}/desactivar",
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert desactivada.status_code == 200
    assert desactivada.get_json()["beneficio"]["activo"] is False


def test_oferta_externa_requiere_modalidad_habilitada_y_metadatos():
    comercio = "a1000000-0000-4000-8000-000000000001"
    servicio = ServicioFalso()
    app = Flask(__name__)
    app.register_blueprint(crear_blueprint_administracion_beneficios(
        lambda: servicio, lambda: comercio, lambda: "csrf-seguro",
        lambda _comercio_id: False,
    ))
    respuesta = app.test_client().post(
        "/panel/gastronomia/beneficios-externos", json=datos_validos(),
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 404


def test_detalle_promocion_es_opcional_y_admite_hasta_200_caracteres():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio).test_client()
    datos = datos_validos()
    datos["detalle_promocion"] = "  Promo exclusiva en salón  "
    respuesta = cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert respuesta.get_json()["beneficio"]["detalle_promocion"] == "Promo exclusiva en salón"
    assert servicio.recibido.detalle_promocion == "Promo exclusiva en salón"

    servicio = ServicioFalso()
    cliente = aplicacion(servicio).test_client()
    sin_detalle = datos_validos()
    sin_detalle["detalle_promocion"] = ""
    respuesta = cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=sin_detalle,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert respuesta.get_json()["beneficio"]["detalle_promocion"] is None

    demasiado_largo = datos_validos()
    demasiado_largo["detalle_promocion"] = "x" * 201
    respuesta = cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=demasiado_largo,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 400


def test_ruta_conserva_metodos_historicos_y_rechaza_publicacion_ajena():
    datos = datos_validos(); datos["metodos"] = ["whatsapp", "qr"]
    respuesta = aplicacion(ServicioFalso()).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert set(respuesta.get_json()["beneficio"]["metodos"]) == {"whatsapp", "qr"}
    respuesta = aplicacion(ServicioFalso(pertenece=False)).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos_validos(),
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 404


def test_ruta_exige_modalidad_y_expone_opciones_comerciales():
    datos = datos_validos()
    datos["modalidades"] = []
    respuesta = aplicacion(ServicioFalso()).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 400
    assert respuesta.get_json()["mensaje"] == "Revisá los datos del beneficio."

    datos = datos_validos()
    datos["modalidades"] = ["retiro"]
    datos["hasta_agotar_stock"] = True
    datos["mostrar_cuenta_regresiva"] = True
    respuesta = aplicacion(ServicioFalso()).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    guardado = respuesta.get_json()["beneficio"]
    assert respuesta.status_code == 201
    assert guardado["modalidades"] == ["retiro"]
    assert guardado["hasta_agotar_stock"] is True
    assert guardado["mostrar_cuenta_regresiva"] is True
    assert guardado["zona_horaria"] == "America/Argentina/Cordoba"


def test_blueprint_expone_solo_creacion_y_canje_administrativo():
    reglas = {regla.rule for regla in aplicacion(ServicioFalso()).url_map.iter_rules()}
    assert reglas == {
        "/static/<path:filename>",
        "/panel/publicaciones/<publicacion_id>/beneficios",
            "/panel/gastronomia/productos/<producto_id>/beneficios",
            "/panel/gastronomia/beneficios-externos",
        "/panel/beneficios",
        "/panel/beneficios/<beneficio_id>",
        "/panel/beneficios/<beneficio_id>/desactivar",
        "/panel/beneficios/codigos/validar",
        "/panel/beneficios/codigos/consumir",
    }


def test_lista_multiples_ofertas_propias_con_estado_y_edicion():
    servicio = ServicioFalso()
    primera = aplicacion(servicio).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios",
        json=datos_validos(), headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert primera.status_code == 201
    servicio.beneficios.append(replace(servicio.beneficios[0], id="beneficio-2"))
    respuesta = aplicacion(servicio).test_client().get("/panel/beneficios")
    datos = respuesta.get_json()["beneficios"]
    assert respuesta.status_code == 200
    assert len(datos) == 2
    assert datos[0]["activo"] is True
    assert datos[0]["dias_semana"] == list(range(7))


def test_edita_como_nueva_revision_y_desactiva_explicita():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio).test_client()
    creada = cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios",
        json=datos_validos(), headers={"X-CSRF-Token": "csrf-seguro"},
    ).get_json()["beneficio"]
    cambios = datos_validos()
    cambios.update({
        "publicacion_id": PUBLICACION,
        "valor_descuento": "25",
        "detalle_promocion": "No acumulable con otras promociones",
        "modalidades": ["delivery"],
        "hasta_agotar_stock": True,
        "mostrar_cuenta_regresiva": True,
    })
    editada = cliente.put(
        f"/panel/beneficios/{creada['id']}", json=cambios,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert editada.status_code == 200
    assert editada.get_json()["beneficio"]["numero_edicion"] == 2
    assert editada.get_json()["beneficio"]["detalle_promocion"] == "No acumulable con otras promociones"
    assert editada.get_json()["beneficio"]["modalidades"] == ["delivery"]
    assert editada.get_json()["beneficio"]["hasta_agotar_stock"] is True
    assert editada.get_json()["beneficio"]["mostrar_cuenta_regresiva"] is True
    assert {item.value for item in servicio.recibido.modalidades} == {"delivery"}
    assert servicio.recibido.hasta_agotar_stock is True
    assert servicio.recibido.mostrar_cuenta_regresiva is True
    assert editada.get_json()["mensaje"] == "Beneficio actualizado correctamente."
    desactivada = cliente.post(
        f"/panel/beneficios/{editada.get_json()['beneficio']['id']}/desactivar",
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert desactivada.status_code == 200
    assert desactivada.get_json()["beneficio"]["activo"] is False
    assert desactivada.get_json()["mensaje"] == "Beneficio eliminado correctamente."


def test_edicion_y_desactivacion_exigen_csrf_y_rechazan_otro_comercio():
    datos = datos_validos(); datos["publicacion_id"] = PUBLICACION
    assert aplicacion(ServicioFalso(), comercio=None).test_client().get(
        "/panel/beneficios"
    ).status_code == 401
    cliente = aplicacion(ServicioFalso()).test_client()
    assert cliente.put("/panel/beneficios/ajeno", json=datos).status_code == 403
    ajeno = aplicacion(ServicioFalso(pertenece=False)).test_client()
    assert ajeno.put(
        "/panel/beneficios/ajeno", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    ).status_code == 404
    assert ajeno.post(
        "/panel/beneficios/ajeno/desactivar",
        headers={"X-CSRF-Token": "csrf-seguro"},
    ).status_code == 404


def test_consultar_codigo_no_lo_consume_ni_registra_venta():
    servicio = ServicioFalso()
    respuesta = aplicacion(servicio).test_client().post(
        "/panel/beneficios/codigos/validar", json={"codigo": "CL-ABC-123"},
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 200
    assert respuesta.get_json()["cupon"]["estado"] == "disponible"
    assert servicio.validaciones == [("CL-ABC-123", "a1000000-0000-4000-8000-000000000001")]
    assert servicio.consumos == []
    assert "venta" not in respuesta.get_json()["mensaje"].lower()


def test_consumo_requiere_confirmacion_explicita_y_rechaza_repeticion():
    servicio = ServicioFalso()
    cliente = aplicacion(servicio).test_client()
    respuesta = cliente.post(
        "/panel/beneficios/codigos/consumir", json={"codigo": "CL-ABC-123"},
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 200
    assert respuesta.get_json()["cupon"]["estado"] == "utilizado"
    assert "no registra una venta" in respuesta.get_json()["mensaje"].lower()
    repetida = cliente.post(
        "/panel/beneficios/codigos/consumir", json={"codigo": "CL-ABC-123"},
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert repetida.status_code == 409


def test_canje_exige_sesion_y_csrf():
    assert aplicacion(ServicioFalso(), comercio=None).test_client().post(
        "/panel/beneficios/codigos/validar", json={"codigo": "CL-ABC-123"},
    ).status_code == 401
    cliente = aplicacion(ServicioFalso()).test_client()
    assert cliente.post(
        "/panel/beneficios/codigos/validar", json={"codigo": "CL-ABC-123"},
    ).status_code == 403
    assert cliente.post(
        "/panel/beneficios/codigos/consumir", json={"codigo": "CL-ABC-123"},
    ).status_code == 403


def test_codigo_invalido_vencido_usado_o_ajeno_no_se_consume():
    servicio = ServicioFalso(codigo_valido=False)
    respuesta = aplicacion(servicio).test_client().post(
        "/panel/beneficios/codigos/validar", json={"codigo": "AJENO"},
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 404
    mensaje = respuesta.get_json()["mensaje"].lower()
    assert all(texto in mensaje for texto in ("no existe", "venció", "utilizado", "no pertenece"))
    assert servicio.consumos == []


def test_panel_separa_validacion_de_confirmacion_de_consumo():
    panel = Path("templates/panel.html").read_text(encoding="utf-8")
    javascript = Path("static/beneficios/beneficios-20.js").read_text(encoding="utf-8")
    assert "Marcar como utilizado" in panel
    assert "Consultar este código no lo utiliza ni registra una venta" in panel
    assert '"/panel/beneficios/codigos/validar"' in javascript
    assert '"/panel/beneficios/codigos/consumir"' in javascript


def test_panel_administra_beneficios_del_objetivo_desde_el_modal():
    panel = Path("templates/panel.html").read_text(encoding="utf-8")
    javascript = Path("static/beneficios/beneficios-20.js").read_text(encoding="utf-8")
    inicio_modal = panel.index('id="beneficios-20-modal"')
    inicio_gestion = panel.index('id="beneficios-20-gestion"')
    assert inicio_gestion > inicio_modal
    assert "Beneficio actual:" in panel
    assert 'id="beneficios-20-eliminar">Eliminar beneficio' in panel
    assert 'id="beneficios-20-editar">Editar beneficio' in panel
    assert 'fetch("/panel/beneficios"' in javascript
    assert 'method: beneficioActual ? "PUT" : "POST"' in javascript
    assert '"/desactivar"' in javascript
    assert 'botonEditar.addEventListener("click"' in javascript
    assert 'botonEliminar.addEventListener("click"' in javascript
    assert "los códigos emitidos y su historial se conservarán" in javascript
    assert "activas.length > 1" in javascript
    assert "No se puede editar ni eliminar desde este modal" in javascript
    assert 'beneficioActivo.etiqueta + " · Activo"' in javascript
    assert "beneficioActivo && !modoEdicion" in javascript
    assert "cargarOferta(beneficioActivo, false)" in javascript
    assert "habilitarCampos(false)" in javascript
    assert "prepararCreacion();" in javascript
    assert "oferta.objetivo_id} · Edición" not in javascript
    assert "setTimeout(cerrar, 700)" not in javascript
    assert "if (enviando || gestionAmbigua || (beneficioActivo && !modoEdicion)) return;" in javascript
    assert "botonGuardar.disabled = true" in javascript


def test_panel_envia_y_precarga_modalidades_y_opciones_comerciales():
    panel = Path("templates/panel.html").read_text(encoding="utf-8")
    javascript = Path("static/beneficios/beneficios-20.js").read_text(encoding="utf-8")

    for modalidad in ("delivery", "retiro", "presencial"):
        assert f'name="modalidad" value="{modalidad}"' in panel
    for forma in ("efectivo", "transferencia", "debito", "credito"):
        assert f'name="forma-pago-beneficio" value="{forma}"' in panel
    assert 'id="beneficios-20-hasta-agotar-stock"' in panel
    assert 'id="beneficios-20-cuenta-regresiva"' in panel

    assert 'modal.querySelectorAll(\'input[name="modalidad"]:checked\')' in javascript
    assert "modalidades," in javascript
    assert "formas_pago: formasPago" in javascript
    assert 'hasta_agotar_stock: $("#beneficios-20-hasta-agotar-stock").checked' in javascript
    assert 'mostrar_cuenta_regresiva: $("#beneficios-20-cuenta-regresiva").checked' in javascript

    assert "item.checked = modalidades.includes(item.value)" in javascript
    assert "item.checked = formasPago.includes(item.value)" in javascript
    assert 'Boolean(oferta.hasta_agotar_stock)' in javascript
    assert 'Boolean(oferta.mostrar_cuenta_regresiva)' in javascript


def test_todos_los_dias_y_todo_el_dia_ignoran_valores_ocultos():
    servicio = ServicioFalso()
    datos = datos_validos()
    datos.update({"dias_semana": [3], "hora_desde": "18:00", "hora_hasta": "21:00"})
    respuesta = aplicacion(servicio).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert servicio.recibido.dias_semana == frozenset(range(7))
    assert servicio.recibido.hora_desde is None
    assert servicio.recibido.hora_hasta is None


def test_dias_especificos_y_franja_que_cruza_medianoche():
    servicio = ServicioFalso()
    datos = datos_validos()
    datos.update({
        "dias_modo": "especificos", "dias_semana": [3, 5],
        "horario_modo": "franja", "hora_desde": "22:00", "hora_hasta": "02:00",
    })
    respuesta = aplicacion(servicio).test_client().post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    )
    assert respuesta.status_code == 201
    assert servicio.recibido.dias_semana == frozenset({3, 5})
    assert servicio.recibido.hora_desde.isoformat() == "22:00:00"
    assert servicio.recibido.hora_hasta.isoformat() == "02:00:00"


def test_rechaza_dias_especificos_vacios_y_franja_incompleta():
    cliente = aplicacion(ServicioFalso()).test_client()
    datos = datos_validos()
    datos.update({"dias_modo": "especificos", "dias_semana": []})
    assert cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    ).status_code == 400
    datos = datos_validos()
    datos.update({"horario_modo": "franja", "hora_desde": "22:00", "hora_hasta": None})
    assert cliente.post(
        f"/panel/publicaciones/{PUBLICACION}/beneficios", json=datos,
        headers={"X-CSRF-Token": "csrf-seguro"},
    ).status_code == 400


def test_detalle_publico_integra_ofertas_generales_y_especificas():
    app = Path("app.py").read_text(encoding="utf-8")
    detalle = Path("templates/detalle.html").read_text(encoding="utf-8")
    modal = Path("templates/beneficios/_publico_modal.html").read_text(
        encoding="utf-8"
    )

    assert "TipoObjetivo.PUBLICACION" in app
    assert "TipoObjetivo.COMERCIO" in app
    assert "ofertas_por_id.setdefault" in app
    assert "ofertas_beneficios=ofertas_beneficios" in app
    assert "{% include 'beneficios/_publico_modal.html' %}" in detalle
    assert "{% for oferta in ofertas_beneficios %}" in modal
    assert "data-beneficios-selector" in modal
    assert "oferta.beneficio.detalle_promocion" in modal


def test_detalle_sin_ofertas_no_agrega_bloque_visual():
    detalle = Path("templates/detalle.html").read_text(encoding="utf-8")
    modal = Path("templates/beneficios/_publico_modal.html").read_text(
        encoding="utf-8"
    )

    assert "{% include 'beneficios/_publico_modal.html' %}" in detalle
    assert "{% if ofertas_beneficios %}" in modal
    assert "beneficios-20-publico" in modal
