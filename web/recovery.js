"use strict";
const $=id=>document.getElementById(id), pct=v=>v==null?"—":(100*v).toFixed(2)+"%";
const names={v17:"V17 每日风控",v16:"V16 原规则",front:"动态被动基准",brake:"只加减仓上限",restore:"只加恢复规则",monthly:"仅月初风控",macro:"宏观过滤",passive:"同仓位被动",matched:"年度均仓 · 事后"};
const colors={v17:"#007b63",v16:"#d08032",front:"#486594",monthly:"#7b63b8"};
function put(id,v){$(id).textContent=v}
function field(el,label,value){
  const s=document.createElement(el.id==="book"?"div":"span"),b=document.createElement("b");
  s.className=el.id==="book"?"bar":"";
  s.append(label,b);b.textContent=value;el.append(s);
}
function table(id,head,rows){
  const t=$(id);t.replaceChildren();
  for(const [i,values] of [head,...rows].entries()){
    const tr=t.insertRow();
    if(i===1&&id==="matrix")tr.className="focus";
    for(const v of values){
      const cell=document.createElement(i?"td":"th");cell.textContent=v;tr.append(cell);
    }
  }
}
function draw(id,tag,attrs,text=""){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  el.textContent=text;$(id).append(el);
}
function label(id,x,y,t,c="#516573"){
  draw(id,"text",{x,y,fill:c,"font-size":13},t);
}
function accounts(p,r){
  put("window",p.registered?"登记后计值　/　"+p.first+" 起":"尚未登记本地基金");
  put("title",r.last?"共同结算至 "+r.last.day:r.status==="waiting"?"等待首个共同收盘日":"没有配对的前瞻记录");
  for(const k of ["v16","v17"])field($("numbers"),k.toUpperCase()+" 净值",r.last?r.last[k].toFixed(5):r.status==="waiting"?"1.00000":"—");
  field($("numbers"),"累计收益差",r.last?(r.last.gap*100).toFixed(2)+" pp":"—");
  put("notice","仅计共同结算的 "+r.count+" 天，历史回测单列。"+(r.unpaired?"未对齐 "+r.unpaired+" 天。":"")+
      (r.shadow_mismatch?"V16 影子净值不一致，暂停解读。":"")+(r.missed?.some(Boolean)?"存在漏决策，请核对。":""));
  if(!p.registered){put("book","公开快照只含历史研究。");return}
  field($("book"),"V17 下个交易日",p.next);
  field($("book"),"V17 目标 / 基础配置",pct(p.info?.scale));
  field($("book"),"基础配置近 63 日回撤",pct(p.info?.dd));
  field($("book"),"下次操作",{rebalance:"开盘调仓",hold:"维持持仓",missed:"错过截止"}[p.action]);
  field($("book"),"V17 日结状态",p.status.state==="ok"?"正常":"待复核");
}
function events(rows){
  $("event").replaceChildren();
  const n=$("days").value, value=(r,k)=>r[k+"_"+n];
  const max=Math.max(...rows.flatMap(r=>[Math.abs(value(r,"v17")),Math.abs(value(r,"v16"))]),.01);
  label("event",5,19,"SPY 谷底");label("event",136,19,"V16",colors.v16);label("event",202,19,"V17",colors.v17);
  rows.forEach((r,i)=>{
    const y=48+37*i;
    label("event",5,y+4,r.trough);
    ["v16","v17"].forEach((k,j)=>{
      const v=value(r,k),x=v/max*402;
      draw("event","rect",{x:137+Math.min(x,0),y:y-12+j*14,width:Math.max(1,Math.abs(x)),height:10,fill:colors[k],rx:2});
      label("event",144+Math.max(0,x),y-2+j*14,pct(v),colors[k]);
    });
  });
  const gaps=rows.map(r=>value(r,"v17")-value(r,"v16"));
  put("pick",n+" 天内，V17 领先 "+gaps.filter(x=>x>0).length+" / "+rows.length+" 次");
  put("point","平均差 "+(gaps.reduce((a,b)=>a+b,0)*100/gaps.length).toFixed(2)+" 个百分点");
  const worst=rows[gaps.indexOf(Math.min(...gaps))];
  put("why",worst.trough+" 后差距最大。随后 63 个交易日，减仓上限生效 "+worst.capped+" 天，其中 "+worst.veto+" 天限制了恢复信号。");
}
function history(s){
  const months=Object.keys(s.monthly.v17).sort(), series={},id="chart";
  $(id).replaceChildren();$("legend").replaceChildren();
  for(const [k,color] of Object.entries(colors)){
    const a=[1];for(const m of months)a.push(a[a.length-1]*(1+s.monthly[k][m]));
    series[k]=a;
    const span=document.createElement("span");span.textContent="● "+names[k];span.style.color=color;span.className="legend";$("legend").append(span);
  }
  const values=Object.values(series).flat(),lo=Math.min(...values),hi=Math.max(...values);
  const x=i=>50+970*i/months.length,y=v=>178-158*(v-lo)/(hi-lo||1);
  for(let i=0;i<=4;i++){
    const v=lo+(hi-lo)*i/4;
    draw(id,"line",{x1:48,x2:1020,y1:y(v),y2:y(v),stroke:"#d9e5e8"});
    label(id,4,y(v)+4,v.toFixed(2));
  }
  months.forEach((m,i)=>{if(i%Math.ceil(months.length/10)===0)label(id,x(i)-6,203,m)});
  for(const [k,a] of Object.entries(series))draw(id,"polyline",{points:a.map((v,i)=>x(i)+","+y(v)).join(" "),fill:"none",stroke:colors[k],"stroke-width":k==="v17"?3:1.8});
  table("matrix",["策略","区间净收益","年化收益","最大回撤","日尾损","最长水下期 / 天","交易天数","成本翻倍年化"],Object.keys(names).map(k=>{
    const m=s.stats[k];return [names[k],pct(m.total),pct(m.cagr),pct(m.drawdown),pct(m.tail),m.underwater,m.trades,pct(m.stress)];
  }));
  put("test",s.passed===null?"独立起算，最后一个月不完整，优先看区间收益。":"V17 跑赢 V16 共 "+s.checks.v16.wins+" 年，跑赢动态被动基准 "+s.checks.front.wins+" 年。持续超额检验"+(s.passed?"通过":"未通过")+"。年度均仓使用事后信息。");
}
function render(d){
  accounts(d.paper,d.race);
  if(d.evidence){
    $("days").onchange=()=>events(d.evidence.diagnostic);$("days").onchange();
    const {leader_gap:a,weight_gap:b}=d.evidence.tests;
    put("learn","2024 Q1 至 2026 Q2，核对通过 100 份申报。申报后 63 天内，观察池首位胜过其余持仓 "+a.wins+"/"+a.n+" 次，权重上升组胜过下降组 "+b.wins+"/"+b.n+" 次。样本重叠。");
    table("profiles",["机构","报告","披露滞后中位天数","证券数中位数","前五集中度中位数","可比季度对","权重变化中位数"],d.evidence.summary.map(m=>[m.manager,m.reports,m.median_lag,m.median_positions,pct(m.median_top5),m.pairs,pct(m.median_shift)]));
  }else{$("days").closest("section").hidden=true;$("mentors").hidden=true}
  $("period").onchange=()=>history(d.samples[$("period").value]);$("period").onchange();
  put("hash","历史结果 SHA-256　"+d.signature);
  $("message").hidden=true;$("work").hidden=false;
}
fetch("/api/recovery").then(r=>{if(!r.ok)throw Error();return r.json()}).then(render)
  .catch(()=>put("message","档案读取失败，请复核历史结果和模拟账本。"));
