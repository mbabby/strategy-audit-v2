"use strict";
const $=k=>document.getElementById(k);
const name={ai:"AI 按月决策",passive:"同风险控制被动",always:"始终主动",raw:"预测为正即主动",
  mean:"历史均值判断",reverse:"反向决策",front:"原动态基准"};
const bp=x=>(10000*x).toFixed(2);
const pct=x=>x==null?"—":(Math.abs(x)<.00005?0:100*x).toFixed(2)+"%";
const dec=x=>x==null?"—":x.toFixed(2);
const pp=x=>(x>0?"+":"")+(x*100).toFixed(2);
function add(root,tag,value,cls){
  const e=document.createElement(tag);
  if(value!==undefined)e.textContent=value;
  if(cls)e.className=cls;
  root.append(e);return e;
}
function item(root,label,value){
  const block=add(root,"div");add(block,"span",label);add(block,"b",value);
}
function rows(id,head,body){
  const table=$(id);table.replaceChildren();
  const top=add(add(table,"thead"),"tr");
  for(const h of head)add(top,"th",h);
  const sheet=add(table,"tbody");
  for(const cells of body){
    const tr=add(sheet,"tr");tr.style.cursor="default";
    if(cells[0]===name.ai)tr.className="active";
    for(const v of cells)add(tr,"td",v,v==="通过"?"pos":v==="未通过"?"neg":"");
  }
}

function field(sheet,key,val){
  const line=add(sheet,"div",undefined,"bar");add(line,"span",key);add(line,"b",val);
}
function explain(m){
  return "相似月份中 "+m.wins+" / 16 次有正贡献。预测毛增益 "+bp(m.estimate)+" 基点，往返成本与预留 "+bp(m.cost)+" 基点。";
}
function paper(p){
  if(!p.registered){
    $("action").textContent="本机尚未登记模拟基金";
    $("why").textContent="下方历史实验可离线查看。登记后仅记录新交易日。";
    $("book").textContent="初始净值 1.0000　/　无前瞻记录";return;
  }
  $("when").textContent="登记于 "+new Date(p.registered).toLocaleString("zh-CN",{timeZone:"Asia/Shanghai"})+" 北京时间";
  const tag={active:"启用主动配置",passive:"维持被动配置",hold:"持仓延续",missed:"错过截止时间，保持原仓位"};
  $("action").textContent=(p.status.state==="paused"?"更新暂停 · ":"")+p.next+"　"+tag[p.action];
  item($("numbers"),"已结算交易日",p.count);
  item($("numbers"),"最近结算",p.last||"等待收盘");
  item($("numbers"),"错过截止时间",p.missing);
  $("why").textContent=p.info?explain(p.info):"入选规则每月重评。日常结算不触发主动调仓。";
  add($("book"),"small",p.count?"模拟净值 · 登记后":"起始净值 · 尚无前瞻收益");
  for(const k of ["ai","passive","always"])field($("book"),name[k],p.nav[k].toFixed(5));
}
function render(v){
  paper(v.paper);
  const main=v.samples.main,monthly=main.monthly,seq=main.records;
  $("label").textContent=(v.published?"公开汇总":"本机复算")+" · 2016–2025 年。以下历史结果不计入前瞻净值。";
  $("headline").textContent=seq.length+" 个月，主动 "+seq.filter(r=>r.active).length+" 次";
  const grid=$("grid"),menu=$("month");
  const buttons=[];
  function inspect(i){
    menu.value=String(i);
    buttons.forEach((b,j)=>b.setAttribute("aria-pressed",i===j));
    const r=seq[i],d=r.date.slice(0,7),p=$("point");p.replaceChildren();
    $("window").textContent="信息截止 "+r.cutoff;
    $("pick").textContent=r.date+(r.active?"　主动":"　被动");
    field(p,"预测毛增益",bp(r.estimate)+" bp");
    field(p,"含不确定性的门槛",bp(r.cost+.5*r.uncertainty)+" bp");
    field(p,"相似月份为正",r.wins+" / 16");
    field(p,"风险检查",r.flags.risk?"通过":"未通过");
    field(p,"当月 AI 净收益",pct(monthly.ai[d]));
    field(p,"当月被动净收益",pct(monthly.passive[d]));
    $("reason").textContent="学习窗口 "+r.learn_start+" 至 "+r.learn_end+"。";
  }
  add(grid,"span","年度");
  for(let i=1;i<=12;i++)add(grid,"span",String(i));
  seq.forEach((r,i)=>{
    const d=r.date.slice(0,7);
    if(i%12===0)add(grid,"span",d.slice(0,4));
    const delta=monthly.always[d]-monthly.passive[d];
    const b=add(grid,"button",String(Math.round(10000*delta)),r.active?"on":"");
    b.title=d+(r.active?" 主动":" 被动")+" · 始终主动减被动 "+bp(delta)+" 基点";
    b.setAttribute("aria-label",b.title);b.onclick=()=>inspect(i);buttons.push(b);
    add(menu,"option",d+(r.active?"　主动":"　被动")).value=i;
  });
  menu.onchange=()=>inspect(Number(menu.value));inspect(Math.max(0,seq.findIndex(x=>x.active)));
  function matrix(){
    const k=$("period").value,s=v.samples[k],full=k==="main",m=s.stats;
    rows("matrix",["方案","累计收益",full?"年化净收益":"交易日","最大回撤","年化波动","日尾部损失","年化换手"],
      Object.keys(name).map(a=>[name[a],pct(m[a].total),full?pct(m[a].cagr):m[a].days,pct(m[a].drawdown),
        pct(m[a].vol),pct(m[a].tail),dec(m[a].turnover)+" 倍"]));
    const e=$("evidence");e.replaceChildren();
    item(e,"主动次数",s.records.filter(x=>x.active).length+" / "+s.records.length);
    item(e,full?"年化差 · 相对被动":"累计差 · 相对被动",bp(full?m.ai.cagr-m.passive.cagr:m.ai.total-m.passive.total)+" 基点");
    if(full){
      item(e,"成本翻倍后的年化差",bp(m.ai.stress-m.passive.stress)+" 基点");
      item(e,"持续性检查",s.passed?"通过":"未通过");
    }
  }
  $("period").onchange=matrix;matrix();
  $("timing").textContent="固定每年的主动次数，随机替换月份 "+main.timing.n+" 次。随机组合年化中位数 "+pct(main.timing.median)+"，模型为 "+pct(main.stats.ai.cagr)+"。";
  rows("years",["年度","主动月份","AI 决策","被动","始终主动","原动态基准","AI 减被动 · 基点"],
    Object.keys(main.annual.ai).map(y=>[y,seq.filter(r=>r.active&&r.date.startsWith(y)).length,
      ...["ai","passive","always","front"].map(k=>pct(main.annual[k][y])),
      bp(main.annual.ai[y]-main.annual.passive[y])]));
  $("hash").textContent="历史结果指纹　"+v.signature;
  $("status").hidden=true;$("work").hidden=false;
}
fetch("/api/mandate").then(r=>{if(!r.ok)throw Error();return r.json()}).then(render)
  .catch(()=>{$("status").textContent="请检查本机研究档案和模拟账本完整性。";});
