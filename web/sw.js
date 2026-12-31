// Shows the notices that arrive while the application is closed. It keeps nothing: the pages always come from the server.
self.addEventListener("install", () => self.skipWaiting());
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()));

self.addEventListener("push", (event) => {
  let notice = {};
  try { notice = event.data?.json() ?? {}; } catch { /* a browser wants a notice for each one that arrives, even so */ }
  event.waitUntil(self.registration.showNotification(notice.title ?? "GastroScheduler", {
    body: notice.body ?? "", lang: notice.lang, tag: notice.tag, renotify: Boolean(notice.tag), icon: "/assets/img/icon-192.png", data: { url: notice.url },
  }));
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  // Only pages of this same application
  const wanted = new URL(event.notification.data?.url ?? "/", self.location.origin);
  const url = wanted.origin === self.location.origin ? wanted.href : new URL(`/${wanted.hash}`, self.location.origin).href;
  event.waitUntil((async () => {
    const [open] = await self.clients.matchAll({ type: "window", includeUncontrolled: true });
    if (!open) return self.clients.openWindow(url);
    await open.focus();
    return open.navigate(url).catch(() => self.clients.openWindow(url));
  })());
});
