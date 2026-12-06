/* 离线缓存。页面和 feed.json 先走网络（4 秒拿不到就用缓存），图片、文件等静态内容先用缓存。 */
const VERSION = "7325cdff39dc";
const CACHE = "aiw-" + VERSION;
const FILES = "aiw-files"; // _blob/ 下的图片和文件按编号命名、内容不变，跨版本保留
const FONTS = "aiw-fonts";
const CORE = ["./", "feed.json", "manifest.webmanifest", "fonts/mast.woff2", "icons/icon-192.png", "icons/apple-touch-icon.png"];
const scoped = (p) => new URL(p, self.registration.scope).href;
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE)).then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys()
  .then((ks) => Promise.all(ks.filter((k) => k.startsWith("aiw-") && ![CACHE, FILES, FONTS].includes(k)).map((k) => caches.delete(k))))
  .then(() => self.clients.claim())); });
function networkFirst(req, key) {
  const net = fetch(req, { cache: "no-cache" }).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(key, copy)); }
    return res; });
  net.catch(() => {});
  const timeout = new Promise((resolve) => setTimeout(resolve, 4000));
  const cached = () => caches.match(key, { cacheName: CACHE });
  return Promise.race([net, timeout.then(cached)]).then((res) => res || net).catch(() => cached().then((res) => res || Response.error()));
}
function cacheFirst(req, name) {
  return caches.match(req).then((hit) => hit || fetch(req).then((res) => {
    if (res.ok && res.status === 200) { const copy = res.clone(); caches.open(name).then((c) => c.put(req, copy)); } return res; }));
}
function staleWhileRevalidate(req) {
  return caches.open(FONTS).then((c) => c.match(req).then((hit) => {
    const net = fetch(req).then((res) => { if (res.ok || res.type === "opaque") c.put(req, res.clone()); return res; }).catch(() => hit);
    return hit || net; }));
}
self.addEventListener("fetch", (e) => {
  const req = e.request; if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.hostname === "fonts.googleapis.com" || url.hostname === "fonts.gstatic.com") { e.respondWith(staleWhileRevalidate(req)); return; }
  if (url.origin !== self.location.origin) return;
  if (req.headers.has("range")) return;
  const root = new URL(self.registration.scope).pathname;
  if (url.pathname === root || url.pathname === root + "index.html") e.respondWith(networkFirst(req, scoped("./")));
  else if (url.pathname === root + "feed.json") e.respondWith(networkFirst(req, scoped("feed.json")));
  else if (url.pathname.startsWith(root + "_blob/")) e.respondWith(cacheFirst(req, FILES));
  else if (req.mode !== "navigate") e.respondWith(cacheFirst(req, CACHE));
});
