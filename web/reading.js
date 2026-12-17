"use strict";
const $=id=>document.getElementById(id),put=(id,s)=>{$(id).textContent=s};
const pct=x=>x==null?"—":(x*100).toFixed(2)+"%",points=x=>(x*100).toFixed(2);
function add(parent,tag,text){
  const el=document.createElement(tag);
  el.textContent=text;
  parent.append(el);
  return el;
}
function button(parent,text,click){
  const item=add(parent,"button",text);
  item.onclick=()=>{for(const node of parent.children) node.setAttribute("aria-pressed",node===item);click()};
  return item;
}
function fact(id,label,value){
  const box=add($(id),"div","");
  add(box,"span",label);add(box,"b",value);
}
function head(id,cells){
  const t=$(id);t.replaceChildren();
  const header=t.insertRow();
  for(const s of cells)add(header,"th",s);
  return t;
}
const names={spy:"SPY",legacy:"V19 质量估值",text:"年报文本",change:"经营变化",peer:"同行比较",technology:"技术替代",challenge:"寻找反证",quarter:"季报更新",rotated:"错位对照",learned:"V21 完整研究"};
function show(d,h){
  const {stats,tests,passed}=d.metrics[h],t=tests.learned_legacy;
  put("window",d.start+" — "+d.end+"　/　"+h+" 个月");
  put("headline",passed?"通过本期检验":"尚无稳定超额收益证据");
  $("numbers").replaceChildren();$("barplot").replaceChildren();
  for(const [k,v] of [["相对 V19 · 百分点",points(t.gap)],["胜过 V19",t.wins+" / 10"],["相对 SPY · 百分点",points(tests.learned_spy.gap)]])add(add($("numbers"),"span",k),"b",v);
  const keys=["spy","legacy","rotated","learned"],top=Math.max(.001,...keys.map(k=>Math.abs(stats[k].net)));
  for(const k of keys){
    add($("barplot"),"span",names[k]);
    const bar=add($("barplot"),"i","");
    bar.style.width=100*Math.abs(stats[k].net)/top+"%";
    if(stats[k].net<0)bar.style.background="#ffb59e";
    add($("barplot"),"b",pct(stats[k].net));
  }
  const table=head("results",["组合","平均累计","最差一批","费用翻倍","延迟一天","退出全损"]);
  for(const [k,label] of Object.entries(names)){
    const row=table.insertRow();
    for(const s of [label,...["net","worst","stress","delay","loss"].map(v=>pct(stats[k][v]))])row.insertCell().textContent=s;
  }
  put("interval","相对 V19 的平均差值，分块重采样 95% 区间为 "+points(t.low)+" 至 "+points(t.high)+" 个百分点。");
  $("timeline").replaceChildren();
  for(const x of d.rounds.filter(r=>r.h===h)){
    const b=button($("timeline"),"第 "+x.round+" 轮",()=>put("round",x.first+" 至 "+x.last+" 起投　·　已有 "+x.n+" 个训练结果　·　V21 "+pct(x.learned)+"　/　V19 "+pct(x.legacy)+"　/　SPY "+pct(x.spy)));
    add(b,"b",points(x.learned-x.legacy));
    if(x.round===10)b.click();
  }
}
function sec(el,x,label){
  const a=add(el,"a",label+" ↗");
  a.href="https://www.sec.gov/Archives/edgar/data/"+x.cik+"/"+x.acc.replaceAll("-","")+"/"+x.acc+"-index.html";
}
function present(x){
  put("claim",x.claim);
  put("origin",x.signal+"　·　申报 "+x.filed+"　·　");
  sec($("origin"),x,"10-K");
  if(x.quarterly)sec($("origin"),{acc:x.quarterly,cik:x.cik},"　10-Q");
  for(const [id,label,k] of [["for","支持线索","source"],["against","相反线索","against"]]){
    const box=$(id),e=x[k];box.replaceChildren();
    add(box,"small",label);add(box,"h3",e?e.topic:"缺少直接文本");
    if(e)add(box,"p",e.quote||("章节 "+e.section+"　·　"+(e.conditional?"含条件用语":"需结合上下文核实")));
  }
  put("reason","推翻论点的条件为"+x.falsifier+"。");
  put("changes","与上年相比的文本变化分数 "+(x.prior?x.drift.toFixed(2):"无可比年报")+"　·　同行相对分数 "+(x.peers.length?x.peer_edge.toFixed(2):"无同行")+"　·　技术替代压力 "+x.threat.toFixed(2));
  put("rival",x.rival?"同行反证线索　"+x.rival.ticker+" · "+x.rival.topic+"　"+(x.rival.quote||""):"未找到合适的同行反证。");
  const table=head("peers",["企业与年报","收入增速","营业利润率","利润率变化 · 百分点","研发占比"]);
  for(const p of [{ticker:x.ticker,cik:x.cik,acc:x.acc,...x.finance},...x.peers]){
    const row=table.insertRow();sec(row.insertCell(),p,p.ticker);
    for(const cell of [pct(p.growth),pct(p.margin),p.delta==null?"—":points(p.delta),pct(p.rd)])row.insertCell().textContent=cell;
  }
  $("extra").hidden=!x.mentions;
  if(x.mentions)put("extract","竞争语境中的候选公司　"+(x.mentions.map(v=>v.ticker).join("、")||"未匹配")+"\n"+[...new Set([...x.mentions,...x.substitution].map(v=>v.quote))].join("\n\n"));
}
async function search(e){
  e.preventDefault();
  const s=$("ticker").value.trim().toUpperCase();
  if(!/^[A-Z0-9.-]{1,20}$/.test(s))return put("notice","请使用历史股票代码。");
  put("notice","正在核对企业与同行财报…");
  try{
    const response=await fetch("/api/reading/"+s+"/"+$("date").value);
    if(!response.ok)throw Error();
    const x=await response.json();
    if(x.status)return put("notice","未找到对应全文，以下仍为上次档案。");
    present(x);$("case").selectedIndex=-1;
    put("notice","本地全文检索　·　模型训练截止 "+x.model_date+"　·　组合权重 "+pct(x.weight));
  }catch{put("notice","无法匹配该记录，以下仍为上次档案。")}
}
async function start(){
  const response=await fetch("/api/reading");if(!response.ok)throw Error();
  const d=await response.json(),f=d.forecasts;
  for(const h of [1,3,12,36])button($("period"),h+" 个月",()=>show(d,h));
  $("period").lastChild.click();
  const cases=$("case");
  for(const x of d.cases)cases.add(new Option(x.ticker+" · "+x.signal));
  cases.onchange=()=>{put("notice","历史案例　·　可通过申报链接核读原文");present(d.cases[cases.selectedIndex])};
  cases.selectedIndex=Math.max(0,d.cases.findIndex(x=>x.ticker==="WDC"&&x.signal==="2015-11-30"));cases.onchange();
  $("lookup").hidden=!d.local;$("form").onsubmit=search;
  fact("signals","方向命中率",pct(f.hit));fact("signals","始终预测增长",pct(f.improved/f.resolved));fact("signals","已验证论点",f.resolved+" / "+f.n);
  put("validation","模型预测下一财年现金流改善时，实际改善率为 "+pct(f.positive_rate)+"，预测持平或下降时为 "+pct(f.negative_rate)+"。");
  put("sources","全文库包含 "+d.texts["10-K"]+" 份年报、"+d.texts["10-Q"]+" 份季报。组合及同行研究引用其中 "+d.used["10-K"]+" 份年报和 "+d.used["10-Q"]+" 份季报。");
  put("hash","SHA-256　"+d.sha);$("work").hidden=false;$("message").hidden=true;
}
start().catch(()=>put("message","无法核验 V21 档案。"));
