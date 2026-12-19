"use strict";
const id = name => document.getElementById(name);
const make = (parent, tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
};
const pct=x=>(100*x).toFixed(2)+"%";
const pp=x=>(100*x).toFixed(2)+" 个百分点";
const names={A:"V19 原始",B:"加量化",C:"量化与 GPT"};
const statusName={bankruptcy:"破产程序",combination:"并购或合并",filing_exit:"注销或暂停申报",fields:"字段问题",
 amendment:"修订申报",period_shift:"财年变化",reorganization:"重组",successor:"后继主体",liquidation:"清算",delisting:"退市事项"};
const labels={R:"连续恢复",M:"混合",P:"持续掉队",null:"不可判定"};
function row(idName,cells){
 const tr=make(id(idName).tBodies[0],"tr");
 cells.forEach(v=>make(tr,"td",v));
}
function link(p,url,name){
 const a=make(p,"a",name);
 a.href=url;
 a.target="_blank";
 a.rel="noopener noreferrer";
}
function render(d){
 const e=d.extra;
 const arms=Object.keys(names);
 function draw(){
  const cap=Number(id("size").value);
  const net=(o,k)=>o[k].before-d.cost[k]/cap;
  const gap=net(d.stats,"C")-net(d.stats,"B");
  id("gap").textContent="C − B　"+pp(gap);
  id("coverage").textContent="相较量化组，GPT 组少 1 次陷阱，与 V19 持平。";
  id("annual").replaceChildren();
  id("scores").tBodies[0].replaceChildren();
  id("years").tBodies[0].replaceChildren();
  for(const k of arms){
   const v=net(d.stats,k),r=make(id("annual"),"div");
   r.className="lane";r.style.gridTemplateColumns="100px 1fr 64px";
   make(r,"span",k+" "+names[k]);make(make(r,"div"),"i").style.width=pct(v/.16);
   make(r,"strong",pct(v));
   row("scores",[k+" "+names[k],pct(d.stats[k].before),d.cost[k]+" 元",pct(v),d.stats[k].traps]);
  }
  for(const t of d.rounds)row("years",[t.entry,...arms.map(k=>pct(net(t.arms,k))),pct(net(t.arms,"C")-net(t.arms,"B")),pct(t.spy)]);
  id("cost").textContent="不计研究费时，GPT 组相对量化组的年均差值为 "+pp(d.pairs.CB.zero_research)+"。按所选资金计入费用后为 "+pp(gap)+"。";
 }
 id("size").onchange=draw;draw();
 id("random").textContent="GPT 放行 "+e.accepted+" 对，否决的 35 对中有 "+e.vetoed_winners+" 对换股后本可提高收益。固定每年换股数，"+e.random_count+" 种组合中有 "+e.at_least+" 种表现不低于 GPT。";
 d.cases.forEach((x,i)=>{make(id("pair"),"option",x.start+"　"+x.X.symbol+" → "+x.Y.symbol+"　"+(x.approved?"换股":"保留")).value=i});
 function pair(){
  const x=d.cases[+id("pair").value];
  id("effect").textContent="原持仓 "+x.X.symbol+" "+pct(x.old)+"，候补 "+x.Y.symbol+" "+pct(x.new)+"。若换股，组合收益改变 "+pp((x.new-x.old)/20)+"。";
  id("views").replaceChildren();
  x.reviews.forEach((v,i)=>{
   const p=make(id("views"),"article");
   make(p,"strong",(i?"反方复核":"经营研究")+" · "+({keep:"保留",replace:"换股",unclear:"不确定"})[v.choice]+" "+v.confidence+"/100");
   for(const [key,name] of [["mechanism","机制"],["counter","反方"],["falsifier","反证"]])make(p,"p",name+"　"+v[key]);
   for(const side of ["X","Y"]){
    const {cik,acc,symbol}=x[side];
    link(make(p,"p"),"https://www.sec.gov/Archives/edgar/data/"+cik+"/"+acc.replaceAll("-","")+"/"+acc+"-index.htm",symbol+" · "+v[side]+" · 年报");
   }
  });
 }
 id("pair").onchange=pair;pair();
 id("missing").textContent=d.missing.direct+" 家可直接补齐，"+d.missing.proxy+" 家仅能估算，"+d.missing.unknown+" 家仍无可比结果。";
 d.history.forEach((x,i)=>{make(id("firm"),"option",x.name).value=i});
 function inspect(){
  const x=d.history[+id("firm").value],p=id("detail");
  p.replaceChildren();make(p,"strong",statusName[x.status]+" · "+(x.kind==="proxy"?"仅作估算，":"")+labels[x.sensitivity]);
  make(p,"p",x.acc+"　"+x.note);
  link(p,x.source,"查阅原始记录");
  for(const y of x.evidence){
   const b=make(p,"article");
   link(b,y.source,y.filed+"　"+y.acc);
   make(b,"p","第 "+y.year+" 年 · 收入 "+y.sales.toLocaleString()+" 美元 · 营业利润 "+y.operating.toLocaleString()+" 美元 · "+y.basis);
  }
 }
 id("firm").onchange=inspect;inspect();
 id("status").hidden=true;id("report").hidden=false;
}
fetch("/api/decision").then(r=>{if(!r.ok)throw Error();return r.json()}).then(render).catch(()=>{
 id("status").textContent="封存校验或展示失败，请运行 python3 run.py decision audit。";
});
