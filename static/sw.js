self.addEventListener("install", (event) => {
  self.skipWaiting();
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("message", (event) => {
  const data = event.data || {};
  if (data.type === "SHOW_OS_NOTIFICATION") {
    const title = data.title || "Trạm Học Tập AI";
    const options = {
      body: data.body || "",
      icon: "/static/icons/icon.svg",
      badge: "/static/icons/icon.svg",
      tag: data.tag || "learn-hub-" + Date.now(),
      renotify: true,
      requireInteraction: data.urgent === true,
      data: { tab: data.link_tab || "dashboard" },
    };
    event.waitUntil(self.registration.showNotification(title, options));
  }
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const targetTab = (event.notification.data && event.notification.data.tab) || "dashboard";
  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if ("focus" in client) {
          client.postMessage({ type: "NAVIGATE_TAB", tab: targetTab });
          return client.focus();
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow("/#" + targetTab);
      }
    })
  );
});
