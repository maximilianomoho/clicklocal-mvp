(() => {
  "use strict";

  const cuentaCompacta = (restante) => {
    if (!Number.isFinite(restante) || restante <= 0) return "Finalizó";
    const segundos = Math.floor(restante / 1000);
    const dias = Math.floor(segundos / 86400);
    const horas = Math.floor((segundos % 86400) / 3600);
    const minutos = Math.floor((segundos % 3600) / 60);
    const partes = [];
    if (dias) partes.push(`${dias}d`);
    if (horas) partes.push(`${horas}h`);
    if (!dias && !horas) partes.push(`${Math.max(minutos, 1)} min`);
    return `Quedan ${partes.join(" ")}`;
  };

  document.querySelectorAll(".beneficios-carrusel").forEach((carrusel) => {
    if (carrusel.dataset.iniciado) return;
    carrusel.dataset.iniciado = "1";
    const carril = carrusel.querySelector("[data-beneficios-carril]");
    const mover = (direccion) => carril.scrollBy({left: direccion * Math.max(280, carril.clientWidth * .8), behavior:"smooth"});
    carrusel.querySelector("[data-beneficios-anterior]")?.addEventListener("click", () => mover(-1));
    carrusel.querySelector("[data-beneficios-siguiente]")?.addEventListener("click", () => mover(1));
    carrusel.querySelectorAll("[data-vigente-hasta]").forEach((nodo) => {
      const cuenta = nodo.querySelector("[data-beneficios-cuenta-regresiva]");
      if (!cuenta) return;
      const actualizar = () => {
        cuenta.textContent = cuentaCompacta(new Date(nodo.dataset.vigenteHasta).getTime() - Date.now());
      };
      actualizar(); window.setInterval(actualizar, 60000);
    });
  });
})();
