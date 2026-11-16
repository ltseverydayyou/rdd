const CACHE_NAME = "rdd-ui-v7";
const UI_ASSETS = [
  "./",
  "./index.html",
  "./ui.css",
  "./js/rdd-motion.js?v=7",
  "./js/rdd.js?v=7",
  "./js/rdd-enhancements.js?v=7",
  "./js/jszip.min.js",
  "./favicon.svg",
  "./favicon.ico",
  "./manifest.webmanifest"
];

self.addEventListener("install", event => {
  event.waitUntil(caches.open(CACHE_NAME).then(cache =>
    cache.addAll(UI_ASSETS.map(url => new Request(url, {cache: "reload"})))
  ).then(() => self.skipWaiting()));
});

self.addEventListener("activate", event => {
  event.waitUntil(caches.keys().then(keys =>
    Promise.all(keys.filter(key => key.startsWith("rdd-ui-") && key !== CACHE_NAME).map(key => caches.delete(key)))
  ).then(() => self.clients.claim()));
});

self.addEventListener("fetch", event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin ||
      !url.pathname.startsWith(new URL(self.registration.scope).pathname)) return;

  event.respondWith((async () => {
    const cache = await caches.open(CACHE_NAME);
    try {
      const response = await fetch(request, {cache: "no-cache"});
      if (response.ok) {
        try { await cache.put(request, response.clone()); } catch (_) {}
        return response;
      }
      return (await cache.match(request)) || response;
    } catch (_) {
      const cached = await cache.match(request);
      if (cached) return cached;
      if (request.mode === "navigate") {
        const page = await cache.match("./index.html");
        if (page) return page;
      }
      return new Response("Offline", {status: 503, statusText: "Offline"});
    }
  })());
});
