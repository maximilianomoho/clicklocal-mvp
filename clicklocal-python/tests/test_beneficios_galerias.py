import ast
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, render_template

from beneficios.types import ModalidadBeneficio


RAIZ = Path(__file__).resolve().parents[1]


def leer(ruta):
    return (RAIZ / ruta).read_text(encoding="utf-8")


def cargar_marcador_productos():
    arbol = ast.parse(leer("gastronomia/routes.py"))
    funcion = next(
        nodo for nodo in arbol.body
        if isinstance(nodo, ast.FunctionDef)
        and nodo.name == "_marcar_beneficios_productos"
    )
    espacio = {}
    exec(compile(ast.Module(body=[funcion], type_ignores=[]), "<marcador>", "exec"), espacio)
    return espacio["_marcar_beneficios_productos"]


def test_galerias_reutilizan_distintivo_modal_y_solicitud_directa():
    general = leer("templates/index.html")
    gastronomia = leer("templates/gastronomia/inicio.html")
    modal = leer("templates/beneficios/_publico_modal.html")
    for html in (general, gastronomia):
        assert "beneficios_20_etiqueta" in html
        assert "data-beneficios-galeria-indice" in html
        assert "_publico_modal.html" in html
    assert "/beneficios/{{ oferta.beneficio.id }}/solicitar-whatsapp" in modal
    assert "beneficios/publico.js" in modal


def test_galerias_gastronomicas_muestran_fila_compartida_en_la_ubicacion_pedida():
    general = leer("templates/gastronomia/inicio.html")
    menu = leer("templates/gastronomia/menu.html")
    tarjeta = leer("templates/beneficios/_carrusel.html")

    assert general.index("beneficios/_carrusel.html") < general.index("Lugares para comer y pedir")
    assert "ofertas_beneficios_carrusel=ofertas_beneficios_galeria" in general
    assert "beneficios/_carrusel.html" in general
    assert "beneficios/_carrusel.html" not in menu
    assert "beneficios-20-gastro--menu" not in menu
    assert "beneficios/_producto_gastronomico.html" not in menu
    for html in (general, menu): assert "_publico_modal.html" in html

    assert "oferta.imagen_url" in tarjeta
    assert "oferta.comercio_nombre" in tarjeta
    assert "oferta.producto_nombre" in tarjeta
    assert "oferta.etiqueta" in tarjeta
    assert "data-beneficios-galeria-indice" in tarjeta


def test_rutas_consultan_solo_productos_gastronomicos_y_aislan_el_menu_por_comercio():
    rutas = leer("gastronomia/routes.py")
    assert "def _ofertas_productos_gastronomicos" in rutas
    assert "def _ofertas_comercios_gastronomicos" in rutas
    assert "TipoObjetivo.GASTRONOMIA_PRODUCTO" in rutas
    assert "TipoObjetivo.COMERCIO" in rutas
    assert 'and producto.get("activo")' in rutas
    assert 'and producto.get("disponible")' in rutas
    assert '"ahorro_mostrar": _formatear_precio(' in rutas
    assert 'str(beneficio.comercio_id) != comercio_id' in rutas
    assert "ofertas_beneficios_productos + ofertas_beneficios_comercios" in rutas
    assert "comercio[\"beneficio_20_etiqueta\"]" in rutas
    assert "ofertas_beneficios_productos=ofertas_beneficios_productos" in rutas
    assert "ofertas_beneficios_galeria=ofertas_beneficios_galeria" in rutas
    assert "csrf_beneficios=csrf_beneficios" in rutas


def test_beneficios_de_productos_internos_alimentan_la_etiqueta_del_comercio():
    rutas = leer("gastronomia/routes.py")
    tramo = rutas.split("por_comercio = {}", 1)[1].split(
        "conflictos = set()", 1
    )[0]
    assert 'ofertas_beneficios_productos' in tramo
    assert 'producto.get("comercio_id")' in tramo
    assert "setdefault(comercio_id, oferta)" in tramo


def test_indices_de_productos_se_conservan_al_agregar_ofertas_de_comercios_al_modal():
    rutas = leer("gastronomia/routes.py")
    general = leer("templates/gastronomia/inicio.html")
    modal = leer("templates/beneficios/_publico_modal.html")

    assert '"indice_galeria": len(ofertas)' in rutas
    assert "indice_inicial=len(ofertas_beneficios_productos)" in rutas
    assert 'oferta["indice_galeria"] = indice_inicial + len(ofertas)' in rutas
    assert "ofertas_beneficios_carrusel=ofertas_beneficios_galeria" in general
    assert "{% for oferta in ofertas_carrusel %}" in leer("templates/beneficios/_carrusel.html")
    assert "ofertas_beneficios=ofertas_beneficios_galeria" in general
    assert 'data-beneficio-indice="{{ loop.index0 }}"' in modal


def test_estilos_definen_tarjeta_apaisada_y_carril_horizontal():
    estilos = leer("static/beneficios/beneficios-20.css")
    assert ".beneficios-carrusel__carril" in estilos
    assert "grid-auto-flow: column" in estilos
    assert "overflow-x: auto" in estilos
    assert ".beneficios-carrusel__tarjeta" in estilos
    assert "grid-template-columns:42% 58%" in estilos
    assert "height:174px" in estilos
    assert "-webkit-line-clamp: 2" in estilos
    assert ".beneficios-carrusel__comercio" in estilos


def test_carruseles_se_alinean_con_el_ancho_util_de_cada_galeria():
    general = leer("templates/index.html")
    gastronomia = leer("templates/gastronomia/inicio.html")
    estilos = leer("static/beneficios/beneficios-20.css")

    assert "beneficios-carrusel--general" in general
    assert "beneficios-carrusel--gastronomia" in gastronomia
    assert ".beneficios-carrusel--general { width:min(1200px,calc(100% - 40px)); }" in estilos
    assert ".beneficios-carrusel--gastronomia { width:min(var(--contenedor,1160px),calc(100% - 48px)); }" in estilos


def test_modal_publico_separa_navegacion_de_acciones_por_modalidad():
    modal = leer("templates/beneficios/_publico_modal.html")
    javascript = leer("static/beneficios/publico.js")

    assert "Cancelar" in modal
    assert "Ver comercio" in modal
    assert "Solicitar por WhatsApp" in modal
    assert "Mostrar oferta en el comercio" in modal
    assert 'href="{{ oferta.destino_comercio_url }}"' in modal
    assert "data-beneficios-modal-cerrar" in modal
    assert "data-vigente-hasta" in modal
    assert "data-zona-horaria" in modal
    assert "data-beneficios-cuenta-regresiva" in modal
    assert "<h3>Modalidades</h3>" in modal
    assert "<h3>Formas de pago</h3>" in modal
    assert "Hasta agotar stock" in modal
    assert "data-beneficios-vigencia" in modal
    assert "Cupo limitado" in modal
    assert "'delivery' in modalidades or 'retiro' in modalidades" in modal
    assert "'presencial' in modalidades" in modal
    assert "fetch(" not in javascript
    assert "/codigo" not in modal
    assert "window.setInterval(actualizarCuenta, 30000)" in javascript
    assert 'accion.setAttribute("aria-disabled", "true")' in javascript


def test_modal_renderiza_solo_acciones_compatibles_con_cada_modalidad():
    app = Flask(__name__, template_folder=str(RAIZ / "templates"))

    def renderizar(modalidades):
        beneficio = SimpleNamespace(
            id="beneficio-1",
            titulo="Oferta de prueba",
            detalle_promocion="Condiciones de prueba",
            modalidades=frozenset(modalidades),
            formas_pago=(
                SimpleNamespace(value="efectivo"),
                SimpleNamespace(value="transferencia"),
            ),
            vigente_hasta=datetime(2026, 12, 31, tzinfo=timezone.utc),
            zona_horaria="America/Argentina/Cordoba",
            hasta_agotar_stock=False,
            mostrar_cuenta_regresiva=True,
        )
        oferta = SimpleNamespace(
            beneficio=beneficio,
            etiqueta="20% OFF",
            condiciones=("Condición visible",),
            destino_comercio_url="/comercio/1",
        )
        with app.test_request_context():
            return render_template(
                "beneficios/_publico_modal.html",
                ofertas_beneficios=(oferta,),
                nombre_beneficios="Comercio de prueba",
            )

    delivery = renderizar({ModalidadBeneficio.DELIVERY})
    presencial = renderizar({ModalidadBeneficio.PRESENCIAL})

    assert "Solicitar por WhatsApp" in delivery
    assert "Mostrar oferta en el comercio" not in delivery
    assert "Solicitar por WhatsApp" not in presencial
    assert "Mostrar oferta en el comercio" in presencial


def test_modal_gastronomico_deriva_titulo_visible_y_conserva_fallback_general():
    rutas = leer("gastronomia/routes.py")
    modal = leer("templates/beneficios/_publico_modal.html")
    aplicacion = leer("app.py")

    assert 'nombre_producto = str(producto.get("nombre") or "").strip()' in rutas
    assert 'oferta["titulo_visible"]' in rutas
    assert 'f"{oferta[\'etiqueta\']} en {nombre_producto}"' in rutas
    assert modal.count(
        "oferta.titulo_visible | default(oferta.beneficio.titulo, true)"
    ) == 2
    assert "def _titulo_visible_beneficio_publico(beneficio):" in aplicacion
    assert "TipoObjetivo.GASTRONOMIA_PRODUCTO" in aplicacion
    assert '.table("gastronomia_productos")' in aplicacion
    assert '.eq("id", beneficio.objetivo.id)' in aplicacion
    assert '.eq("comercio_id", beneficio.comercio_id)' in aplicacion


def test_destinos_publicos_distinguen_gastronomia_y_perfil_comercial():
    rutas = leer("gastronomia/routes.py")
    aplicacion = leer("app.py")

    assert '"gastronomia.comercio_gastronomico"' in rutas
    assert '_anchor=f"producto-{producto[\'id\']}"' in rutas
    assert '"perfil_comercio"' in aplicacion
    assert '"destino_comercio_url"' in rutas
    assert '"destino_comercio_url"' in aplicacion


def test_menu_muestra_distintivos_y_no_elige_duplicados_vigentes():
    rutas = leer("gastronomia/routes.py")
    menu = leer("templates/gastronomia/menu.html")

    assert "def _marcar_beneficios_productos" in rutas
    assert "if len(candidatas) == 1" in rutas
    assert "elif len(candidatas) > 1" in rutas
    assert 'item["beneficio_20_conflicto"] = len(candidatas) > 1' in rutas
    assert "Conflicto de beneficios vigentes" in rutas
    assert menu.count("beneficios-20-menu-accion") == 2
    assert 'id="producto-{{ producto.id }}"' in menu
    assert 'data-beneficios-galeria-indice="{{ producto.beneficio_20_indice }}"' in menu


def test_marcador_asocia_unica_oferta_y_reporta_duplicadas_sin_elegir():
    marcar = cargar_marcador_productos()
    objetivo = SimpleNamespace(id="producto-1")
    beneficio = SimpleNamespace(objetivo=objetivo)
    unica = {"beneficio": beneficio, "etiqueta": "20%", "indice_galeria": 3}
    producto = {"id": "producto-1"}

    assert marcar([producto], [unica]) == ()
    assert producto["beneficio_20_etiqueta"] == "20%"
    assert producto["beneficio_20_indice"] == 3
    assert producto["beneficio_20_conflicto"] is False

    duplicada = {"beneficio": beneficio, "etiqueta": "2x1", "indice_galeria": 4}
    assert marcar([producto], [unica, duplicada]) == (("producto-1", 2),)
    assert producto["beneficio_20_etiqueta"] is None
    assert producto["beneficio_20_indice"] is None
    assert producto["beneficio_20_conflicto"] is True


def test_gastronomia_no_mezcla_beneficio_con_precio_o_carrito():
    rutas = leer("gastronomia/routes.py")
    plantilla = leer("templates/gastronomia/inicio.html")
    assert "precio_promocional" not in rutas.split(
        "def _marcar_beneficios_productos", 1
    )[1].split("def _ofertas_comercios_gastronomicos", 1)[0]
    assert "precio_promocional" in rutas
    assert "promo.precio_anterior_mostrar" in plantilla
    assert "data-carrito" not in leer("templates/beneficios/_publico_modal.html")


def test_ofertas_externas_exponen_ahorro_para_carrusel_y_modal():
    rutas = leer("gastronomia/routes.py")
    tramo = rutas.split("def _ofertas_comercios_gastronomicos", 1)[1].split(
        "def _limite_productos_gastronomia_alcanzado", 1
    )[0]
    assert "precio_original - calcular_precio_con_beneficio" in tramo
    assert '"ahorro_mostrar"' in tramo


def test_formulario_usa_fecha_visible_y_normaliza_controles():
    panel = leer("templates/panel.html")
    javascript = leer("static/beneficios/beneficios-20.js")
    estilos = leer("static/beneficios/beneficios-20.css")
    assert panel.count('placeholder="DD-MM-AAAA"') == 2
    assert "sincronizarDias" in javascript
    assert "sincronizarHorario" in javascript
    assert 'hora_desde: franja ? horaDesde : null' in javascript
    assert ".beneficios-20-dias[hidden]" in estilos


def test_arnes_expone_ambas_galerias_sin_importar_app():
    arnes = leer("tests/beneficios_preview_app.py")
    assert '"/preview/galeria"' in arnes
    assert '"/preview/gastronomia"' in arnes
    assert "import app" not in arnes


def test_panel_gastronomico_reutiliza_el_modal_y_no_altera_acciones_existentes():
    panel_base = leer("templates/panel.html")
    panel_gastronomia = leer("templates/gastronomia/panel.html")
    javascript = leer("static/beneficios/beneficios-20.js")
    rutas = leer("gastronomia/routes.py")

    assert 'id="beneficios-20-modal"' in panel_base
    assert 'data-gastronomia-producto-id="{{ producto.id }}"' in panel_gastronomia
    assert "Beneficio ClickLocal" in panel_gastronomia
    assert "Opciones y extras" in panel_gastronomia
    assert "Crear promoción" in panel_gastronomia
    assert "/panel/gastronomia/productos/" in javascript
    assert "csrf_beneficios=csrf_beneficios" in rutas


def test_detalle_reutiliza_modal_publico_con_nombre_del_comercio():
    detalle = leer("templates/detalle.html")

    assert "{% with nombre_beneficios=comercio.nombre_negocio %}" in detalle
    assert "{% include 'beneficios/_publico_modal.html' %}" in detalle
    assert "{% macro tarjeta_oferta(oferta, indice) %}" not in detalle
    assert detalle.count('id="beneficios-20-publico-modal"') == 0
