/* global self, caches, fetch */
var CACHE = "almanaque-7a0-v21";
var PRECACHE = [
  "./consultar.html",
  "./explorer/styles.css?v=21",
  "./explorer/app.js?v=21",
  "./explorer/data.js?v=21",
  "./explorer/data/competicoes.js?v=21",
  "./explorer/manifest.webmanifest",
  "./favicon.ico"
];

function isJsRequest(request) {
  var url = request.url || "";
  return /\.js(\?|$)/.test(url);
}

function looksLikeHtml(text) {
  var start = String(text || "").trim().slice(0, 32).toLowerCase();
  return start.indexOf("<!doctype") === 0 || start.indexOf("<html") === 0 || start.indexOf("<") === 0;
}

function canCache(request, response) {
  if (!response || !response.ok) return false;
  var type = (response.headers.get("content-type") || "").toLowerCase();
  if (isJsRequest(request)) {
    if (type.indexOf("javascript") === -1 && type.indexOf("ecmascript") === -1 && type.indexOf("text/plain") === -1) {
      return false;
    }
  }
  if (type.indexOf("text/html") !== -1 && isJsRequest(request)) return false;
  return true;
}

self.addEventListener("install", function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      return cache.addAll(PRECACHE);
    }).then(function () {
      return self.skipWaiting();
    })
  );
});

self.addEventListener("activate", function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) {
        return caches.delete(k);
      }));
    }).then(function () {
      return self.clients.claim();
    })
  );
});

self.addEventListener("fetch", function (event) {
  if (event.request.method !== "GET") return;
  event.respondWith(
    fetch(event.request).then(function (res) {
      if (canCache(event.request, res)) {
        var copy = res.clone();
        if (isJsRequest(event.request)) {
          return copy.text().then(function (text) {
            if (!looksLikeHtml(text)) {
              caches.open(CACHE).then(function (cache) {
                cache.put(event.request, new Response(text, {
                  status: res.status,
                  statusText: res.statusText,
                  headers: res.headers
                }));
              });
            }
            return new Response(text, {
              status: res.status,
              statusText: res.statusText,
              headers: res.headers
            });
          });
        }
        caches.open(CACHE).then(function (cache) {
          cache.put(event.request, copy);
        });
      }
      return res;
    }).catch(function () {
      return caches.match(event.request).then(function (hit) {
        if (hit) return hit;
        return caches.match(event.request, { ignoreSearch: true }).then(function (plain) {
          if (plain) return plain;
          if (event.request.mode === "navigate") return caches.match("./consultar.html");
          return new Response("", { status: 504, statusText: "Offline" });
        });
      });
    })
  );
});
