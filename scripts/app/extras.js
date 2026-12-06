/* App 外壳：离线缓存（Service Worker）、「添加到主屏幕」引导、新简报提示。 */
(function () {
  // 离线缓存：页面能看了以后再注册。不等「加载完成」，因为网络里某个请求挂着时它可能永远等不到
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
    var reg = function () { navigator.serviceWorker.register("sw.js").catch(function () {}); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(reg, 2000); });
    else setTimeout(reg, 2000);
  }
  var store = { get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} } };
  // 所有提示放在底部同一个容器里，多条时上下排开，不互相遮挡
  var dock = null;
  function bar(cls, html, ms) {
    if (!dock) { dock = document.createElement("div"); dock.className = "aiw-dock"; document.body.appendChild(dock); }
    var el = document.createElement("div"); el.className = "aiw-bar " + cls; el.setAttribute("role", "status"); el.innerHTML = html;
    dock.appendChild(el);
    var close = function () { el.remove(); }; var x = el.querySelector("[data-close]");
    if (x) x.addEventListener("click", close); if (ms) setTimeout(close, ms); return el;
  }
  document.addEventListener("aiw:newbrief", function (e) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(e.detail || ""); var day = m ? +m[2] + " 月 " + +m[3] + " 日" : "今天";
    var el = bar("aiw-toast", '<span>' + day + '的每日简报已更新</span><button type="button" data-go>查看</button><button type="button" data-close aria-label="关闭">×</button>', 8000);
    el.querySelector("[data-go]").addEventListener("click", function () { location.hash = "#today"; el.remove(); });
  });
  window.addEventListener("offline", function () { bar("aiw-toast", "<span>已离线，显示的是上次同步的内容</span>", 4000); });
  var standalone = (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone;
  var mobile = window.matchMedia && matchMedia("(pointer: coarse)").matches;
  var dismissed = +(store.get("aiw-install-dismissed") || 0);
  if (standalone || !mobile || Date.now() - dismissed < 30 * 864e5) return;
  var ua = navigator.userAgent, deferred = null;
  window.addEventListener("beforeinstallprompt", function (e) { e.preventDefault(); deferred = e; });
  setTimeout(function () {
    var tip;
    if (/MicroMessenger/i.test(ua)) tip = "点右上角「…」，选「在浏览器打开」，再添加到主屏幕，以后一点就开。";
    else if (/iPhone|iPad|iPod/i.test(ua)) tip = "点底部的「分享」按钮，选「添加到主屏幕」，以后一点就开，离线也能看。";
    else if (deferred) tip = "安装到手机桌面，以后一点就开，离线也能看。";
    else tip = "在浏览器菜单里选「添加到主屏幕」或「安装应用」，以后一点就开。";
    var el = bar("aiw-install", '<b>把 AI商业周刊 放到桌面</b><span>' + tip + "</span>" +
      (deferred ? '<button type="button" data-install>安装</button>' : "") + '<button type="button" data-close aria-label="关闭">×</button>');
    el.querySelector("[data-close]").addEventListener("click", function () { store.set("aiw-install-dismissed", String(Date.now())); });
    var b = el.querySelector("[data-install]");
    if (b) b.addEventListener("click", function () { deferred.prompt(); deferred.userChoice.finally(function () { el.remove(); deferred = null; }); });
  }, 2500);
})();
