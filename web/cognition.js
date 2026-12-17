"use strict";
const $=k=>document.getElementById(k), pct=x=>x==null?"—":(x*100).toFixed(2)+"%";
const pp=x=>x==null?"—":(x*100).toFixed(2)+" pp", fixed=x=>x.toFixed(3);
const labels={flat:"沿用上期",trend:"延续趋势",drift:"历史中位数",numeric:"纯财务模型",guidance:"加入管理层指引",analyst:"加入主分析",debate:"加入独立反方",adaptive:"按历史误差学习"};
const tasks=["收入增长率","营业利润率变化","自由现金流变化 / 资产"];
let result,records,selected=0,generation=0;
function add(parent,tag,text){
  const el=document.createElement(tag);
  el.textContent=text;parent.append(el);return el;
}
function buttons(id,values,render){
  const box=$(id);box.replaceChildren();
  values.forEach((v,i)=>{
    const b=add(box,"button",v);
    b.onclick=()=>{for(const item of box.children)item.setAttribute("aria-pressed",String(b===item));render(i)};
  });
}
function table(id,headers,rows){
  const t=$(id);t.replaceChildren();
  const h=t.createTHead().insertRow();headers.forEach(v=>add(h,"th",v));
  const b=t.createTBody();
  for(const list of rows){
    const r=b.insertRow();
    list.forEach(x=>add(r,"td",x));
  }
}
function renderMetric(j){
  selected=j;
  const s=result.results,box=$("bars"),stats=$("numbers");
  box.replaceChildren();stats.replaceChildren();
  $("title").textContent=s.passed?"本轮通过历史检验":"尚未证明能持续胜过简单预测";
  const a=s.arms.adaptive.metrics[j],b=s.arms.numeric.metrics[j];
  for(const [k,v] of [["自适应组误差",pp(a.mae)],["纯财务组误差",pp(b.mae)],["可核对",s.resolved+" / "+s.n]]){
    add(add(stats,"span",k),"b",v);
  }
  $("description").textContent="平均绝对误差以百分点（pp）表示。自适应组的方向命中率为 "+pct(a.hit)+"，始终预测增长为 "+pct(a.up)+"。";
  add(box,"small",tasks[j]+"　 /　误差越低越好");
  const bars=["flat","numeric","analyst","debate","adaptive"];
  const limit=Math.max(...bars.map(k=>s.arms[k].metrics[j].mae));
  for(const k of bars){
    const m=s.arms[k].metrics[j];
    add(box,"span",labels[k]);add(box,"i","").style.width=m.mae/limit*100+"%";add(box,"b",pp(m.mae));
  }
  table("scores",["组别","综合误差 ↓","当前指标误差 ↓","方向命中","80% 区间覆盖","Brier 分数 ↓"],Object.entries(labels).map(([k,v])=>{
    const a=s.arms[k],m=a.metrics[j];return [v,fixed(a.year_loss),pp(m.mae),pct(m.hit),pct(m.coverage),fixed(m.brier)];
  }));
}
function year(i){
  const r=result.results.rounds[i],fold=result.folds[i];
  const choices=records.filter(x=>x.year===r.year);
  $("year").textContent=r.year+" 年披露　·　"+r.n+" 份已验证　·　训练样本 "+fold.fit.n+"　·　已知的历史盲评结果 "+fold.learning.n;
  const menu=$("issuer");menu.replaceChildren();
  for(const x of choices)add(menu,"option",x.filed+"　"+x.name).value=x.acc;
  menu.onchange=()=>detail(choices[menu.selectedIndex]);
  menu.onchange();
}
async function detail(x){
  const id=++generation;
  $("filing").href="https://www.sec.gov/Archives/edgar/data/"+x.cik+"/"+x.acc.replaceAll("-","")+"/"+x.acc+"-index.html";
  table("forecasts",["下一财年","纯财务","主分析","加入反方","自适应","80% 预测区间","上升概率","实际"],tasks.map((task,j)=>{
    const q=x.intervals.adaptive[j],fmt=j===0?pct:pp;
    return [task,...["numeric","analyst","debate","adaptive"].map(k=>fmt(x.points[k][j])),
      q?fmt(q.low)+" 至 "+fmt(q.high):"—",q?pct(q.probability):"—",fmt(x.actual?.[j])];
  }));
  $("views").replaceChildren();
  $("note").textContent=(x.reported?"实际披露日 "+x.reported:"后续财报缺失，不计入误差")+"。可用历史指引 "+x.history.n+" 条。两方使用同一模型、独立上下文。下方模型草稿可能有误，请对照原文。";
  let data=null;
  if(result.local){
    try{const res=await fetch("/api/cognition/"+x.acc);if(res.ok)data=(await res.json()).review}catch{}
  }
  if(id!==generation)return;
  for(const [k,label] of [["main","主分析"],["bear","独立反方"]]){
    const card=add($("views"),"article",""),p=x.opinions[k];
    add(card,"h3",label+" · "+(p.section==="body"?"正文":"Item "+p.section));
    add(card,"p",x.signals[k].map((z,j)=>["收入","利润率","现金流"][j]+(z>0?" ↑":" ↓")).join("　"));
    if(data){add(card,"p",data[k].note.replaceAll("**",""));add(card,"small",data[k].extract)}
    else add(card,"small","证据摘要 "+p.evidence.slice(0,16)+" · 完整证据仅在本地复算后提供");
    const memo=data?.[k].memo;
    if(memo)add(card,"p",memo.review?"跨年草稿（未计分）　"+memo.review:"跨年草稿未通过引用或日期检查，已隔离。");
  }
}
async function start(){
  [result,records]=await Promise.all(["","/cases"].map(async s=>{
    const r=await fetch("/api/cognition"+s);if(!r.ok)throw Error("snapshot");return r.json();
  }));
  const s=result.results;
  buttons("controls",tasks,renderMetric);
  $("controls").firstChild.click();
  buttons("rounds",s.rounds.map(r=>r.year),year);
  s.rounds.forEach((r,i)=>{
    const value=r.arms.adaptive.loss-r.arms.numeric.loss;
    add($("rounds").children[i],"b",(value>0?"+":"")+fixed(value)).className=value<=0?"pos":"neg";
  });
  $("rounds").lastChild.click();
  const g=result.guidance;
  for(const [k,v] of [["可比结果",g.counts.resolved],["缺少结果",g.counts.missing],["原范围内",g.in_range+" / "+g.bands],["宽松口径",g.near+" / "+g.counts.resolved]]){
    add(add($("plans"),"p",k+"　"),"b",v);
  }
  $("message").hidden=true;$("app").hidden=false;
}
start().catch(()=>{$("message").textContent="无法读取 V22 记录，请运行 python3 run.py cognition audit 核对。"});
