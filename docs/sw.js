const scope = self.registration.scope;
const scopeUrl = new URL(scope);
const prefix = "taxwise-static:" + scope + ":";
const cacheName = prefix + "v2";
const shell = new URL("./index.html", scopeUrl);
const paths = ["index.html", "style.css", "favicon.svg", "app.js", "engine.js",
  "rules.js", "security.js", "storage.js", "explanations.js"];
const urls = new Set(paths.map((path) => new URL(path, scope).href));

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(cacheName);
    await cache.addAll(Array.from(urls, (url) => new Request(url, { cache: "reload" })));
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    for (const key of await caches.keys()) {
      if (key.startsWith(prefix) && key !== cacheName) await caches.delete(key);
    }
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  if (event.request.method !== "GET") return;
  const url = new URL(event.request.url);
  const isShell = event.request.mode === "navigate" && url.origin === scopeUrl.origin &&
    (url.pathname === scopeUrl.pathname || url.pathname === shell.pathname);
  if (!isShell && !urls.has(url.href)) return;
  event.respondWith((async () => {
    const cache = await caches.open(cacheName);
    return (await cache.match(isShell ? shell.href : url.href)) ?? fetch(event.request);
  })());
});
