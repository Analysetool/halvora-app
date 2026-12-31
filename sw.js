// Speichert nur die Hülle, nie Kurse oder Auswertungen. Bei neuen Dateien die Nummer erhöhen.
// Die Hülle öffnet sofort aus dem Speicher. Neuere Dateien werden nebenbei geladen und gelten ab dem nächsten Öffnen.
const NAME = "readthecycle-9", FILES = ["./", "index.html", "logo.svg", "logo-hell.svg", "speicher.js", "manifest.webmanifest", "icon-192.png"];
self.addEventListener("install", e => { e.waitUntil(caches.open(NAME).then(c => c.addAll(FILES.map(f => new Request(f, {cache: "reload"}))))); self.skipWaiting(); });
self.addEventListener("activate", e => { e.waitUntil(caches.keys().then(k => Promise.all(k.filter(n => n !== NAME).map(n => caches.delete(n))).then(() => k.some(n => n !== NAME))).then(async old => {
  await self.clients.claim();
  if (old) for (const c of await self.clients.matchAll({type: "window"})) c.navigate(c.url).catch(() => {});  // nach einem Update einmal neu laden, sonst bliebe die alte Fassung bis zum nächsten Öffnen
})); });
self.addEventListener("fetch", e => {
  if (e.request.method !== "GET" || new URL(e.request.url).origin !== location.origin) return;
  const key = e.request.url.split("?")[0];  // „?app“ und die Adresse ohne Zusatz sind dieselbe Seite, sonst käme immer die älteste Fassung
  const fresh = fetch(e.request, {cache: "no-cache"}).then(r => { if (r.ok) { const c = r.clone(); return caches.open(NAME).then(x => x.put(key, c)).then(() => r); } return r; });
  e.waitUntil(fresh.catch(() => {}));
  e.respondWith(caches.open(NAME).then(c => c.match(key)).then(old => old || fresh));
});
