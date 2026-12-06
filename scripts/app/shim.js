/* App 版数据层。
   网站在 claude.ai 上通过 claude.use("db") 读数据库、用 /_blob/<编号> 读图片和文件。
   App 不在 claude.ai 里，这里提供同样接口的只读版本：
   - 数据：首屏用构建时写进页面的部分数据（window.__aiwFeedInit），随后在后台拉同目录的 feed.json 拿最新、最全的数据；
   - 文件：把 /_blob/<编号> 改写成 App 目录下的 _blob/<编号>.<扩展名>（window.__aiwBlobs 是编号到文件名的对照表）。
   网站页面代码基本不改。 */
(function () {
  var FEED = "feed.json";
  var REFRESH_MS = 15 * 60 * 1000;
  var BASE = location.pathname.replace(/[^\/]*$/, "");
  var BLOBS = window.__aiwBlobs || {};

  /* ---------- 文件地址改写 ---------- */
  var BLOB_RE = /^(?:https?:\/\/([^\/]+))?\/_blob\/([A-Za-z0-9_-]{4,120})([?#].*)?$/;
  function fix(u) {
    if (typeof u !== "string" || u.indexOf("/_blob/") < 0) return u;
    var m = BLOB_RE.exec(u);
    if (!m || (m[1] && m[1] !== location.host)) return u;
    return BASE + "_blob/" + (BLOBS[m[2]] || m[2]) + (m[3] || "");
  }
  window.__aiwFixUrl = fix;
  var origFetch = window.fetch;
  if (origFetch) window.fetch = function (input, init) {
    if (typeof input === "string") input = fix(input);
    else if (input && input.url && input.url.indexOf("/_blob/") >= 0) { var f = fix(input.url); if (f !== input.url) input = new Request(f, input); }
    return origFetch.call(this, input, init);
  };
  var URL_ATTRS = { src: 1, href: 1, data: 1, poster: 1, "xlink:href": 1 };
  var origSet = Element.prototype.setAttribute;
  Element.prototype.setAttribute = function (name, value) {
    if (URL_ATTRS[String(name).toLowerCase()]) value = fix(String(value));
    return origSet.call(this, name, value);
  };
  [["HTMLImageElement", "src"], ["HTMLAnchorElement", "href"], ["HTMLSourceElement", "src"], ["HTMLObjectElement", "data"],
   ["HTMLIFrameElement", "src"], ["HTMLEmbedElement", "src"], ["HTMLLinkElement", "href"]].forEach(function (p) {
    var C = window[p[0]], d = C && Object.getOwnPropertyDescriptor(C.prototype, p[1]);
    if (!d || !d.set) return;
    Object.defineProperty(C.prototype, p[1], { configurable: true, enumerable: d.enumerable, get: d.get,
      set: function (v) { d.set.call(this, fix(String(v))); } });
  });
  // 兜底：用 innerHTML 等方式直接插进页面的地址
  function scan(root) {
    if (!root.querySelectorAll) return;
    var list = root.querySelectorAll('[src*="/_blob/"],[href*="/_blob/"],[data*="/_blob/"]');
    for (var i = 0; i < list.length; i++) ["src", "href", "data"].forEach(function (a) {
      var v = list[i].getAttribute(a); if (v && v.indexOf("/_blob/") >= 0) { var f = fix(v); if (f !== v) origSet.call(list[i], a, f); } });
  }
  new MutationObserver(function (ms) { ms.forEach(function (m) { m.addedNodes.forEach(function (n) { if (n.nodeType === 1) { scan(n); if (n.parentNode) scan(n.parentNode); } }); }); })
    .observe(document.documentElement, { childList: true, subtree: true });

  /* ---------- 只读数据库 ---------- */
  // 页面里内置的只有首屏要用的几个集合；其余集合（专题、数据页等）等 feed.json 拉到再给
  var feed = window.__aiwFeedInit || null, failed = false, lastFetch = 0, subs = [], doneFirst;
  var firstLoad = new Promise(function (r) { doneFirst = r; });
  function have(name) { return !!feed && Object.prototype.hasOwnProperty.call(feed, name); }
  function whenHave(name) { return have(name) || failed ? Promise.resolve() : firstLoad; }
  function snapshot(name, q) {
    var docs = ((feed && feed[name]) || []).slice();
    if (q.order) { var f = q.order[0], dir = q.order[1] === "desc" ? -1 : 1;
      docs.sort(function (a, b) { var x = a.data[f], y = b.data[f]; return x < y ? -dir : x > y ? dir : 0; }); }
    if (q.limit) docs = docs.slice(0, q.limit);
    return { empty: !docs.length, size: docs.length,
      docs: docs.map(function (d) { return { id: d.id, exists: true, data: function () { return d.data; } }; }) };
  }
  function deliver(s) { if (have(s.name)) try { s.cb(snapshot(s.name, s.q)); } catch (e) {} }
  function fail(s) { if (!have(s.name) && s.err) try { s.err({ code: "unavailable" }); } catch (e) {} }
  // 网站的组件在挂载后才开始监听数据，数据来得早会被漏掉；这里在数据变化后再提醒几次，让页面重新读一遍
  function kick() { var s = window.__aiwStore; if (s && s.subs) s.subs.forEach(function (f) { try { f(); } catch (e) {} }); }
  function notify() { subs.forEach(deliver); [50, 400, 1500].forEach(function (t) { setTimeout(kick, t); }); }
  function latestDay(f) { var b = (f && f.briefs) || [], d = ""; b.forEach(function (x) { if (x.data && x.data.day > d) d = x.data.day; }); return d; }
  function refresh() {
    lastFetch = Date.now();
    return origFetch.call(window, FEED, { cache: "no-cache" })
      .then(function (r) { if (!r.ok) throw new Error("feed " + r.status); return r.json(); })
      .then(function (f) {
        var prev = feed;
        if (prev && prev.rev === f.rev) return;
        // 离线时 feed.json 可能来自更早的缓存，不能用旧数据盖住页面里更新的数据
        if (prev && latestDay(f) < latestDay(prev)) { f = Object.assign({}, f, prev); }
        feed = f; failed = false; window.__aiwFeed = f; notify();
        if (prev && latestDay(f) > latestDay(prev)) document.dispatchEvent(new CustomEvent("aiw:newbrief", { detail: latestDay(f) }));
      })
      .catch(function () { failed = true; subs.forEach(fail); })
      .then(function () { doneFirst(); });
  }
  function readOnly() { return Promise.reject({ code: "not_granted", message: "App 版只能阅读" }); }
  function query(name, q) {
    return {
      orderBy: function (f, d) { return query(name, Object.assign({}, q, { order: [f, d || "asc"] })); },
      limit: function (n) { return query(name, Object.assign({}, q, { limit: n })); },
      where: function () { return query(name, q); },
      get: function () { return whenHave(name).then(function () { return snapshot(name, q); }); },
      doc: function (id) { return docRef(name + "/" + id); },
      add: readOnly,
      onSnapshot: function (cb, err) {
        var s = { name: name, q: q, cb: cb, err: err }; subs.push(s);
        if (have(name)) deliver(s); // 有数据就立刻给，页面第一次渲染就有内容
        else if (failed) setTimeout(function () { fail(s); }, 0);
        return function () { var i = subs.indexOf(s); if (i >= 0) subs.splice(i, 1); };
      }
    };
  }
  function docRef(path) {
    var parts = path.split("/"), col = parts.slice(0, -1).join("/"), id = parts[parts.length - 1];
    function find() { var d = ((feed && feed[col]) || []).filter(function (x) { return x.id === id; })[0];
      return { id: id, exists: !!d, data: function () { return d ? d.data : undefined; } }; }
    return { id: id, get: function () { return whenHave(col).then(find); },
      onSnapshot: function (cb) { whenHave(col).then(function () { cb(find()); }); return function () {}; },
      set: readOnly, update: readOnly, delete: readOnly };
  }
  var db = { collection: function (n) { return query(n, {}); }, doc: docRef };
  var ready = feed ? Promise.resolve() : refresh();
  // 有内置数据时，等页面渲染完再拉完整的 feed.json
  if (feed) { var later = function () { setTimeout(refresh, 300); };
    if (document.readyState === "complete") later(); else window.addEventListener("load", later); }
  window.claude = { use: function (name) { return ready.then(function () { return name === "db" ? db : null; }); } };
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && Date.now() - lastFetch > 60 * 1000) refresh(); });
  window.addEventListener("online", refresh);
  setInterval(function () { if (document.visibilityState === "visible") refresh(); }, REFRESH_MS);
})();
