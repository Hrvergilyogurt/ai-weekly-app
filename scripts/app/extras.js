/* App 外壳：离线缓存（Service Worker）、全端「安装 App」常驻入口与双端（iOS/Android/微信）分步指南弹窗、新简报提示。 */
(function () {
  if ("serviceWorker" in navigator && (location.protocol === "https:" || location.hostname === "localhost")) {
    var reg = function () { navigator.serviceWorker.register("sw.js").catch(function () {}); };
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", function () { setTimeout(reg, 2000); });
    else setTimeout(reg, 2000);
  }

  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) {} }
  };

  var dock = null;
  function bar(cls, html, ms) {
    if (!dock) { dock = document.createElement("div"); dock.className = "aiw-dock"; document.body.appendChild(dock); }
    var el = document.createElement("div");
    el.className = "aiw-bar " + cls;
    el.setAttribute("role", "status");
    el.innerHTML = html;
    dock.appendChild(el);
    var close = function () { el.remove(); };
    var x = el.querySelector("[data-close]");
    if (x) x.addEventListener("click", close);
    if (ms) setTimeout(close, ms);
    return el;
  }

  document.addEventListener("aiw:newbrief", function (e) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(e.detail || "");
    var day = m ? +m[2] + " 月 " + +m[3] + " 日" : "今天";
    var el = bar("aiw-toast", '<span>' + day + '的每日简报已更新</span><button type="button" data-go>查看</button><button type="button" data-close aria-label="关闭">×</button>', 8000);
    el.querySelector("[data-go]").addEventListener("click", function () { location.hash = "#today"; el.remove(); });
  });

  window.addEventListener("offline", function () {
    bar("aiw-toast", "<span>已离线，显示的是上次同步的内容</span>", 4000);
  });

  var ua = navigator.userAgent || "";
  var standalone = (window.matchMedia && matchMedia("(display-mode: standalone)").matches) || navigator.standalone || /AIWeeklyAndroid\//i.test(ua);
  var isWeChat = /MicroMessenger/i.test(ua);
  var isIOS = /iPhone|iPad|iPod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  var isAndroid = /Android/i.test(ua);
  var mobile = (window.matchMedia && matchMedia("(pointer: coarse)").matches) || isIOS || isAndroid;
  var deferred = null;

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    var btn = document.querySelector("#aiw-modal-native-install");
    if (btn) btn.hidden = false;
  });

  /* ---------- 安装指南弹窗（苹果端 + 安卓端 + 微信说明） ---------- */
  var modal = null;
  function defaultTab() {
    if (isWeChat) return "wechat";
    if (isAndroid) return "android";
    return "ios";
  }

  function openInstallGuide(tab) {
    if (!modal) {
      modal = document.createElement("div");
      modal.className = "aiw-modal-bg";
      modal.setAttribute("role", "dialog");
      modal.setAttribute("aria-modal", "true");
      modal.setAttribute("aria-label", "安装 AI商业周刊 App");
      var appUrl = location.origin + location.pathname;
      modal.innerHTML =
        '<div class="aiw-modal">' +
          '<div class="aiw-modal-head">' +
            '<div><b>把「AI商业周刊」装到手机桌面</b><small>无需应用商店 · 全屏阅读 · 离线可看 · 每日自动更新</small></div>' +
            '<button type="button" class="aiw-modal-x" data-close aria-label="关闭">×</button>' +
          '</div>' +
          '<div class="aiw-modal-url">' +
            '<span>' + appUrl.replace(/</g, "&lt;") + '</span>' +
            '<button type="button" data-copy>复制网址</button>' +
          '</div>' +
          '<div class="aiw-native-wrap" id="aiw-modal-native-install"' + (deferred ? '' : ' hidden') + '>' +
            '<button type="button" class="aiw-native-btn" data-native-install>立即一键安装到桌面</button>' +
          '</div>' +
          '<div class="aiw-tabs" role="tablist">' +
            '<button type="button" role="tab" data-tab="ios">苹果 iOS</button>' +
            '<button type="button" role="tab" data-tab="android">安卓 Android</button>' +
            '<button type="button" role="tab" data-tab="wechat">微信内打开</button>' +
          '</div>' +
          '<div class="aiw-panel" data-panel="ios">' +
            '<ol>' +
              '<li>在 iPhone / iPad 上用系统自带的 <b>Safari 浏览器</b> 打开本页面（其他浏览器或微信内无法直接安装）。</li>' +
              '<li>点击底部工具栏正中间的 <b>「分享」按钮</b>（方框带向上箭头 <code>↑</code>；iPad 在右上角）。</li>' +
              '<li>在弹出菜单中向下滑，点击 <b>「添加到主屏幕」</b>。</li>' +
              '<li>点击右上角 <b>「添加」</b>，桌面即出现「AI商业周刊」图标，以后点开就是全屏 App。</li>' +
            '</ol>' +
            '<p class="aiw-tip">提示：安装后每次打开会自动同步最新简报与周刊，已看过的文章断网时也能继续读。</p>' +
          '</div>' +
          '<div class="aiw-panel" data-panel="android">' +
            '<div class="aiw-apk-box">' +
              '<a class="aiw-apk-btn" href="https://github.com/Hrvergilyogurt/ai-weekly-app/releases/latest/download/AIWeekly-latest.apk" target="_blank" rel="noopener">下载安卓独立客户端（APK · 离线可读）</a>' +
              '<p class="aiw-apk-sub">v1.0.1 · 内置简报 / 特别报道 / 当期正刊 / 读图课与原版 PDF 阅读器</p>' +
            '</div>' +
            '<ol>' +
              '<li>若不愿安装 APK，也可用 <b>Chrome</b>、<b>Edge</b> 或手机自带浏览器打开本页面添加桌面版（PWA）。</li>' +
              '<li>如果上方出现 <b>「立即一键安装到桌面」</b> 按钮，直接点击即可完成安装。</li>' +
              '<li>若未弹出，点击浏览器右上角或底部的 <b>「⋮ / 菜单」</b>，选择 <b>「安装应用」</b> 或 <b>「添加到主屏幕 / 添加到桌面」</b>，点确认即可。</li>' +
            '</ol>' +
            '<p class="aiw-tip">提示：部分国产安卓机型如未在桌面看到图标，请在系统设置 → 应用权限中开启该浏览器的「创建桌面快捷方式」权限。</p>' +
          '</div>' +
          '<div class="aiw-panel" data-panel="wechat">' +
            '<ol>' +
              '<li>微信内置浏览器不支持直接安装桌面 App。</li>' +
              '<li>点击微信页面右上角的 <b>「…」</b> 菜单。</li>' +
              '<li>选择 <b>「在默认浏览器打开」</b>（苹果会跳到 Safari，安卓会跳到 Chrome 或系统浏览器）。</li>' +
              '<li>跳转后再按对应系统（苹果 iOS / 安卓 Android）的步骤添加到主屏幕即可。</li>' +
            '</ol>' +
          '</div>' +
        '</div>';
      document.body.appendChild(modal);

      var close = function () { modal.classList.remove("open"); };
      modal.addEventListener("click", function (ev) { if (ev.target === modal) close(); });
      modal.querySelector("[data-close]").addEventListener("click", close);
      document.addEventListener("keydown", function (ev) { if (ev.key === "Escape" && modal.classList.contains("open")) close(); });

      var copyBtn = modal.querySelector("[data-copy]");
      copyBtn.addEventListener("click", function () {
        var done = function () { copyBtn.textContent = "已复制"; setTimeout(function () { copyBtn.textContent = "复制网址"; }, 1800); };
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(appUrl).then(done, done);
        } else {
          var ta = document.createElement("textarea");
          ta.value = appUrl; document.body.appendChild(ta); ta.select();
          try { document.execCommand("copy"); } catch (e) {}
          ta.remove(); done();
        }
      });

      var nativeBtn = modal.querySelector("[data-native-install]");
      nativeBtn.addEventListener("click", function () {
        if (!deferred) return;
        deferred.prompt();
        deferred.userChoice.finally(function () {
          deferred = null;
          modal.querySelector("#aiw-modal-native-install").hidden = true;
          close();
        });
      });

      modal.querySelectorAll("[data-tab]").forEach(function (b) {
        b.addEventListener("click", function () { selectTab(b.getAttribute("data-tab")); });
      });
    }

    function selectTab(name) {
      modal.querySelectorAll("[data-tab]").forEach(function (b) {
        var on = b.getAttribute("data-tab") === name;
        b.classList.toggle("active", on);
        b.setAttribute("aria-selected", on ? "true" : "false");
      });
      modal.querySelectorAll("[data-panel]").forEach(function (p) {
        p.hidden = p.getAttribute("data-panel") !== name;
      });
    }

    var nw = modal.querySelector("#aiw-modal-native-install");
    if (nw) nw.hidden = !deferred;
    selectTab(tab || defaultTab());
    modal.classList.add("open");
  }

  /* ---------- 常驻「安装 App」按钮（非独立 App 模式下全端可见） ---------- */
  function mountInstallButton() {
    if (standalone || document.querySelector(".aiw-fab-install")) return;
    var fab = document.createElement("button");
    fab.type = "button";
    fab.className = "aiw-fab-install";
    fab.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 20h14"/></svg><span>安装 App</span>';
    fab.addEventListener("click", function () { openInstallGuide(); });
    document.body.appendChild(fab);
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", mountInstallButton);
  else mountInstallButton();

  /* ---------- 手机端首次访问底部轻提示 ---------- */
  var dismissed = +(store.get("aiw-install-dismissed") || 0);
  if (standalone || !mobile || Date.now() - dismissed < 30 * 864e5) return;
  setTimeout(function () {
    var tip;
    if (isWeChat) tip = "点右上角「…」，选「在浏览器打开」，再添加到主屏幕。";
    else if (isIOS) tip = "用 Safari 点底部「分享」→「添加到主屏幕」，以后一点就开。";
    else if (deferred) tip = "安装到手机桌面，全屏阅读，离线也能看。";
    else tip = "在浏览器菜单里选「安装应用」或「添加到主屏幕」。";
    var el = bar(
      "aiw-install",
      '<b>把 AI商业周刊 装到手机桌面</b><span>' + tip + "</span>" +
      (deferred ? '<button type="button" data-install>一键安装</button>' : '<button type="button" data-guide>安装步骤</button>') +
      '<button type="button" data-close aria-label="关闭">×</button>'
    );
    el.querySelector("[data-close]").addEventListener("click", function () {
      store.set("aiw-install-dismissed", String(Date.now()));
    });
    var bInst = el.querySelector("[data-install]");
    if (bInst) bInst.addEventListener("click", function () {
      deferred.prompt();
      deferred.userChoice.finally(function () { el.remove(); deferred = null; });
    });
    var bGuide = el.querySelector("[data-guide]");
    if (bGuide) bGuide.addEventListener("click", function () {
      el.remove();
      openInstallGuide();
    });
  }, 2500);
})();

/* Enlarge both issue charts and daily graphics, including archived editions.
   Only reuse the displayed asset. Source strings are always treated as text. */
(function chartReader() {
  "use strict";
  if (!window.HTMLDialogElement || typeof HTMLDialogElement.prototype.showModal !== "function") return;
  const group = "figure.liv-chart,figure.fig,figure.ccard,.ch-box";
  const graphic = "img,.fig-box svg,.cbody svg[viewBox],.ch-box > svg[viewBox]";
  function make(tag, cls, str) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (str) n.textContent = str;
    return n;
  }
  function textOf(node, sel) {
    const hit = node && node.querySelector(sel);
    return hit ? hit.innerText.trim() : "";
  }
  function button(str, label, fn) {
    const b = make("button", "", str);
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.addEventListener("click", fn);
    return b;
  }
  function open(node, trigger) {
    const src = node.querySelector(graphic);
    if (!src || document.querySelector(".aiw-view[open]")) return;
    const owner = node.closest("figure, .tchart") || node;
    const title = textOf(owner,"figcaption h3,.fig-t,.liv-chart-t") ||
      textOf(node.closest(".tchart"),".tchart-t") || "图表详情";
    const note = textOf(owner,".liv-chart-n,.fig-n,.cfoot");
    const desc = (src.getAttribute("alt") || src.getAttribute("aria-label") || "").trim();
    const dlg = make("dialog","aiw-view"), bar = make("header","aiw-tools");
    dlg.setAttribute("aria-label",title);
    const pane = make("div","aiw-scroll"), frame = make("div","aiw-frame");
    pane.tabIndex = 0;
    pane.setAttribute("role","region");
    pane.setAttribute("aria-label","图表与来源，可用方向键滚动");
    const copy = src.cloneNode(true);
    if (src.tagName === "IMG") {
      copy.loading = "eager";
      copy.src = src.currentSrc || src.src;
    } else {
      // Retain styles that depend on the original chart's ancestry.
      const clones = copy.querySelectorAll("*");
      src.querySelectorAll("*").forEach(function(n,i) {
        const style = getComputedStyle(n);
        ["fill","stroke","stroke-width","font-family","font-size","font-weight","text-anchor"].forEach(function(k) {
          clones[i].style.setProperty(k,style.getPropertyValue(k));
        });
      });
    }
    frame.append(copy);
    pane.append(make("h2","",title),frame);
    if (note) pane.append(make("p","",note));
    if (desc && desc !== title && desc !== note) {
      const detail = make("details");
      detail.append(make("summary","","图表文字说明"),make("p","",desc));
      pane.append(detail);
    }
    const zooms = [100,125,150,200,250,300,400];
    let pos = 0;
    const pct = make("output");
    pct.setAttribute("aria-live","polite");
    function zoom(next) {
      const frac = (pane.scrollLeft + pane.clientWidth/2) / Math.max(1,frame.offsetWidth);
      pos = Math.max(0,Math.min(next,zooms.length-1));
      frame.style.width = zooms[pos] + "%";
      pct.textContent = zooms[pos] + "%";
      smaller.disabled = pos === 0;
      larger.disabled = pos === zooms.length-1;
      pane.scrollLeft = pos ? frac*frame.offsetWidth - pane.clientWidth/2 : 0;
    }
    const controls = make("div"), smaller = button("−","缩小图表",()=>zoom(pos-1));
    const larger = button("＋","放大图表",()=>zoom(pos+1));
    const exit = button("关闭","关闭并返回正文",()=>dlg.close());
    exit.dataset.exit = "";
    controls.append(smaller,pct,larger,button("适宽","恢复适合屏宽",()=>zoom(0)));
    bar.append(controls,exit);
    dlg.append(bar,pane);
    dlg.addEventListener("click",e=>{ if(e.target===dlg) dlg.close(); });
    dlg.addEventListener("keydown",function(e) {
      if (e.altKey || e.metaKey || e.ctrlKey) return;
      if (["+","=","-","0"].includes(e.key)) {
        e.preventDefault();
        zoom(e.key === "0" ? 0 : pos + (e.key === "-" ? -1 : 1));
      }
    });
    const close = ()=>dlg.close();
    window.addEventListener("hashchange",close);
    dlg.addEventListener("close",function() {
      window.removeEventListener("hashchange",close);
      dlg.remove();
      if(trigger.isConnected) trigger.focus({preventScroll:true});
    },{once:true});
    document.body.append(dlg);
    dlg.showModal();
    zoom(0);
    if (pane.clientWidth < 620) { zoom(3); pane.scrollLeft=0; }
    pane.focus({preventScroll:true});
  }
  function add(node) {
    if (node.closest(".aiw-view") || node.querySelector(".aiw-expand") ||
        node.matches(".ch-box") && node.closest("figure.ccard,figure.fig") ||
        !node.querySelector(graphic)) return;
    const trigger = button("放大查看","放大查看图表及来源",()=>open(node,trigger));
    trigger.className = "aiw-expand";
    trigger.setAttribute("aria-haspopup","dialog");
    node.append(trigger);
  }
  function start() {
    document.querySelectorAll(group).forEach(add);
    new MutationObserver(function(records) {
      records.forEach(r=>r.addedNodes.forEach(function(n) {
        if (n.nodeType !== 1 || n.closest(".aiw-view,.aiw-expand")) return;
        const owner = n.closest(group);
        if (owner) add(owner);
        n.querySelectorAll(group).forEach(add);
      }));
    }).observe(document.body,{childList:true,subtree:true});
    document.addEventListener("click",function(e) {
      const media = e.target.closest("img,svg");
      if (!media || e.target.closest("a,button,dialog")) return;
      const host = media.closest("figure.ccard,figure.fig,figure.liv-chart") || media.closest(".ch-box");
      if (host && host.querySelector(graphic) === media) {
        const b = host.querySelector(".aiw-expand");
        if (b) open(host,b);
      }
    });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded",start,{once:true});
  else start();
})();
