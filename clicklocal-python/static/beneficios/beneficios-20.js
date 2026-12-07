(() => {
  "use strict";
  const modal = document.getElementById("beneficios-20-modal");
  if (!modal) return;
  const modalExternos = document.getElementById("beneficios-20-externos-modal");
  const $ = (selector) => modal.querySelector(selector);
  const formulario = $("#beneficios-20-formulario");
  const tipo = $("#beneficios-20-tipo");
  const valor = $("#beneficios-20-valor");
  const campoValor = $("[data-campo-valor]");
  const etiqueta = $("#beneficios-20-etiqueta");
  const textoPromocion = $("#beneficios-20-texto-promocion");
  const inicio = $("#beneficios-20-inicio");
  const fin = $("#beneficios-20-fin");
  const inicioWrap = $("#beneficios-20-inicio-wrap");
  const diasPanel = $("#beneficios-20-dias");
  const horarioPanel = $("#beneficios-20-horario");
  const estado = $("#beneficios-20-estado");
  const botonGuardar = formulario.querySelector('button[type="submit"]');
  const gestion = document.getElementById("beneficios-20-gestion");
  const listaOfertas = document.getElementById("beneficios-20-lista");
  const botonEditar = document.getElementById("beneficios-20-editar");
  const botonEliminar = document.getElementById("beneficios-20-eliminar");
  const listaExternos = document.getElementById("beneficios-20-externos-lista");
  const tarjetasExternas = document.getElementById("beneficios-20-externos-tarjetas");
  const contadorExternos = document.getElementById("beneficios-20-externos-contador");
  const botonCrearExterno = document.getElementById("beneficios-20-externos-crear");
  const camposOfertaExterna = $("[data-oferta-externa-campos]");
  const fotoOferta = $("#beneficios-20-oferta-foto");
  const imagenOferta = $("#beneficios-20-oferta-imagen-url");
  const nombreOferta = $("#beneficios-20-oferta-nombre");
  const precioOferta = $("#beneficios-20-oferta-precio");
  let botonActual = null;
  let beneficioActual = null;
  let beneficioActivo = null;
  let gestionAmbigua = false;
  let modoEdicion = false;
  let ofertasCargadas = [];
  let enviando = false;
  let duracion = 7;
  let metodosHistoricos = ["whatsapp"];

  function objetivoDelBoton(boton) {
    if (!boton) return null;
    if (boton.dataset.ofertaExterna === "1" && boton.dataset.comercioId) {
      return {
        tipo: "comercio", id: boton.dataset.comercioId,
        rutaCreacion: "/panel/gastronomia/beneficios-externos",
        externa: true
      };
    }
    if (boton.dataset.gastronomiaProductoId) {
      return {
        tipo: "gastronomia_producto",
        id: boton.dataset.gastronomiaProductoId,
        rutaCreacion: "/panel/gastronomia/productos/" + encodeURIComponent(boton.dataset.gastronomiaProductoId) + "/beneficios"
      };
    }
    if (boton.dataset.publicacionId) {
      return {
        tipo: "publicacion",
        id: boton.dataset.publicacionId,
        rutaCreacion: "/panel/publicaciones/" + encodeURIComponent(boton.dataset.publicacionId) + "/beneficios"
      };
    }
    return null;
  }

  const iso = (fecha) => [fecha.getFullYear(), String(fecha.getMonth() + 1).padStart(2, "0"), String(fecha.getDate()).padStart(2, "0")].join("-");
  const visible = (fecha) => [String(fecha.getDate()).padStart(2, "0"), String(fecha.getMonth() + 1).padStart(2, "0"), fecha.getFullYear()].join("-");
  const leer = (texto) => {
    const partes = /^(\d{2})-(\d{2})-(\d{4})$/.exec(String(texto || "").trim());
    if (!partes) return null;
    const fecha = new Date(Number(partes[3]), Number(partes[2]) - 1, Number(partes[1]));
    return fecha.getFullYear() === Number(partes[3]) && fecha.getMonth() === Number(partes[2]) - 1 && fecha.getDate() === Number(partes[1]) ? fecha : null;
  };
  const visibleDesdeIso = (texto) => {
    const fecha = texto ? new Date(texto.slice(0, 10) + "T00:00:00") : null;
    return fecha && !Number.isNaN(fecha.getTime()) ? visible(fecha) : "";
  };
  const sumar = (fecha, dias) => { const copia = new Date(fecha); copia.setDate(copia.getDate() + dias); return copia; };
  const fechaInicioProgramadaConZona = (texto) => {
    const fecha = leer(texto);
    if (!fecha) return "";
    return iso(fecha) + "T00:00:00-03:00";
  };
  const fechaConZona = (texto) => {
    const fecha = leer(texto);
    if (!fecha) return "";
    // La fecha elegida es inclusiva; el dominio conserva un límite exclusivo.
    return iso(sumar(fecha, 1)) + "T00:00:00-03:00";
  };
  const inicioEsMedianocheArgentina = (texto) => {
    const fecha = new Date(String(texto || ""));
    if (Number.isNaN(fecha.getTime())) return false;
    const partes = new Intl.DateTimeFormat("en-CA", {
      timeZone: "America/Argentina/Cordoba",
      hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
    }).formatToParts(fecha);
    const valores = Object.fromEntries(partes.map((parte) => [parte.type, parte.value]));
    return valores.hour === "00" && valores.minute === "00" && valores.second === "00";
  };

  function sincronizarDias() {
    const todos = $('input[name="dias-modo"]:checked').value === "todos";
    diasPanel.hidden = todos;
    diasPanel.querySelectorAll("input").forEach((item) => {
      if (todos) item.checked = true;
      item.disabled = todos;
    });
  }

  function sincronizarHorario() {
    const todoElDia = $('input[name="horario-modo"]:checked').value === "todo";
    horarioPanel.hidden = todoElDia;
    horarioPanel.querySelectorAll("input").forEach((item) => { item.disabled = todoElDia; });
  }

  function actualizarPromocion() {
    const numero = Math.max(0, Number(valor.value) || 0);
    const textos = {
      porcentaje: numero + "% OFF", monto_fijo: "$" + numero.toLocaleString("es-AR") + " OFF",
      precio_especial: "$" + numero.toLocaleString("es-AR"), dos_por_uno: "2x1",
      tres_por_dos: "3x2", segunda_unidad_50: "2ª AL 50%"
    };
    campoValor.hidden = !["porcentaje", "monto_fijo", "precio_especial"].includes(tipo.value);
    $("#beneficios-20-unidad").textContent = tipo.value === "porcentaje" ? "%" : "$";
    valor.max = tipo.value === "porcentaje" ? "100" : "";
    textoPromocion.textContent = textos[tipo.value];
    etiqueta.textContent = textos[tipo.value];
    actualizarPrecioExterno();
  }

  function actualizarPrecioExterno() {
    const preview = $("[data-precio-externo-preview]");
    if (!preview || camposOfertaExterna.hidden) return;
    const original = Number(precioOferta.value);
    const descuento = Number(valor.value);
    const valido = tipo.value === "porcentaje" && original > 0 && descuento > 0;
    preview.hidden = !valido;
    if (!valido) return;
    $("[data-precio-externo-original]").textContent = original.toLocaleString("es-AR", {style:"currency", currency:"ARS"});
    $("[data-precio-externo-final]").textContent = (original * (100 - descuento) / 100).toLocaleString("es-AR", {style:"currency", currency:"ARS"});
  }

  function actualizarVigencia(recalcular = false) {
    const inmediato = $('input[name="inicio"]:checked').value === "inmediato";
    inicioWrap.hidden = inmediato;
    if (inmediato) inicio.value = visible(new Date());
    const desde = leer(inicio.value);
    if (!desde) return;
    if (recalcular || !fin.value) fin.value = visible(sumar(desde, duracion));
    const hasta = leer(fin.value);
    $("#beneficios-20-resumen-vigencia").textContent = hasta && hasta > desde
      ? "Finaliza el " + new Intl.DateTimeFormat("es-AR", { dateStyle: "long" }).format(hasta) + "."
      : "La finalización debe ser posterior al inicio.";
  }

  function prepararCreacion() {
    beneficioActual = null;
    modoEdicion = true;
    formulario.reset();
    duracion = 7;
    inicio.value = visible(new Date());
    fin.value = "";
    diasPanel.hidden = true;
    horarioPanel.hidden = true;
    metodosHistoricos = ["whatsapp"];
    sincronizarDias();
    sincronizarHorario();
    $("#beneficios-20-modal-titulo").textContent = "Configurar beneficio";
    botonGuardar.textContent = "Guardar beneficio";
    actualizarPromocion();
    actualizarVigencia(true);
    habilitarCampos(true);
  }

  function habilitarCampos(habilitados) {
    $(".beneficios-20-modal__contenido").querySelectorAll(
      "input, select, textarea, button"
    ).forEach((control) => { control.disabled = !habilitados; });
    $(".beneficios-20-modal__contenido").classList.toggle(
      "beneficios-20-modal__contenido--protegido",
      !habilitados
    );
  }

  function actualizarControlesGestion() {
    const hayUno = Boolean(beneficioActivo) && !gestionAmbigua;
    botonEditar.disabled = !hayUno || modoEdicion;
    botonEliminar.disabled = !hayUno;
    botonGuardar.disabled = gestionAmbigua || (hayUno && !modoEdicion);
  }

  function precioFinalExterno(oferta) {
    const original = Number(oferta.oferta_precio_original);
    const valorOferta = Number(oferta.valor_descuento);
    if (!(original > 0)) return "Precio a consultar";
    if (oferta.tipo_descuento === "porcentaje" && valorOferta >= 0) {
      return (original * (100 - valorOferta) / 100).toLocaleString("es-AR", {style:"currency", currency:"ARS"});
    }
    if (oferta.tipo_descuento === "monto_fijo" && valorOferta >= 0) {
      return Math.max(0, original - valorOferta).toLocaleString("es-AR", {style:"currency", currency:"ARS"});
    }
    if (oferta.tipo_descuento === "precio_especial" && valorOferta >= 0) {
      return valorOferta.toLocaleString("es-AR", {style:"currency", currency:"ARS"});
    }
    return "Consultar condiciones";
  }

  function renderizarExternos(ofertas) {
    if (!listaExternos || !tarjetasExternas) return;
    const externos = ofertas.filter((oferta) => oferta.oferta_externa && oferta.objetivo_tipo === "comercio");
    const activos = externos.filter((oferta) => oferta.activo);
    contadorExternos.textContent = `${activos.length}/6 publicados`;
    botonCrearExterno.disabled = activos.length >= 6;
    tarjetasExternas.replaceChildren();
    externos.forEach((oferta) => {
      const tarjeta = document.createElement("article");
      tarjeta.className = "beneficios-20-externa-card";
      const imagen = document.createElement("img");
      imagen.src = oferta.oferta_imagen_url || "/img/mate1.jpg";
      imagen.alt = oferta.oferta_nombre || "Oferta externa";
      const cuerpo = document.createElement("div");
      cuerpo.className = "beneficios-20-externa-card__cuerpo";
      const nombre = document.createElement("h4");
      nombre.textContent = oferta.oferta_nombre || oferta.titulo || "Oferta externa";
      const detalle = document.createElement("p");
      detalle.textContent = `${oferta.etiqueta || "Beneficio"} · ${Number(oferta.oferta_precio_original || 0).toLocaleString("es-AR", {style:"currency", currency:"ARS"})} → ${precioFinalExterno(oferta)}`;
      const estadoTarjeta = document.createElement("p");
      estadoTarjeta.className = "beneficios-20-externa-card__estado";
      estadoTarjeta.textContent = oferta.activo ? "Publicado" : "Pausado";
      const vigencia = document.createElement("p");
      vigencia.textContent = `Vigencia: ${new Date(oferta.vigente_hasta).toLocaleDateString("es-AR")}`;
      const acciones = document.createElement("div");
      acciones.className = "beneficios-20-externa-card__acciones";
      const editar = document.createElement("button");
      editar.type = "button"; editar.textContent = "Editar";
      editar.addEventListener("click", (evento) => {
        evento.stopPropagation();
        abrirConfiguracionExterna(oferta);
      });
      acciones.append(editar);
      if (oferta.activo) {
        const pausar = document.createElement("button");
        pausar.type = "button"; pausar.textContent = "Pausar";
        pausar.addEventListener("click", (evento) => {
          evento.stopPropagation();
          desactivarOferta(oferta);
        });
        acciones.append(pausar);
      }
      cuerpo.append(nombre, detalle, estadoTarjeta, vigencia, acciones);
      tarjeta.append(imagen, cuerpo);
      tarjeta.addEventListener("click", () => abrirConfiguracionExterna(oferta));
      tarjetasExternas.append(tarjeta);
    });
  }

  function abrirListaExternos(boton) {
    botonActual = boton;
    modal.hidden = true;
    modalExternos.hidden = false;
    document.body.classList.add("beneficios-20-modal-abierto");
    renderizarExternos(ofertasCargadas);
    modalExternos.querySelector(".beneficios-20-modal__cerrar").focus();
  }

  function abrirConfiguracionExterna(oferta = null) {
    modalExternos.hidden = true;
    modal.hidden = false;
    document.body.classList.add("beneficios-20-modal-abierto");
    if (oferta) {
      beneficioActual = oferta;
      camposOfertaExterna.hidden = false;
      cargarOferta(oferta, true);
    } else {
      prepararCreacion();
      camposOfertaExterna.hidden = false;
      botonGuardar.textContent = "Publicar oferta externa";
      listaOfertas.textContent = "Nuevo beneficio externo.";
      actualizarControlesGestion();
    }
    estado.textContent = "Configuración local aislada.";
    enviando = false;
    modal.querySelector(".beneficios-20-modal__cerrar").focus();
  }

  function volverAListaExternos() {
    modal.hidden = true;
    modalExternos.hidden = false;
    document.body.classList.add("beneficios-20-modal-abierto");
    renderizarExternos(ofertasCargadas);
    modalExternos.querySelector(".beneficios-20-modal__cerrar").focus();
  }

  function cerrarListaExternos() {
    modalExternos.hidden = true;
    document.body.classList.remove("beneficios-20-modal-abierto");
    if (botonActual) botonActual.focus();
  }

  function abrir(boton, conservarFormulario = false) {
    botonActual = boton;
    const externa = boton.dataset.ofertaExterna === "1";
    if (externa && !conservarFormulario) {
      abrirListaExternos(boton);
      return;
    }
    if (!conservarFormulario) prepararCreacion();
    $("#beneficios-20-producto").textContent = boton.dataset.producto || "Publicación";
    camposOfertaExterna.hidden = !externa;
    botonGuardar.textContent = externa ? "Publicar oferta externa" : "Guardar beneficio";
    actualizarPrecioExterno();
    mostrarBeneficioActual(ofertasCargadas);
    modal.hidden = false;
    document.body.classList.add("beneficios-20-modal-abierto");
    estado.textContent = "Configuración local aislada.";
    enviando = false;
    actualizarControlesGestion();
    $(".beneficios-20-modal__cerrar").focus();
  }
  function cerrar() {
    if (botonActual && botonActual.dataset.ofertaExterna === "1") {
      volverAListaExternos();
      return;
    }
    prepararCreacion();
    mostrarBeneficioActual(ofertasCargadas);
    modal.hidden = true;
    document.body.classList.remove("beneficios-20-modal-abierto");
    if (botonActual) botonActual.focus();
  }

  document.querySelectorAll(".beneficios-20-abrir-modal").forEach((boton) => boton.addEventListener("click", () => abrir(boton)));
  modal.querySelectorAll("[data-cerrar-modal]").forEach((boton) => boton.addEventListener("click", cerrar));
  modalExternos?.querySelectorAll("[data-cerrar-lista-externos]").forEach((boton) => boton.addEventListener("click", cerrarListaExternos));
  tipo.addEventListener("change", actualizarPromocion);
  valor.addEventListener("input", actualizarPromocion);
  precioOferta.addEventListener("input", actualizarPrecioExterno);
  fotoOferta.addEventListener("change", async () => {
    const archivo = fotoOferta.files && fotoOferta.files[0];
    if (!archivo) return;
    $("#beneficios-20-oferta-foto-estado").textContent = "Subiendo fotografía…";
    const cuerpo = new FormData(); cuerpo.append("foto", archivo);
    try {
      const respuesta = await fetch("/panel/subir-foto-publicacion", {method:"POST", credentials:"same-origin", body:cuerpo});
      const datos = await respuesta.json();
      if (!respuesta.ok || !datos.url) throw new Error(datos.error || "No se pudo subir.");
      imagenOferta.value = datos.url;
      $("#beneficios-20-oferta-foto-estado").textContent = "Fotografía lista.";
    } catch (error) {
      imagenOferta.value = "";
      $("#beneficios-20-oferta-foto-estado").textContent = error.message;
    }
  });
  modal.querySelectorAll('input[name="tema"]').forEach((radio) => radio.addEventListener("change", () => etiqueta.classList.toggle("oscura", radio.checked && radio.value === "oscura")));
  modal.querySelectorAll('input[name="inicio"]').forEach((radio) => radio.addEventListener("change", () => actualizarVigencia(true)));
  inicio.addEventListener("change", () => actualizarVigencia(true));
  fin.addEventListener("change", () => actualizarVigencia(false));
  modal.querySelectorAll("[data-dias]").forEach((boton) => boton.addEventListener("click", () => {
    duracion = Number(boton.dataset.dias);
    modal.querySelectorAll("[data-dias]").forEach((otro) => otro.classList.toggle("seleccionado", otro === boton));
    actualizarVigencia(true);
  }));
  modal.querySelectorAll('input[name="dias-modo"]').forEach((radio) => radio.addEventListener("change", sincronizarDias));
  modal.querySelectorAll('input[name="horario-modo"]').forEach((radio) => radio.addEventListener("change", sincronizarHorario));

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    if (enviando || gestionAmbigua || (beneficioActivo && !modoEdicion)) return;
    const objetivo = objetivoDelBoton(botonActual);
    if (!objetivo) {
      estado.textContent = "No se pudo identificar el producto."; return;
    }
    if (!inicio.value || !fin.value || leer(fin.value) <= leer(inicio.value)) {
      estado.textContent = "Revisá las fechas del beneficio."; return;
    }
    const conValor = ["porcentaje", "monto_fijo", "precio_especial"].includes(tipo.value);
    const diasModo = $('input[name="dias-modo"]:checked').value;
    const diasEspecificos = diasModo === "especificos";
    const dias = diasEspecificos
      ? Array.from(diasPanel.querySelectorAll('input:checked')).map((item) => Number(item.value))
      : [0, 1, 2, 3, 4, 5, 6];
    if (diasEspecificos && (!dias.length || dias.some((dia) => !Number.isInteger(dia) || dia < 0 || dia > 6))) {
      estado.textContent = "Seleccioná al menos un día válido."; return;
    }
    const horarioModo = $('input[name="horario-modo"]:checked').value;
    const franja = horarioModo === "franja";
    const horaDesde = $("#beneficios-20-hora-desde").value;
    const horaHasta = $("#beneficios-20-hora-hasta").value;
    if (franja && (!horaDesde || !horaHasta)) {
      estado.textContent = "Completá las horas Desde y Hasta."; return;
    }
    if (franja && horaDesde === horaHasta) {
      estado.textContent = "La franja horaria no puede abarcar cero horas."; return;
    }
    const modalidades = Array.from(
      modal.querySelectorAll('input[name="modalidad"]:checked')
    ).map((item) => item.value);
    if (!modalidades.length) {
      estado.textContent = "Seleccioná al menos una modalidad."; return;
    }
    const formasPago = Array.from(
      modal.querySelectorAll('input[name="forma-pago-beneficio"]:checked')
    ).map((item) => item.value);
    if (!formasPago.length) {
      estado.textContent = "Seleccioná al menos una forma de pago."; return;
    }
    const inicioInmediato = $('input[name="inicio"]:checked').value === "inmediato";
    const payload = {
      titulo: textoPromocion.textContent, tipo_descuento: tipo.value,
      detalle_promocion: $("#beneficios-20-detalle-promocion").value.trim() || null,
      valor_descuento: conValor ? valor.value : null,
      vigente_desde: inicioInmediato ? new Date().toISOString() : fechaInicioProgramadaConZona(inicio.value),
      vigente_hasta: fechaConZona(fin.value),
      dias_modo: diasModo, dias_semana: dias, horario_modo: horarioModo,
      hora_desde: franja ? horaDesde : null, hora_hasta: franja ? horaHasta : null,
      cupo_maximo: beneficioActual ? beneficioActual.cupo_maximo : null,
      maximo_unidades_codigo: beneficioActual ? beneficioActual.maximo_unidades_codigo : 1,
      mostrar_codigos_restantes: beneficioActual ? beneficioActual.mostrar_codigos_restantes : false,
      tema_etiqueta: $('input[name="tema"]:checked').value,
      metodos: metodosHistoricos,
      modalidades,
      formas_pago: formasPago,
      hasta_agotar_stock: $("#beneficios-20-hasta-agotar-stock").checked,
      mostrar_cuenta_regresiva: $("#beneficios-20-cuenta-regresiva").checked
    };
    if (objetivo.externa) {
      if (!imagenOferta.value || !nombreOferta.value.trim() || !(Number(precioOferta.value) > 0)) {
        estado.textContent = "Completá la fotografía, el nombre y el precio original.";
        return;
      }
      payload.oferta_externa = true;
      payload.oferta_imagen_url = imagenOferta.value;
      payload.oferta_nombre = nombreOferta.value.trim();
      payload.oferta_precio_original = precioOferta.value;
      payload.metodos = ["whatsapp"];
    }
    payload.objetivo_tipo = objetivo.tipo;
    payload.objetivo_id = objetivo.id;
    if (objetivo.tipo === "publicacion") payload.publicacion_id = objetivo.id;
    if (objetivo.tipo === "gastronomia_producto") payload.gastronomia_producto_id = objetivo.id;
    estado.textContent = "Guardando…";
    enviando = true;
    botonGuardar.disabled = true;
    try {
      const ruta = beneficioActual
        ? "/panel/beneficios/" + encodeURIComponent(beneficioActual.id)
        : objetivo.rutaCreacion;
      const respuesta = await fetch(ruta, {
        method: beneficioActual ? "PUT" : "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": modal.dataset.csrfToken },
        body: JSON.stringify(payload)
      });
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.mensaje || "No se pudo guardar.");
      const item = botonActual.closest(".panel-publicacion-item, .beneficios-20-demo-publicacion");
      let badge = item && item.querySelector("[data-beneficio-etiqueta]");
      if (!badge && item) { badge = document.createElement("span"); badge.className = "beneficios-20-etiqueta beneficios-20-etiqueta--activo"; badge.dataset.beneficioEtiqueta = ""; item.querySelector("h3, h2").after(badge); }
      if (badge) badge.textContent = datos.beneficio.etiqueta;
      const estabaEditando = Boolean(beneficioActual);
      beneficioActual = datos.beneficio;
      estado.textContent = datos.mensaje || (estabaEditando
        ? "Beneficio actualizado correctamente."
        : "Beneficio creado correctamente.");
      enviando = false;
      await cargarOfertas();
      if (objetivo.externa) volverAListaExternos();
    } catch (error) {
      estado.textContent = error.message || "No se pudo guardar.";
      enviando = false;
      botonGuardar.disabled = false;
    }
  });

  function seleccionarRadio(nombre, valor) {
    const radio = modal.querySelector(`input[name="${nombre}"][value="${valor}"]`);
    if (radio) radio.checked = true;
  }

  function cargarOferta(oferta, editable) {
    if (!botonActual || !oferta || !oferta.activo || gestionAmbigua) return;
    formulario.reset();
    beneficioActual = oferta;
    modoEdicion = editable;
    tipo.value = oferta.tipo_descuento;
    valor.value = oferta.valor_descuento === null ? "" : oferta.valor_descuento;
    $("#beneficios-20-detalle-promocion").value = oferta.detalle_promocion || "";
    inicio.value = visibleDesdeIso(oferta.vigente_desde);
    const finExclusivo = oferta.vigente_hasta
      ? new Date(oferta.vigente_hasta.slice(0, 10) + "T00:00:00")
      : null;
    if (finExclusivo && !Number.isNaN(finExclusivo.getTime())) finExclusivo.setDate(finExclusivo.getDate() - 1);
    fin.value = finExclusivo && !Number.isNaN(finExclusivo.getTime()) ? visible(finExclusivo) : "";
    const inicioProgramado = inicioEsMedianocheArgentina(oferta.vigente_desde);
    seleccionarRadio("inicio", inicioProgramado ? "programado" : "inmediato");
    const todos = oferta.dias_semana.length === 7;
    seleccionarRadio("dias-modo", todos ? "todos" : "especificos");
    diasPanel.hidden = todos;
    diasPanel.querySelectorAll("input").forEach((item) => {
      item.checked = oferta.dias_semana.includes(Number(item.value));
    });
    sincronizarDias();
    const franja = Boolean(oferta.hora_desde && oferta.hora_hasta);
    seleccionarRadio("horario-modo", franja ? "franja" : "todo");
    horarioPanel.hidden = !franja;
    $("#beneficios-20-hora-desde").value = oferta.hora_desde || "";
    $("#beneficios-20-hora-hasta").value = oferta.hora_hasta || "";
    sincronizarHorario();
    metodosHistoricos = Array.isArray(oferta.metodos) && oferta.metodos.length
      ? oferta.metodos.slice() : ["whatsapp"];
    const modalidades = Array.isArray(oferta.modalidades)
      ? oferta.modalidades : ["delivery", "retiro", "presencial"];
    modal.querySelectorAll('input[name="modalidad"]').forEach((item) => {
      item.checked = modalidades.includes(item.value);
    });
    const formasPago = Array.isArray(oferta.formas_pago)
      ? oferta.formas_pago : ["efectivo", "transferencia"];
    modal.querySelectorAll('input[name="forma-pago-beneficio"]').forEach((item) => {
      item.checked = formasPago.includes(item.value);
    });
    $("#beneficios-20-hasta-agotar-stock").checked = Boolean(oferta.hasta_agotar_stock);
    $("#beneficios-20-cuenta-regresiva").checked = Boolean(oferta.mostrar_cuenta_regresiva);
    if (oferta.oferta_externa) {
      camposOfertaExterna.hidden = false;
      imagenOferta.value = oferta.oferta_imagen_url || "";
      nombreOferta.value = oferta.oferta_nombre || "";
      precioOferta.value = oferta.oferta_precio_original || "";
      $("#beneficios-20-oferta-foto-estado").textContent = imagenOferta.value ? "Fotografía guardada." : "Elegí una fotografía.";
      actualizarPrecioExterno();
    }
    seleccionarRadio("tema", oferta.tema_etiqueta);
    $("#beneficios-20-modal-titulo").textContent = editable
      ? "Editar beneficio"
      : "Beneficio configurado";
    botonGuardar.textContent = "Guardar beneficio";
    actualizarPromocion();
    actualizarVigencia(false);
    habilitarCampos(editable);
    if (editable) estado.textContent = "Editando el beneficio activo.";
    actualizarControlesGestion();
  }

  function editarOferta(oferta) {
    cargarOferta(oferta, true);
  }

  async function desactivarOferta(oferta) {
    if (!oferta.activo || !window.confirm(
      "¿Eliminar este beneficio? Dejará de mostrarse públicamente, pero los códigos emitidos y su historial se conservarán."
    )) return;
    estado.textContent = "Eliminando beneficio…";
    try {
      const respuesta = await fetch(
        "/panel/beneficios/" + encodeURIComponent(oferta.id) + "/desactivar",
        {
          method: "POST", credentials: "same-origin",
          headers: { "X-CSRF-Token": gestion.dataset.csrfToken }
        }
      );
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.mensaje || "No se pudo desactivar.");
      estado.textContent = datos.mensaje || "Beneficio eliminado correctamente.";
      beneficioActual = null;
      beneficioActivo = null;
      prepararCreacion();
      await cargarOfertas();
      const objetivo = objetivoDelBoton(botonActual);
      const quedanActivos = ofertasCargadas.some((item) => item.activo
        && objetivo && item.objetivo_tipo === objetivo.tipo && item.objetivo_id === objetivo.id);
      if (!quedanActivos && botonActual) {
        const contenedor = botonActual.closest(".panel-publicacion-item, .beneficios-20-demo-publicacion");
        const distintivo = contenedor && contenedor.querySelector("[data-beneficio-etiqueta]");
        if (distintivo) distintivo.remove();
      }
    } catch (error) {
      estado.textContent = error.message || "No se pudo desactivar.";
    }
  }

  function mostrarBeneficioActual(ofertas) {
    const objetivo = objetivoDelBoton(botonActual);
    gestion.classList.remove("advertencia");
    gestionAmbigua = false;
    beneficioActivo = null;
    if (!objetivo) {
      listaOfertas.textContent = "Seleccioná un producto o publicación.";
      actualizarControlesGestion();
      return;
    }
    if (objetivo.externa) {
      listaOfertas.textContent = "Configuración de beneficio externo.";
      actualizarControlesGestion();
      return;
    }
    const activas = ofertas.filter((oferta) => oferta.activo
      && oferta.objetivo_tipo === objetivo.tipo && oferta.objetivo_id === objetivo.id);
    if (!activas.length) {
      prepararCreacion();
      listaOfertas.textContent = "No hay un beneficio configurado para este producto.";
      actualizarControlesGestion();
      return;
    }
    if (activas.length > 1) {
      gestionAmbigua = false;
      modoEdicion = false;
      beneficioActual = null;
      habilitarCampos(false);
      gestion.classList.remove("advertencia");
      listaOfertas.replaceChildren();
      const encabezado = document.createElement("span");
      encabezado.textContent = `${activas.length} beneficios activos. Seleccioná uno:`;
      // No se puede editar ni eliminar desde este modal sin seleccionar un beneficio concreto.
      listaOfertas.appendChild(encabezado);
      activas.forEach((oferta) => {
        const boton = document.createElement("button");
        boton.type = "button";
        boton.className = "beneficios-20-seleccionar-oferta";
        const modalidades = (oferta.modalidades || []).join(", ");
        const formas = (oferta.formas_pago || []).join(", ");
        const vence = oferta.vigente_hasta
          ? new Date(oferta.vigente_hasta).toLocaleDateString("es-AR")
          : "sin fecha";
        boton.textContent = `${oferta.etiqueta || oferta.titulo} · hasta ${vence} · ${modalidades} · ${formas}`;
        boton.addEventListener("click", () => {
          beneficioActivo = oferta;
          gestionAmbigua = false;
          cargarOferta(oferta, false);
          actualizarControlesGestion();
        });
        listaOfertas.appendChild(boton);
      });
      actualizarControlesGestion();
      return;
    }
    beneficioActivo = activas[0];
    listaOfertas.textContent = beneficioActivo.etiqueta + " · Activo";
    cargarOferta(beneficioActivo, false);
  }

  function actualizarDistintivoPanel(ofertas) {
    const objetivo = objetivoDelBoton(botonActual);
    const item = botonActual && botonActual.closest(".panel-publicacion-item, .beneficios-20-demo-publicacion");
    if (!objetivo || !item || objetivo.externa) return;
    const activas = ofertas.filter((oferta) => oferta.activo
      && oferta.objetivo_tipo === objetivo.tipo && oferta.objetivo_id === objetivo.id);
    let distintivo = item.querySelector("[data-beneficio-etiqueta]");
    if (!activas.length) {
      distintivo?.remove();
      return;
    }
    if (!distintivo) {
      distintivo = document.createElement("span");
      distintivo.dataset.beneficioEtiqueta = "";
      item.querySelector("h3, h2")?.after(distintivo);
    }
    distintivo.className = "beneficios-20-etiqueta "
      + (activas.length > 1 ? "beneficios-20-etiqueta--multiple" : "beneficios-20-etiqueta--activo");
    distintivo.textContent = activas.length > 1
      ? `${activas.length} beneficios activos` : (activas[0].etiqueta || "Beneficio");
  }

  async function cargarOfertas() {
    if (!gestion) return;
    try {
      const respuesta = await fetch("/panel/beneficios", { credentials: "same-origin" });
      const datos = await respuesta.json();
      if (!respuesta.ok) throw new Error(datos.mensaje || "No se pudieron cargar las ofertas.");
      ofertasCargadas = datos.beneficios;
      actualizarDistintivoPanel(ofertasCargadas);
      if (modalExternos && !modalExternos.hidden) {
        renderizarExternos(ofertasCargadas);
      } else {
        mostrarBeneficioActual(ofertasCargadas);
      }
    } catch (error) {
      listaOfertas.textContent = error.message || "No se pudieron cargar las ofertas.";
    }
  }
  botonEditar.addEventListener("click", () => editarOferta(beneficioActivo));
  botonEliminar.addEventListener("click", () => desactivarOferta(beneficioActivo));
  botonCrearExterno?.addEventListener("click", () => {
    abrirConfiguracionExterna();
  });
  document.addEventListener("keydown", (evento) => {
    if (evento.key !== "Escape") return;
    if (modalExternos && !modalExternos.hidden) cerrarListaExternos();
    else if (!modal.hidden) cerrar();
  });
  inicio.value = visible(new Date()); actualizarPromocion(); actualizarVigencia(true); sincronizarDias(); sincronizarHorario();
  cargarOfertas();
})();

(() => {
  "use strict";
  const canje = document.getElementById("beneficios-20-canje");
  if (!canje) return;
  const formulario = document.getElementById("beneficios-20-canje-formulario");
  const codigo = document.getElementById("beneficios-20-codigo");
  const estado = document.getElementById("beneficios-20-canje-estado");
  const resultado = document.getElementById("beneficios-20-canje-resultado");
  const titulo = document.getElementById("beneficios-20-canje-titulo");
  const vencimiento = document.getElementById("beneficios-20-canje-vencimiento");
  const consumir = document.getElementById("beneficios-20-consumir");
  let codigoValidado = null;

  function reiniciarResultado() {
    codigoValidado = null;
    resultado.hidden = true;
    consumir.disabled = true;
  }

  async function solicitar(ruta, codigoCupon) {
    const respuesta = await fetch(ruta, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": canje.dataset.csrfToken
      },
      body: JSON.stringify({ codigo: codigoCupon })
    });
    const datos = await respuesta.json();
    if (!respuesta.ok) throw new Error(datos.mensaje || "No se pudo validar el código.");
    return datos;
  }

  codigo.addEventListener("input", () => {
    codigo.value = codigo.value.toUpperCase().replace(/\s+/g, "");
    reiniciarResultado();
    estado.textContent = "";
  });

  formulario.addEventListener("submit", async (evento) => {
    evento.preventDefault();
    reiniciarResultado();
    const valor = codigo.value.trim().toUpperCase();
    if (!valor) {
      estado.textContent = "Ingresá un código.";
      return;
    }
    estado.textContent = "Validando…";
    try {
      const datos = await solicitar("/panel/beneficios/codigos/validar", valor);
      codigoValidado = valor;
      titulo.textContent = datos.cupon.titulo;
      vencimiento.textContent = "Vence: " + new Intl.DateTimeFormat("es-AR", {
        dateStyle: "medium", timeStyle: "short"
      }).format(new Date(datos.cupon.vence_en));
      resultado.hidden = false;
      consumir.disabled = false;
      estado.textContent = datos.mensaje;
    } catch (error) {
      estado.textContent = error.message || "No se pudo validar el código.";
    }
  });

  consumir.addEventListener("click", async () => {
    if (!codigoValidado) return;
    consumir.disabled = true;
    estado.textContent = "Confirmando uso…";
    try {
      const datos = await solicitar(
        "/panel/beneficios/codigos/consumir",
        codigoValidado
      );
      estado.textContent = datos.mensaje;
      vencimiento.textContent = "Estado: utilizado.";
      codigo.disabled = true;
    } catch (error) {
      estado.textContent = error.message || "No se pudo marcar el cupón.";
    }
  });
})();
