self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("fetch", (event) => {
  event.respondWith(fetch(event.request));
});

self.addEventListener("push", (event) => {
  let payload = {};
  try {
    payload = event.data ? event.data.json() : {};
  } catch (error) {
    payload = { body: event.data ? event.data.text() : "" };
  }

  const title = payload.title || "ClickLocal";
  const options = {
    body: payload.body || "Tenés una nueva notificación.",
    icon: "/static/icons/icon-192.png",
    badge: "/static/icons/icon-192.png",
    data: { url: payload.url || "/admin" },
  };

  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetUrl = new URL(
    (event.notification.data && event.notification.data.url) || "/admin",
    self.location.origin
  ).href;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true })
      .then((clientes) => {
        const destinoAdmin = new URL(targetUrl).pathname.startsWith("/admin");
        const clienteObjetivo = clientes.find((cliente) => {
          const ruta = new URL(cliente.url).pathname;
          return new URL(cliente.url).origin === self.location.origin && (
            destinoAdmin ? ruta.startsWith("/admin") : (
              ruta.startsWith("/panel") || ruta.startsWith("/gastronomia/panel")
            )
          );
        });
        if (clienteObjetivo) {
          return clienteObjetivo.focus().then(() => clienteObjetivo.navigate(targetUrl));
        }
        return self.clients.openWindow(targetUrl);
      })
  );
});
