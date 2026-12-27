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
