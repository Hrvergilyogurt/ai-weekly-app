(function(){
  "use strict";
  const filters=document.querySelector(".filters");
  if(filters){
    filters.hidden=false;
    filters.addEventListener("click",event=>{
      const b=event.target.closest("button");
      if(!b)return;
      for(const x of filters.querySelectorAll("button"))x.setAttribute("aria-pressed",String(x===b));
      let count=0;
      for(const row of document.querySelectorAll(".entry")){
        row.hidden=!!b.dataset.topic&&b.dataset.topic!==row.dataset.topic;
        if(!row.hidden)count++;
      }
      document.querySelector("#count").textContent=count+" 篇";
    });
  }
  const lab=document.querySelector(".lab");
  if(!lab)return;
  const q=cls=>lab.querySelector(cls);
  const inputs=Array.from(lab.querySelectorAll("input"));
  const num=(n,d=1)=>n.toFixed(d).replace(/\.0$/,"");
  function update(){
    const a=inputs.map(e=>{ e.closest("label").querySelector("output").textContent=e.value+e.dataset.unit;return Number(e.value);});
    if(lab.dataset.calc==="capacity"){
      const [wafer,memory,pack,yieldRate]=a;
      const resources=[wafer*6,memory,pack],limit=Math.min(...resources),units=limit*yieldRate/100;
      const names=["逻辑","存储","封装"],tied=[];
      lab.querySelectorAll(".meter").forEach((row,i)=>{
        const low=Math.abs(resources[i]-limit)<1e-8;
        row.classList.toggle("low",low);
        if(low)tied.push(names[i]);
        row.querySelector("i").style.width=(resources[i]*100/18)+"%";
        row.lastElementChild.textContent=num(resources[i]);
      });
      q(".big").textContent="每月合格 "+num(units,3)+" 万颗";
      q(".explain").textContent=tied.join("、")+"限制产量。每月最多配齐 "+num(limit)+" 万套，乘以 "+yieldRate+"% 的终测通过率。";
    }else{
      const [multiple,fee,carry,years]=a,invest=100-fee,gross=invest*multiple;
      const cut=Math.max(gross-invest,0)*carry/100,net=gross-cut;
      q(".big").textContent="收回 "+num(net,3)+" 万元";
      q(".explain").textContent="实投 "+num(invest)+" 万元，退出时值 "+num(gross,2)+" 万元，扣除 "+num(cut,3)+" 万元利润分成。累计回报 "+num(net-100,2)+"%，折合年化 "+num(100*(Math.pow(net/100,1/years)-1))+"%。";
    }
  }
  lab.addEventListener("input",update);
  q("button").addEventListener("click",()=>{inputs.forEach(e=>e.value=e.defaultValue);update()});
  update();lab.hidden=false;
})();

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
