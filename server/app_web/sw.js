// Birdwyn service worker: shows bird notifications and keeps the app
// shell available offline (the data itself always comes fresh from home).
const SHELL = "bb-shell-v10";

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(SHELL).then((c) => c.addAll(["/", "/icon-192.png"]).catch(() => {})));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(caches.keys().then((keys) =>
    Promise.all(keys.filter((k) => k !== SHELL).map((k) => caches.delete(k)))).then(() => self.clients.claim()));
});

self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin) return;
  if (u.pathname === "/") {  // app page: network first, cached copy when offline
    e.respondWith(fetch(e.request).then((r) => {
      if (r.ok) { const copy = r.clone(); caches.open(SHELL).then((c) => c.put("/", copy)); }
      return r;
    }).catch(() => caches.match("/")));
  }
});

self.addEventListener("push", (e) => {
  let d = {};
  try { d = e.data ? e.data.json() : {}; } catch (_) { d = { title: "Birdwyn", body: e.data && e.data.text() }; }
  const abs = (p) => (p ? new URL(p, location.origin).href : undefined);
  e.waitUntil(self.registration.showNotification(d.title || "Birdwyn", {
    body: d.body || "",
    icon: abs("/icon-192.png"),
    badge: abs("/badge.png"),
    image: abs(d.image),
    tag: d.tag || "bird",
    renotify: true,
    vibrate: [120, 60, 120],
    data: { url: d.url || "/" },
  }));
});

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  const url = new URL(e.notification.data && e.notification.data.url || "/", location.origin).href;
  e.waitUntil(self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((list) => {
    for (const c of list) {
      if (new URL(c.url).origin === location.origin) { c.navigate(url).catch(() => {}); return c.focus(); }
    }
    return self.clients.openWindow(url);
  }));
});
