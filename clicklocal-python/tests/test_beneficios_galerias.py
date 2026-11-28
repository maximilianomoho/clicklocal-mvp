from pathlib import Path


RAIZ = Path(__file__).resolve().parents[1]


def leer(ruta):
    return (RAIZ / ruta).read_text(encoding="utf-8")


def test_galerias_reutilizan_distintivo_modal_y_endpoint_existentes():
    general = leer("templates/index.html")
    gastronomia = leer("templates/gastronomia/inicio.html")
    modal = leer("templates/beneficios/_publico_modal.html")
    for html in (general, gastronomia):
        assert "beneficios_20_etiqueta" in html
        assert "data-beneficios-galeria-indice" in html
        assert "_publico_modal.html" in html
    assert "/beneficios/{{ oferta.beneficio.id }}/codigo" in modal
    assert "beneficios/publico.js" in modal


def test_galerias_gastronomicas_muestran_fila_compartida_en_la_ubicacion_pedida():
    general = leer("templates/gastronomia/inicio.html")
    menu = leer("templates/gastronomia/menu.html")
    tarjeta = leer("templates/beneficios/_producto_gastronomico.html")

    assert general.index("Beneficios ClickLocal") < general.index("Lugares para comer y pedir")
    assert menu.index("Beneficios ClickLocal") < menu.index("Para arrancar fuerte")
    assert "{% if ofertas_beneficios_productos %}" in general
    assert "{% if ofertas_beneficios_galeria and not es_preview %}" in menu
    for html in (general, menu):
        assert "beneficios/_producto_gastronomico.html" in html
        assert "data-beneficios-gastro-anterior" in html
        assert "data-beneficios-gastro-siguiente" in html
        assert "_publico_modal.html" in html

    assert "oferta.producto.imagen_url" in tarjeta
    assert "oferta.comercio_nombre" in tarjeta
    assert "oferta.producto.nombre" in tarjeta
    assert "oferta.etiqueta" in tarjeta
    assert "data-beneficios-galeria-indice" in tarjeta


def test_rutas_consultan_solo_productos_gastronomicos_y_aislan_el_menu_por_comercio():
    rutas = leer("gastronomia/routes.py")
    assert "def _ofertas_productos_gastronomicos" in rutas
    assert "def _ofertas_comercios_gastronomicos" in rutas
    assert "TipoObjetivo.GASTRONOMIA_PRODUCTO" in rutas
    assert "TipoObjetivo.COMERCIO" in rutas
    assert 'and producto.get("disponible")' in rutas
    assert 'str(beneficio.comercio_id) != comercio_id' in rutas
    assert "ofertas_beneficios_productos + ofertas_beneficios_comercios" in rutas
    assert "comercio[\"beneficio_20_etiqueta\"]" in rutas
    assert "ofertas_beneficios_productos=ofertas_beneficios_productos" in rutas
    assert "ofertas_beneficios_galeria=ofertas_beneficios_galeria" in rutas
    assert "csrf_beneficios=csrf_beneficios" in rutas


def test_indices_de_productos_se_conservan_al_agregar_ofertas_de_comercios_al_modal():
    rutas = leer("gastronomia/routes.py")
    general = leer("templates/gastronomia/inicio.html")
    modal = leer("templates/beneficios/_publico_modal.html")

    assert '"indice_galeria": len(ofertas)' in rutas
    assert "indice_inicial=len(ofertas_beneficios_productos)" in rutas
    assert 'oferta["indice_galeria"] = indice_inicial + len(ofertas)' in rutas
    assert "{% for oferta in ofertas_beneficios_productos %}" in general
    assert "ofertas_beneficios=ofertas_beneficios_galeria" in general
    assert 'data-beneficio-indice="{{ loop.index0 }}"' in modal


def test_estilos_definen_tarjeta_apaisada_y_carril_horizontal():
    estilos = leer("static/beneficios/beneficios-20.css")
    assert ".beneficios-20-gastro__carril" in estilos
    assert "grid-auto-flow: column" in estilos
    assert "overflow-x: auto" in estilos
    assert ".beneficios-20-gastro-card" in estilos
    assert "grid-template-columns: 118px 1fr" in estilos


def test_gastronomia_no_mezcla_beneficio_con_precio_o_carrito():
    rutas = leer("gastronomia/routes.py")
    plantilla = leer("templates/gastronomia/inicio.html")
    assert 'producto["beneficio_20_etiqueta"]' not in rutas
    assert "precio_promocional" in rutas
    assert "promo.precio_anterior_mostrar" in plantilla
    assert "data-carrito" not in leer("templates/beneficios/_publico_modal.html")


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
