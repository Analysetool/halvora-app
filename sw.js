// Speichert nur die Hülle, nie Kurse oder Auswertungen. Bei neuen Dateien die Nummer erhöhen.
// Die Hülle öffnet sofort aus dem Speicher. Neuere Dateien werden nebenbei geladen und gelten ab dem nächsten Öffnen.
const NAME = "halvora-2", FILES = ["./", "index.html", "logo.svg", "speicher.js", "manifest.webmanifest", "icon-192.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(NAME).then(c => c.addAll(FILES.map(f => new Request(f, {cache: "reload"}))))); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== NAME).map(n => caches.delete(n))))); self.clients.claim(); });
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  const fresh = fetch(e.request, {cache: "no-cache"}).then(r => { if (r.ok) { const c = r.clone(); return caches.open(NAME).then(x => x.put(e.request, c)).then(() => r); } return r; });
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(caches.open(NAME).then(c => c.match(e.request, {ignoreSearch: true})).then(old => old || fresh));
});
