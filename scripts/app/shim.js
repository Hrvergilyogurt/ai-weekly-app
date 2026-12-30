/* App 版数据层。
   页面通过 window.claude.use("db") 读数据、用 /_blob/<编号> 读图片和文件；这里提供静态只读数据层：
   - 数据：feed.json 是目录，列出每个集合对应的数据文件（文件名带内容指纹，内容不变文件名就不变）。
     只下载有变化的集合；专题、数据页这类大而少变的集合排在后面下载。
     上次的目录记在本机，网络慢或离线时先用上次的数据显示。
   - 文件：把 /_blob/<编号> 改写成 App 目录下的 _blob/<编号>.<扩展名>（window.__aiwBlobs 是编号到文件名的对照表）。
   所有步骤都不等页面「加载完成」：网络里某个请求一直挂着时，数据和离线缓存照样就位。 */
(function () {
  var INDEX = "feed.json";
  var LATER = { specials: 1, sitedata: 1 }; // 大而少变，首屏数据到齐后再下载
  var SAVED_KEY = "aiw-feed-index";
  var REFRESH_MS = 15 * 60 * 1000;
  var BASE = location.pathname.replace(/[^\/]*$/, "");
  var BLOBS = window.__aiwBlobs = window.__aiwBlobs || {};
  var T0 = Date.now();

  /* ---------- 文件地址改写 ---------- */
  var BLOB_RE = /^(?:https?:\/\/([^\/]+))?\/_blob\/([A-Za-z0-9_-]{4,120})([?#].*)?$/;
  function fix(u) {
    if (typeof u !== "string" || u.indexOf("/_blob/") < 0) return u;
    var m = BLOB_RE.exec(u);
    if (!m || (m[1] && m[1] !== location.host)) return u;
    var target = Object.prototype.hasOwnProperty.call(BLOBS, m[2]) ? BLOBS[m[2]] : m[2];
    if (target.indexOf("pdf/") === 0) return BASE + "pdf/" + encodeURIComponent(target.slice(4)) + (m[3] || "");
    return BASE + "_blob/" + target + (m[3] || "");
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

  /* ---------- 数据：目录 + 按集合的数据文件 ---------- */
  var store = { get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} } };
  var data = {}, loadedFile = {}, loading = {}, wanted = {}, failedCol = {};
  var index = null, indexFailed = false, lastFetch = 0, subs = [], waiters = [];

  function latestDay() { var d = ""; (data.briefs || []).forEach(function (x) { if (x.data && x.data.day > d) d = x.data.day; }); return d; }
  function have(name) { return Object.prototype.hasOwnProperty.call(data, name); }
  function settled(name) { return have(name) || failedCol[name] || (indexFailed && !index) || (index && !index.files[name]); }
  function wake() { waiters = waiters.filter(function (w) { if (!settled(w.name)) return true; w.done(); return false; }); }
  function whenHave(name) {
    want(name);
    return settled(name) ? Promise.resolve() : new Promise(function (r) { waiters.push({ name: name, done: r }); });
  }
  function snapshot(name, q) {
    var docs = (data[name] || []).slice();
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
  var kickTimer = null;
  function kicks() { if (kickTimer) return; kickTimer = setTimeout(function () { kickTimer = null; kick(); setTimeout(kick, 400); setTimeout(kick, 1500); }, 30); }
  function changed(name) { subs.forEach(function (s) { if (s.name === name) deliver(s); }); wake(); kicks(); }

  function loadCol(name) {
    var file = index && index.files[name];
    if (!file) return Promise.resolve();
    if (loadedFile[name] === file) {
      // 正文与目录分开下载。上次正文失败时，即使目录没变也要重新通知订阅方。
      if (name === "issues" && data.issues.some(function (d) {
        var x = d.data;
        return x.contentAsset && !(x.articles || []).length && !(window.__aiwFull || {})[x.contentAsset];
      })) changed(name);
      return Promise.resolve();
    }
    if (loading[name] && loading[name].file === file) return loading[name].p;
    var p = origFetch.call(window, file)
      .then(function (r) { if (!r.ok) throw new Error(file + " " + r.status); return r.json(); })
      .then(function (docs) {
        if (!index || index.files[name] !== file) return; // 期间目录又变了，用新的
        if (!Array.isArray(docs)) throw new Error("bad collection " + name);
        var before = name === "briefs" ? latestDay() : "";
        data[name] = docs; loadedFile[name] = file; delete failedCol[name];
        changed(name);
        if (name === "briefs" && before && latestDay() > before && Date.now() - T0 > 8000)
          document.dispatchEvent(new CustomEvent("aiw:newbrief", { detail: latestDay() }));
      })
      .catch(function () { if (!have(name)) { failedCol[name] = true; subs.forEach(function (s) { if (s.name === name) fail(s); }); wake(); } })
      .then(function () { if (loading[name] && loading[name].file === file) delete loading[name]; });
    loading[name] = { file: file, p: p };
    return p;
  }
  var laterTimer = null;
  function loadLater() { laterTimer = null; Object.keys(LATER).forEach(loadCol); }
  function want(name) { wanted[name] = 1; if (index && LATER[name]) loadCol(name); }
  function useIndex(ix) {
    // 离线时拿到的可能是更早的目录，不能用旧数据盖住新数据
    if (index && (ix.latest || "") < (index.latest || "")) return;
    // 先整体检查映射，再交付新目录。保留上一版映射，兼容还在阅读的旧文章。
    if (ix.blobs) {
      var ids = Object.keys(ix.blobs);
      if (!ids.every(function (id) {
        var file = ix.blobs[id];
        return /^[A-Za-z0-9_-]{4,120}$/.test(id) && id !== "__proto__" &&
          typeof file === "string" && /^(?:[A-Za-z0-9_-]+\.[a-zA-Z0-9]+|pdf\/[^/\\?#\x00-\x1f]+\.pdf)$/.test(file);
      })) throw new Error("bad attachment map");
      ids.forEach(function (id) { BLOBS[id] = ix.blobs[id]; });
    }
    // 同版本也重试未成功加载的集合，loadCol 会跳过已到齐的数据。
    index = ix; window.__aiwFeed = ix; store.set(SAVED_KEY, JSON.stringify(ix));
    var core = Object.keys(ix.files).filter(function (n) { return !LATER[n] || wanted[n] || have(n); });
    Promise.all(core.map(loadCol)).then(function () {
      if (!laterTimer) laterTimer = setTimeout(loadLater, document.readyState === "loading" ? 2500 : 1200);
    });
    wake();
  }
  function refresh() {
    lastFetch = Date.now();
    return origFetch.call(window, INDEX, { cache: "no-cache" })
      .then(function (r) { if (!r.ok) throw new Error("feed " + r.status); return r.json(); })
      .then(function (ix) { if (ix && ix.files) { indexFailed = false; useIndex(ix); } else throw new Error("bad feed"); })
      .catch(function () { if (index) return; indexFailed = true; subs.forEach(fail); wake(); });
  }
  // 开始：马上拉最新目录；1.5 秒内没拿到，就先用本机记着的上次目录（数据文件多半已在离线缓存里）
  var saved = null;
  try { saved = JSON.parse(store.get(SAVED_KEY) || "null"); } catch (e) {}
  var first = refresh();
  if (saved && saved.files) {
    var useSaved = function () { if (!index) try { useIndex(saved); } catch (e) { /* 损坏的本地目录 */ } };
    setTimeout(useSaved, 1500); first.then(function () { if (indexFailed) useSaved(); });
  }

  /* ---------- 只读数据库接口（和网站用的 claude.use("db") 一样） ---------- */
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
        else if (settled(name)) setTimeout(function () { fail(s); }, 0);
        return function () { var i = subs.indexOf(s); if (i >= 0) subs.splice(i, 1); };
      }
    };
  }
  function docRef(path) {
    var parts = path.split("/"), col = parts.slice(0, -1).join("/"), id = parts[parts.length - 1];
    function find() { var d = (data[col] || []).filter(function (x) { return x.id === id; })[0];
      return { id: id, exists: !!d, data: function () { return d ? d.data : undefined; } }; }
    return { id: id, get: function () { return whenHave(col).then(find); },
      onSnapshot: function (cb) { whenHave(col).then(function () { cb(find()); }); return function () {}; },
      set: readOnly, update: readOnly, delete: readOnly };
  }
  var db = { collection: function (n) { return query(n, {}); }, doc: docRef };
  window.claude = { use: function (name) { return Promise.resolve(name === "db" ? db : null); } };
  document.addEventListener("visibilitychange", function () {
    if (document.visibilityState === "visible" && Date.now() - lastFetch > 60 * 1000) refresh(); });
  window.addEventListener("online", refresh);
  setInterval(function () { if (document.visibilityState === "visible") refresh(); }, REFRESH_MS);
})();
