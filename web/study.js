"use strict";
const $=id=>document.getElementById(id);
function add(parent,tag,text,cls){
  const n=document.createElement(tag);
  if(text!==undefined)n.textContent=text;
  if(cls)n.className=cls;
  parent.append(n);
  return n;
}
const nameOf={A:"参数搜索",B:"AI 独立提案",C:"AI + 长期记忆",US:"美股",CN:"A 股",SPOT:"加密现货"};
const pct=x=>x==null?"—":(100*x).toFixed(2)+"%";
const pp=x=>x==null?"—":(x>0?"+":"")+(100*x).toFixed(2);
const sign=x=>x==null?"":x>0?"pos":"neg";
function show(data){
  $("health").textContent=data.latest?"行情快照　"+data.latest+"　·　距今 "+data.age+" 天"+(data.age>4?"　·　数据已过期":""):"尚未下载新版行情";
  for(const s of data.sources){
    const box=add($("sources"),"div");
    add(box,"b",nameOf[s.venue]+"　"+s.symbols.length+" 个标的");
    add(box,"small",s.source+"　·　"+s.bars.toLocaleString()+" 条日线");
    add(box,"small",s.symbols.join(" / "));
  }
  if(!data.ready){
    $("status").textContent="当前没有完整实验。首次运行请先执行 python3 run.py refresh，再执行 python3 run.py study。";
    return;
  }
  $("status").textContent="3 批 × 3 轮　·　"+data.unique+" 套不同规则　·　"+data.memory+" 条失败记忆　·　验证期 2025-01-01 至 "+data.end;
  $("tally").hidden=$("comparison").hidden=$("log").hidden=false;
  $("score").textContent=data.records.filter(r=>r.passed).length+" / "+data.records.length;
  $("foot").textContent="历史研究 · 未连接交易账户　/　冻结指纹 "+data.seal;
  let arm="C";
  function refresh(){
    const batch=$("batch").value,rounds=$("rounds").value;
    const subset=data.groups.filter(g=>g.batch===batch&&g.rounds===rounds);
    const table=$("matrix").querySelector("tbody");
    table.replaceChildren();
    $("cards").replaceChildren();
    for(const g of subset){
      const b=add($("cards"),"button");
      b.setAttribute("aria-pressed",g.arm===arm);
      b.onclick=()=>{arm=g.arm;$("external").checked=false;refresh();};
      add(b,"b",g.arm+"　"+nameOf[g.arm]);
      add(b,"strong",pp(g.edge)+" 个百分点",sign(g.edge));
      add(b,"small","匹配差为正 "+g.timing+" / "+g.tested+"　·　跨批引用 "+g.external);
      add(b,"small","累计净收益 "+pct(g.net)+"　·　持仓时间 "+pct(g.exposure));
      const tr=add(table,"tr");
      add(tr,"th",g.arm);
      for(const k of ["US","CN","SPOT","up","down","2025","2026"])add(tr,"td",pp(g[k]),sign(g[k]));
    }
    $("records").replaceChildren();
    const records=data.records.filter(r=>r.arm===arm&&(batch==="all"||r.batch===batch)&&
       (rounds==="all"||rounds.split("+").includes(String(r.step)))&&(!$("external").checked||r.external));
    $("label").textContent=nameOf[arm]+"　/　"+records.length+" 条记录";
    for(const r of records.reverse()){
      const detail=add($("records"),"details"),head=add(detail,"summary"),i=r.idea,m=r.metrics;
      add(head,"span",r.id,"chip");
      head.append((i.title||"无效提案")+"　");
      if(m)add(head,"span",pp(m.edge)+" 个百分点",sign(m.edge));
      if(i.parent){
        const src=data.records.find(k=>k.id===i.parent);
        add(detail,"p",(r.external?"跨批":"本批")+"引用 "+i.parent+"　"+i.change,"history");
        if(src)add(detail,"p","原探索失败　"+src.dev.join(" · "));
        add(detail,"p","规则变化　"+Object.entries(r.delta).map(([k,v])=>k+" "+v.join(" → ")).join("　"));
      }
      if(r.valid){
        add(detail,"p",i.mechanism+"　"+i.prediction);
        add(detail,"p","竞争解释　"+i.rival+"　反证　"+i.falsifier);
        add(detail,"p","规则　"+JSON.stringify(i.rule),"hint");
      }
      add(detail,"p","探索　"+(r.dev.join(" · ")||"通过"));
      if(m)add(detail,"p","验证净收益 "+pct(m.net)+"　持有 "+pct(m.benchmark)+"　成本翻倍匹配差 "+pp(m.stress_edge)+"　延迟一天 "+pp(m.lag_edge));
      add(detail,"p","验证　"+(r.fail.join(" · ")||"通过"));
    }
  }
  for(const id of ["rounds","batch","external"])$(id).onchange=refresh;
  refresh();
}
fetch("/api/study").then(r=>{if(!r.ok)throw Error();return r.json();}).then(show).catch(()=>{
  $("status").textContent="实验记录读取失败，请运行 python3 run.py verify 复核。";
});
