(function () {
  "use strict";

  const abrirModal = document.querySelector("[data-beneficios-modal-abrir]");
  const modal = document.querySelector("#beneficios-20-publico-modal");
  let focoAnterior = null;

  function cerrarModal() {
    if (!modal || modal.hidden) return;
    modal.hidden = true;
    document.body.classList.remove("beneficios-20-publico-modal-abierto");
    if (abrirModal) abrirModal.setAttribute("aria-expanded", "false");
    if (focoAnterior) focoAnterior.focus();
  }

  if (abrirModal && modal) {
    abrirModal.addEventListener("click", function () {
      focoAnterior = document.activeElement;
      modal.hidden = false;
      document.body.classList.add("beneficios-20-publico-modal-abierto");
      abrirModal.setAttribute("aria-expanded", "true");
      modal.querySelector(".beneficios-20-publico-modal__panel").focus();
    });
    modal.querySelectorAll("[data-beneficios-modal-cerrar]").forEach(function (boton) {
      boton.addEventListener("click", cerrarModal);
    });
    document.addEventListener("keydown", function (evento) {
      if (evento.key === "Escape" && !modal.hidden) cerrarModal();
    });
  }

  const selector = document.querySelector("[data-beneficios-selector]");
  const comercioVisible = modal && modal.querySelector("[data-beneficios-comercio]");
  const productoVisible = modal && modal.querySelector("[data-beneficios-producto]");
  function actualizarIdentidad(tarjeta) {
    if (!tarjeta) return;
    if (comercioVisible) comercioVisible.textContent = tarjeta.dataset.beneficioComercio || "ClickLocal";
    if (productoVisible) productoVisible.textContent = tarjeta.dataset.beneficioProducto || "";
  }
  if (selector && modal) {
    selector.addEventListener("change", function () {
      modal.querySelectorAll("[data-beneficio-indice]").forEach(function (tarjeta) {
        tarjeta.hidden = tarjeta.dataset.beneficioIndice !== selector.value;
      });
      actualizarIdentidad(modal.querySelector('[data-beneficio-indice="' + selector.value + '"]'));
    });
  }

  document.querySelectorAll("[data-beneficio]").forEach(function (tarjeta) {
    if (!tarjeta.hidden && !comercioVisible?.textContent) actualizarIdentidad(tarjeta);
    const estado = tarjeta.querySelector(".beneficios-20-publico__estado");
    const acciones = tarjeta.querySelectorAll("[data-beneficios-accion]");
    const presentar = tarjeta.querySelector("[data-beneficios-presentar]");

    const finaliza = new Date(tarjeta.dataset.vigenteHasta || "");
    const zona = tarjeta.dataset.zonaHoraria || "America/Argentina/Cordoba";
    const fechaFinal = Number.isNaN(finaliza.getTime()) ? "" : finaliza.toLocaleDateString(
      "es-AR", {day: "2-digit", month: "2-digit", year: "numeric", timeZone: zona}
    );
    const vigencia = tarjeta.querySelector("[data-beneficios-vigencia]");
    if (vigencia) {
      vigencia.textContent = fechaFinal ? "Finaliza el " + fechaFinal + "." : "";
    }
    const cuenta = tarjeta.querySelector("[data-beneficios-cuenta-regresiva]");
    if (cuenta) {
      let intervalo = null;
      const actualizarCuenta = function () {
        const restante = finaliza.getTime() - Date.now();
        if (!Number.isFinite(restante) || restante <= 0) {
          cuenta.textContent = "Oferta finalizada";
          acciones.forEach(function (accion) {
            accion.setAttribute("aria-disabled", "true");
            if (accion.tagName === "BUTTON") accion.disabled = true;
          });
          if (intervalo) window.clearInterval(intervalo);
          return;
        }
        const segundos = Math.floor(restante / 1000);
        const dias = Math.floor(segundos / 86400);
        const horas = Math.floor((segundos % 86400) / 3600);
        const minutos = Math.floor((segundos % 3600) / 60);
        const partes = [];
        if (dias > 0) partes.push(dias + (dias === 1 ? " día" : " días"));
        if (horas > 0) partes.push(horas + (horas === 1 ? " hora" : " horas"));
        if (dias === 0 && horas === 0) {
          partes.push(Math.max(minutos, 1) + (minutos === 1 ? " minuto" : " minutos"));
        }
        cuenta.textContent = "Quedan " + partes.join(" y ") + ".";
      };
      actualizarCuenta();
      intervalo = window.setInterval(actualizarCuenta, 30000);
    }

    acciones.forEach(function (accion) {
      accion.addEventListener("click", function (evento) {
        if (accion.getAttribute("aria-disabled") === "true") evento.preventDefault();
      });
    });
    if (presentar && estado) {
      presentar.addEventListener("click", function () {
        estado.textContent = "Mostrá esta oferta abierta en ClickLocal al personal del comercio.";
      });
    }
  });
}());
