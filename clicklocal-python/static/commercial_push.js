(function () {
  "use strict";
  function base64ToBytes(value) {
    const padding = "=".repeat((4 - (value.length % 4)) % 4);
    const raw = atob((value + padding).replace(/-/g, "+").replace(/_/g, "/"));
    return Uint8Array.from(raw, (character) => character.charCodeAt(0));
  }
  document.addEventListener("DOMContentLoaded", () => {
    const panel = document.querySelector("[data-commercial-push]");
    if (!panel) return;
    const toggle = panel.querySelector("[data-commercial-push-toggle]");
    const status = panel.querySelector("[data-commercial-push-status]");
    const storageKey = "clicklocal-commercial-push-endpoint-" + panel.dataset.commerceId;
    const request = (url, body) => fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CSRFToken": panel.dataset.csrf },
      credentials: "same-origin", body: JSON.stringify(body || {}),
    });
    const setStatus = (message) => { status.textContent = message; };
    toggle.checked = Boolean(localStorage.getItem(storageKey));
    if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
      toggle.disabled = true;
      setStatus("Este navegador no permite notificaciones Web Push.");
      return;
    }
    toggle.addEventListener("change", async () => {
      toggle.disabled = true;
      try {
        const registration = await navigator.serviceWorker.register("/sw.js");
        if (!toggle.checked) {
          const subscription = await registration.pushManager.getSubscription();
          const endpoint = subscription ? subscription.endpoint : localStorage.getItem(storageKey);
          if (endpoint) await request(panel.dataset.unsubscribeUrl, { endpoint });
          // No cancelar la suscripción del navegador: puede estar registrada
          // también para las notificaciones administrativas.
          localStorage.removeItem(storageKey);
          setStatus("Notificaciones desactivadas.");
          return;
        }
        if (await Notification.requestPermission() !== "granted") throw new Error("permission");
        const subscription = await registration.pushManager.subscribe({
          userVisibleOnly: true,
          applicationServerKey: base64ToBytes(panel.dataset.publicKey),
        });
        const response = await request(panel.dataset.subscribeUrl, subscription.toJSON());
        if (!response.ok) throw new Error("subscribe");
        localStorage.setItem(storageKey, subscription.endpoint);
        setStatus("Notificaciones activadas en este dispositivo.");
      } catch (error) {
        toggle.checked = false;
        setStatus("No se pudo actualizar la suscripción.");
      } finally { toggle.disabled = false; }
    });
  });
}());
