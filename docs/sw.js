/* 离线缓存。
   - 页面（./）和数据目录 feed.json：先走网络，4 秒拿不到就用缓存。
   - 数据文件 feed/、图片和文件 _blob/、字体 fonts/：文件名随内容变，先用缓存，跨版本保留。
   - 其余（图标、清单等）：先用缓存，随版本更新。 */
const VERSION = "e82a999f5ac7";
const CACHE = "aiw-" + VERSION;
const FILES = "aiw-files";
const CORE = ["./", "feed.json", "manifest.webmanifest", "fonts/mast.woff2", "icons/icon-192.png", "icons/apple-touch-icon.png"];
const ROOT = new URL(self.registration.scope).pathname;
const scoped = (p) => new URL(p, self.registration.scope).href;
const immutable = (path) => path.startsWith(ROOT + "feed/") || path.startsWith(ROOT + "_blob/") || path.startsWith(ROOT + "fonts/");

// 安装时把当前的数据文件也放进缓存，第一次打开后断网也能看
self.addEventListener("install", (e) => { e.waitUntil(caches.open(CACHE).then((c) => c.addAll(CORE))
  .then(() => caches.match(scoped("feed.json"), { cacheName: CACHE })).then((r) => r && r.json())
  .then((ix) => ix && caches.open(FILES).then((c) => Promise.all(Object.values(ix.files).map((f) =>
    c.match(scoped(f)).then((hit) => hit || c.add(scoped(f)).catch(() => {}))))))
  .then(() => self.skipWaiting())); });
self.addEventListener("activate", (e) => { e.waitUntil(caches.keys()
  .then((ks) => Promise.all(ks.filter((k) => k.startsWith("aiw-") && k !== CACHE && k !== FILES).map((k) => caches.delete(k))))
  .then(() => self.clients.claim())); });

// 拿到新的数据目录后，删掉缓存里已经不用的旧数据文件
function prune(ix) {
  const keep = new Set(Object.values(ix.files).map(scoped));
  return caches.open(FILES).then((c) => c.keys().then((reqs) => Promise.all(reqs
    .filter((r) => new URL(r.url).pathname.startsWith(ROOT + "feed/") && !keep.has(r.url)).map((r) => c.delete(r)))));
}
function networkFirst(req, key, after) {
  const net = fetch(req, { cache: "no-cache" }).then((res) => {
    if (res.ok) { const copy = res.clone(); caches.open(CACHE).then((c) => c.put(key, copy)); if (after) after(res.clone()); }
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
self.addEventListener("fetch", (e) => {
  const req = e.request; if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin || req.headers.has("range") || url.pathname.endsWith(".pdf")) return;
  const p = url.pathname;
  if (p === ROOT || p === ROOT + "index.html") e.respondWith(networkFirst(req, scoped("./")));
  else if (p === ROOT + "feed.json") e.respondWith(networkFirst(req, scoped("feed.json"),
    (res) => res.json().then((ix) => ix && ix.files && prune(ix)).catch(() => {})));
  else if (immutable(p)) e.respondWith(cacheFirst(req, FILES));
  else if (req.mode !== "navigate") e.respondWith(cacheFirst(req, CACHE));
});
