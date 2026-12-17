"use strict";
const $=id=>document.getElementById(id);
const group=["A","B","C","D","E"];
const name={A:"A　SPY 持有",B:"B　固定动量",C:"C　AI 无记忆",D:"D　AI 有记忆",E:"E　AI 组合管理",
  risk_match:"SPY 同仓位",cash:"现金",equal:"行业等权",no_memory:"无记忆提案重放",no_sizing:"取消仓位调整",no_elite:"取消历届保留"};
const palette={A:"#93a4bd",B:"#ffc580",C:"#7cb9ff",D:"#c5a3ff",E:"#51e7bc"};
const ink={A:"#74889c",B:"#c87919",C:"#2f7ec7",D:"#8660b9",E:"#008969"};
const pct=x=>x==null?"—":(100*x).toFixed(2)+"%";
const dec=x=>x==null?"—":x.toFixed(2);
const pp=x=>(x>0?"+":"")+(x*100).toFixed(2);
function add(root,tag,value,cls){
  const e=document.createElement(tag);
  if(value!==undefined)e.textContent=value;
  if(cls)e.className=cls;
  root.append(e);return e;
}
function svg(root,tag,attrs,text){
  const e=document.createElementNS(root.namespaceURI,tag);
  for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
  if(text!==undefined)e.textContent=text;
  root.append(e);return e;
}
function item(root,label,value){
  const block=add(root,"div");add(block,"span",label);add(block,"b",value);
}
function chart(monthly){
  const root=$("navs");root.replaceChildren();$("keys").replaceChildren();
  const seq=group.map(a=>{
    const points=[1];
    for(const k of Object.keys(monthly[a]).sort())points.push(points.at(-1)*(1+monthly[a][k]));
    return points;
  });
  const min=Math.min(...seq.flat()),max=Math.max(...seq.flat()),delta=Math.max(max-min,0.0001);
  const y=v=>158-143*(v-min)/delta;
  for(let k=0;k<=3;k++){
    const v=min+delta*k/3;
    svg(root,"line",{x1:39,x2:551,y1:y(v),y2:y(v),stroke:"#5d788c","stroke-opacity":.45});
    svg(root,"text",{x:2,y:y(v)+4,fill:"#b3cddd","font-size":11},v.toFixed(2));
  }
  group.forEach((arm,i)=>{
    const pts=seq[i].map((v,j)=>[39+512*j/(seq[i].length-1),y(v)].join(",")).join(" ");
    const line=svg(root,"polyline",{points:pts,fill:"none",stroke:palette[arm],"stroke-width":arm==="E"?2.7:1.7});
    svg(line,"title",{},name[arm]+" "+dec(seq[i].at(-1)));
    const l=add($("keys"),"span");
    add(l,"i",undefined,"dot").style.background=palette[arm];l.append(arm+" "+dec(seq[i].at(-1)));
  });
  $("range").textContent=(seq[0].length-1)+" 个月";
}
function grid(id,labels,rows){
  const table=$(id);table.replaceChildren();
  const header=add(add(table,"thead"),"tr");
  for(const t of labels)add(header,"th",t);
  const body=add(table,"tbody");
  for(const [label,...values] of rows){
    const tr=add(body,"tr");add(tr,"td",label);
    for(const value of values)add(tr,"td",pct(value),value>=0?"pos":"neg");
  }
}
let focus="E",expanded=false;
function show(d){
  const s=d.samples[$("sample").value],t=s.stats;
  if(!expanded&&!group.includes(focus))focus="E";
  const r=t[focus];
  $("title").textContent=name[focus];
  $("window").textContent=s.first+"　—　"+s.last+"　 /　"+r.days+" 个交易日";
  $("numbers").replaceChildren();
  item($("numbers"),"年化复合收益",pct(r.cagr));
  item($("numbers"),"最大回撤",pct(r.drawdown));
  item($("numbers"),"日尾部损失",pct(r.tail));
  $("summary").textContent="与 SPY 持有相比，年化收益差 "+pp(r.edge)+" 个百分点，最大回撤差 "+pp(r.drawdown-t.A.drawdown)+" 个百分点。"+(r.days<252?"该段不足一年，请同时查看累计收益。":"按实际调仓金额单边扣费 10 基点。");
  chart(s.monthly);
  const choices=(d.passive||[]).filter(v=>v.sample===$("sample").value);
  $("passive").hidden=!choices.length;
  function compare(){
    const row=choices.find(x=>x.spy===Number($("ratio").value));
    $("ratioValue").value=row.spy+"%";
    grid("passiveTable",["方案","累计收益","年化复合","最大回撤","尾部损失"],
      [[row.spy+"% SPY",row.total,row.cagr,row.drawdown,row.tail],["E 组",t.E.total,t.E.cagr,t.E.drawdown,t.E.tail]]);
    $("passiveText").textContent=row.dominates?"这档固定仓位的收益更高，回撤和尾部损失也更低。":
      row.dominated?"E 组的收益更高，回撤和尾部损失也更低。":"两种方案各有取舍。";
  }
  if(choices.length){$("ratio").oninput=compare;compare();}
  const body=$("matrix").tBodies[0];body.replaceChildren();
  const order=expanded?group.concat(["risk_match","equal","cash","no_memory","no_sizing","no_elite"]):group;
  for(const key of order){
    const v=t[key],tr=add(body,"tr");
    const button=add(add(tr,"td"),"button");
    add(button,"i",undefined,"dot").style.background=ink[key]||"#a5b5bb";
    button.append(name[key]);
    for(const a of ["total","cagr","drawdown","tail","sharpe","exposure","stress"])
      add(tr,"td",a==="sharpe"?dec(v[a]):pct(v[a]),a==="total"?(v[a]>=0?"pos":"neg"):"");
    tr.classList.toggle("active",key===focus);
    tr.onclick=()=>{focus=key;show(d)};
  }
  $("detail").replaceChildren();
  for(const [label,v] of [["波动率",pct(r.vol)],["Sortino",dec(r.sortino)],["Calmar",dec(r.calmar)],
      ["Beta",dec(r.beta)],["年化 Alpha",pct(r.alpha)],["信息比率",dec(r.ir)],["日盈亏比",dec(r.payoff)],
      ["日胜率",pct(r.win_rate)],["年化双边换手",dec(r.turnover)+"×"],["每元累计费用",r.fees.toFixed(4)],
      ["最长水下期",r.underwater+" 日"],["尚未收复",r.ongoing+" 日"],["延迟一天年化",pct(r.delay)],["现金无息年化",pct(r.no_yield)]])
    item($("detail"),label,v);
  grid("years",["年份",...group],Object.keys(s.annual.A).sort().map(y=>[y,...group.map(k=>s.annual[k][y])]));
  grid("regimes",["状态",...group],s.regimes.map(v=>[({up:"上涨",flat:"震荡",down:"下跌"})[v.state]+" "+v.months+" 月",...group.map(k=>v[k])]));
  const effect=s.effects["E-A"];
  $("uncertainty").textContent=effect?"E 组相对 A 组月均收益差 "+pp(effect.mean)+" 个百分点，按月份区块抽样的 95% 区间为 "+pp(effect.low)+" 至 "+pp(effect.high)+" 个百分点。":"月份较少，不计算区块抽样区间。";
}

function scatter(d){
  const data=d.points.filter(p=>(!$("group").value||p.arm===$("group").value)&&(!$("vintage").value||p.year===Number($("vintage").value)));
  const root=$("map");root.replaceChildren();
  const xMax=Math.max(.01,...d.points.map(p=>p.drawdown))*1.06;
  const high=Math.max(.01,...d.points.map(p=>p.total)),low=Math.min(0,...d.points.map(p=>p.total));
  const x=v=>72+630*v/xMax,y=v=>279-244*(v-low)/(high-low);
  const axis={fill:"#59707a","font-size":13};
  for(let j=0;j<=5;j++){
    const v=low+j*(high-low)/5;
    svg(root,"line",{x1:72,x2:705,y1:y(v),y2:y(v),stroke:"#dce4ea"});
    svg(root,"text",{...axis,x:60,y:y(v)+5,"text-anchor":"end"},(100*v).toFixed(1)+"%");
    svg(root,"text",{...axis,x:x(j*xMax/5),y:303,"text-anchor":"middle"},(j*xMax*20).toFixed(1)+"%");
  }
  svg(root,"text",{...axis,x:8,y:15},"区间净收益 ↑");
  svg(root,"text",{...axis,x:705,y:324,"text-anchor":"end"},"最大回撤 →");
  ["C","D","E"].forEach((a,j)=>svg(root,"text",{fill:ink[a],x:370+114*j,y:15,"font-size":14},name[a]));
  $("count").textContent=data.length+" 个提案　/　"+data.filter(p=>p.front).length+" 个前沿名额";
  const pick=$("pick");pick.replaceChildren();
  const nodes=new Map();
  function inspect(p){
    pick.value=p.id;
    const point=$("point");point.replaceChildren();
    for(const [k,v] of [["复测净收益",pct(p.total)],["最大回撤",pct(p.drawdown)],["日尾部损失",pct(p.tail)],["平均仓位",pct(p.exposure)],["原轮次选用",p.selected?"是":"否"]]){
      const line=add(point,"div",undefined,"bar");add(line,"span",k);add(line,"b",v);
    }
    add(point,"p",p.front?"在三项指标上未被其他提案同时超越。仅供诊断。":"另有提案在三个维度均不差，且至少一个维度更好。");
    for(const [key,n] of nodes)n.setAttribute("stroke",p.id===key?"#f18528":n.dataset.stroke);
    root.append(nodes.get(p.id));
  }
  for(const p of data.slice().sort((a,b)=>Number(a.front)-Number(b.front))){
    const stroke=p.front?"#172d42":"transparent";
    const node=svg(root,"circle",{cx:x(p.drawdown),cy:y(p.total),r:Math.min(10,3+p.tail*135),fill:ink[p.arm],"fill-opacity":.58,stroke,"stroke-width":2});
    node.dataset.stroke=stroke;
    svg(node,"title",{},p.id+"　"+pct(p.total));
    node.onclick=()=>inspect(p);nodes.set(p.id,node);
  }
  for(const p of data)add(pick,"option",p.id+(p.front?"　· 前沿":"")).value=p.id;
  pick.onchange=()=>inspect(data.find(p=>p.id===pick.value));
  inspect(data.find(p=>p.front)||data[0]);
}
fetch("/api/fund",{cache:"no-store"}).then(r=>{
  if(!r.ok)throw Error();
  return r.json();
}).then(d=>{
  if(!d.samples){
    $("status").textContent="未找到本机组合档案。请先运行 python3 run.py fund build 和 python3 run.py fund run。";return;
  }
  $("work").hidden=false;$("status").hidden=true;
  for(const y of [...new Set(d.points.map(p=>p.year))])add($("vintage"),"option",y+" 年提案").value=y;
  $("sample").onchange=()=>show(d);
  $("group").onchange=$("vintage").onchange=()=>scatter(d);
  $("more").onclick=()=>{
    expanded=!expanded;$("more").setAttribute("aria-pressed",String(expanded));
    $("more").textContent=expanded?"隐藏辅助对照":"显示辅助对照";show(d);
  };
  $("proof").textContent="仅供历史研究　·　"+d.unique+" 种去重后规则　·　结果指纹 "+d.signature;
  show(d);scatter(d);
}).catch(()=>{
  $("work").hidden=true;$("status").hidden=false;
  $("status").textContent="读取失败，请用 python3 run.py fund verify 检查本机档案。";
});
