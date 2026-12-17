"use strict";
const $=id=>document.getElementById(id);
function add(parent,tag,text,cls){
  const x=document.createElement(tag);
  if(text!=null)x.textContent=text;
  if(cls)x.className=cls;
  parent.append(x);
  return x;
}
const region={US:"美股",CN:"A 股",SPOT:"加密现货"};
const names={trend:"60 日趋势",vix:"加 VIX",curve:"加利差",both:"两项过滤",short:"1 年记忆",long:"4 年记忆",hold:"买入持有"};
const state={absent:"未获取",calendar:"日历冲突",checked:"双源通过",single:"单源",partial:"证据缺失",conflict:"价格冲突"};
const pct=x=>(x*100).toFixed(2)+"%";
function draw(d){
  const h=d.health,p=d.panels[0],items=d.items||[];
  const ok=h.status==="ok"&&!h.stale;
  $("health").textContent=ok?h.last.verified+" / 27 核验通过":({failed:"日更失败",invalid:"档案异常",running:"日更中",empty:"等待首次日更"}[h.status]||"行情过期");
  $("last").textContent=h.last?"最近核验截止 "+h.last.end:"python3 run.py hub sync";
  $("log").textContent=h.error||((h.last?.fallback||[]).length?"日更已使用腾讯整段备源　"+h.last.fallback.join(" · "):"");
  if(p){
    const totals=key=>p.summary.reduce((a,m)=>a+m[key],0);
    $("intro").textContent=totals("loaded").toLocaleString()+" 个有行情的标的　·　"+totals("bars").toLocaleString()+" 条日线　·　"+totals("eligible")+" 个入选";
    $("snapshot").textContent="全量库截至 "+p.end;
    for(const m of p.summary){
      const card=add($("metrics"),"div",null,"metric");
      const bar=add(card,"div",null,"bar");
      add(bar,"b",region[m.venue]);add(bar,"mark",m.checked+" 个双源核验");
      add(card,"strong",m.eligible+" / "+m.listed);
      const track=add(card,"div",null,"track");
      add(track,"i").style.width=(m.eligible/m.listed*100)+"%";
      add(card,"small",m.bars.toLocaleString()+" 条日线 · "+m.loaded+" 个有数据 · "+m.stale+" 个滞后");
    }
  }else $("intro").textContent="尚无全量快照。请先执行 python3 run.py hub build。";
  const r=d.research;
  $("research").textContent=r?"2016 至 2026 年　·　"+r.symbols.length+" 只 ETF　·　2026 年截至 12 月 16 日":"尚无复核记录";
  if(r)for(const key of Object.keys(names)){
    const a=r.summary[key],row=add($("results"),"tr");
    add(row,"td",names[key]);add(row,"td",key==="hold"?"—":pct(a.mean_edge),key==="hold"?"":a.mean_edge>0?"positive":"negative");
    add(row,"td",key==="hold"?"—":a.years+" / 11");add(row,"td",pct(a.exposure));add(row,"td",pct(a.net));
  }
  if(d.paper){
    add($("paper"),"p",d.paper.symbols.join("　/　"));
    add($("paper"),"p","起始 "+d.paper.first+"　·　"+d.paper.count+" 个已观察交易日","hint");
    if(!d.paper.count)add($("paper"),"p","等待登记后首个完整交易日，不回填历史表现。","hint");
    for(const [k,v] of Object.entries(d.paper.returns))add($("paper"),"p",names[k]+"　"+pct(v));
  }else add($("paper"),"p","本机尚无登记。","hint");
  $("memory").textContent=d.recall?d.recall.records+" 条开发期失败中选取 "+d.recall.selected+" 条，覆盖 "+d.recall.mechanisms+" 类触发器。仅用于后续研究。":"尚未生成索引。";
  function filter(){
    const query=$("q").value.trim().toUpperCase(),v=$("region").value,f=$("state").value;
    const rows=items.filter(x=>x.symbol.includes(query)&&(!v||x.venue===v)&&
      (!f||(f==="eligible"?x.eligible:f==="problem"?!x.eligible:x.status===f)));
    $("count").textContent=rows.length+" 项　·　缺日按标的首条记录至截止日统计，可能来自停牌或供应商缺失。";
    $("assets").replaceChildren();
    for(const x of rows){
      const tr=add($("assets"),"tr");
      for(const value of [x.symbol,region[x.venue],x.first,x.last,x.n,x.missing,x.consecutive,state[x.status]])add(tr,"td",value??"—");
      add(tr,"td",x.eligible?"是":"否",x.eligible?"positive":"negative");
    }
  }
  for(const id of ["q","region","state"])$(id).oninput=filter;
  filter();
}
fetch("/api/hub").then(r=>{if(!r.ok)throw Error();return r.json();}).then(draw).catch(()=>{
  $("intro").textContent="本地记录读取失败，请运行 python3 run.py hub verify 核查。";
});
