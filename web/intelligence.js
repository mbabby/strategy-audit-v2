"use strict";
const $=id=>document.getElementById(id),put=(id,x)=>{$(id).textContent=x};
const pct=v=>v==null?"—":(100*v).toFixed(2)+"%",delta=x=>(x>0?"+":"")+(100*x).toFixed(2);
const names={A:"动态被动基准",B:"V17 风险管理",C:"企业基本面",D:"机构行为",E:"技术、宏观与政策",F:"多维融合"};
function table(id,heads,rows){
  const t=$(id);t.replaceChildren();
  for(const [i,row] of [heads,...rows].entries()){
    const tr=t.insertRow();
    if(i&&row[0].startsWith("F "))tr.className="focus";
    for(const v of row){
      const c=document.createElement(i?"td":"th");c.textContent=v;tr.append(c);
    }
  }
}
function field(label,value){
  const e=document.createElement("span"),v=document.createElement("b");
  v.textContent=value;e.append(label,v);$("numbers").append(e);
}
function draw(tag,attrs,label=""){
  const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  el.textContent=label;$("curve").append(el);
}
function chart(s){
  const lines={},colors={A:"#a8bfd1",B:"#ffb567",F:"#6aebc2"};
  for(const k of Object.keys(colors)){
    const a=[1];for(const d of Object.keys(s.monthly[k]).sort())a.push(a[a.length-1]*(1+s.monthly[k][d]));
    lines[k]=a;
    const el=document.createElement("span");el.style.color=colors[k];el.textContent="● "+names[k];$("legend").append(el);
  }
  const v=Object.values(lines).flat(),lo=Math.min(...v),hi=Math.max(...v);
  const x=i=>40+475*i/120,y=a=>155-140*(a-lo)/(hi-lo);
  for(let i=0;i<=4;i++){
    const n=lo+i*(hi-lo)/4;
    draw("line",{x1:39,x2:516,y1:y(n),y2:y(n),stroke:"#ffffff24"});
    draw("text",{x:3,y:y(n)+4,fill:"#a9c8db","font-size":12},n.toFixed(2));
    draw("text",{x:x(i*30)-12,y:178,fill:"#a9c8db","font-size":12},["2016","2018.06","2020.12","2023.06","2025.12"][i]);
  }
  for(const k of Object.keys(colors)){
    draw("polyline",{stroke:colors[k],"stroke-width":k==="F"?2.5:1.6,fill:"none",
      "stroke-dasharray":k==="B"?"5 3":"",points:lines[k].map((n,i)=>x(i)+","+y(n)).join(" ")});
  }
}
function matrix(s){
  const sort=$("sort").value,a=Object.keys(names),st=s.stats;
  if(sort!=="name")a.sort((i,j)=>(st[i][sort]-st[j][sort])*(sort==="cagr"?-1:1));
  table("matrix",["组别","年化净收益","最大回撤","年化波动","夏普","双边换手","费用翻倍年化","延迟一日年化"],
    a.map(k=>{const r=st[k];return [k+" "+names[k],pct(r.cagr),pct(r.drawdown),pct(r.vol),r.sharpe.toFixed(2),r.turnover.toFixed(2)+"×",pct(r.stress),pct(r.delay)]}));
}
function ideas(d,year){
  const rows=d.training.filter(x=>x.arm===$("arm").value);
  $("tape").replaceChildren();
  for(const r of rows){
    const b=document.createElement("button"),v=document.createElement("b");
    b.type="button";b.setAttribute("aria-pressed",String(year===r.year));
    b.style.background=r.annual_gap>0?"#d9f4e9":r.annual_gap<0?"#feeadf":"#e8eef1";
    v.textContent=delta(r.annual_gap);b.append(String(r.year),v);$("tape").append(b);
    b.onclick=()=>ideas(d,r.year);
    if(r.year!==year)continue;
    put("year",r.year+" 年　/　相对 V17");
    put("gap",delta(r.annual_gap)+" 个百分点");
    put("best",(r.positive?"当年训练排名第一　":"未入选的最高分提案　")+r.best);
    put("origin",r.positive?"入选 "+r.positive+" 条并等权组合。最高分假设来自"+(r.origin==="new"?"新生成。":r.origin==="survivor"?"上年入选规则。":"上年规则的变体。"):"训练得分未过零，维持 V17 原配置。");
    put("record",r.start+" 至 "+r.end+" 共 "+r.n+" 个月训练。生成 "+r.candidates+" 条，得分不为正的有 "+r.rejected+" 条。");
  }
}
function manager(m){
  $("track").replaceChildren();
  for(const h of m.history){
    const a=document.createElement("a");
    a.title=h.period+" · "+h.n+" 只证券 · 前五 "+pct(h.top5)+" · 申报 "+h.day;
    a.setAttribute("aria-label",a.title);a.style.height=(95*h.top5)+"px";a.style.background=h.used?"#118c76":"#b4c4ce";
    a.href="https://www.sec.gov/Archives/edgar/data/"+m.cik+"/"+h.acc.replaceAll("-","")+"/"+h.acc+"-index.htm";
    a.target="_blank";a.rel="noopener noreferrer";$("track").append(a);
  }
  put("first",m.first);put("last",m.last);put("caption","按持仓季度排列　·　前五集中度中位数 "+pct(m.top5));
  put("detail",m.valid+" 份可观察报告，十轮中实际用到 "+m.used+" 份。披露滞后中位数 "+m.lag+" 天，行业匹配权重中位数 "+pct(m.matched)+"。");
}
function render(d){
  const s=d.samples.main,st=s.stats,c=d.coverage,b=s.contrasts.B;
  put("title",s.passed?"融合组达到研究门槛":"持续超额检验未通过");
  field("融合组年化",pct(st.F.cagr));field("相对 V17 年化差（百分点）",delta(st.F.cagr-st.B.cagr));field("胜过 V17",b.wins+" / 10");
  put("summary","相对 V17，月均收益差的 95% 区间为 "+delta(b.interval.low)+" 至 "+delta(b.interval.high)+" 个百分点。折线为月末净值，初始值为 1。");
  chart(s);$("sort").onchange=()=>matrix(s);matrix(s);
  for(const k of "FCDE")$("arm").add(new Option(k+"　"+names[k],k));
  $("arm").onchange=()=>ideas(d,2025);ideas(d,2025);
  put("coverage",c.valid+" 份通过核对，"+c.used+" 份进入评估期信号。按申报机构展示，不归因给个人。");
  d.managers.forEach((m,i)=>$("manager").add(new Option(m.manager,i,false,m.cik===1067983)));
  $("manager").onchange=()=>manager(d.managers[Number($("manager").value)]);$("manager").onchange();
  const effects={C:"企业基本面",D:"机构行为",innovation:"研发与资本开支",macro:"宏观条件",policy:"行政令关注度"};
  table("effects",["移除信息","移除后年化","移除后回撤","保留该项的年化差 / 百分点"],Object.entries(effects).map(([k,v])=>{
    const x=s.diagnostics["without_"+k];return [v,pct(x.cagr),pct(x.drawdown),delta(st.F.cagr-x.cagr)];
  }));
  put("hash","结果摘要 SHA-256　"+d.signature);$("message").hidden=true;$("work").hidden=false;
}
fetch("/api/intelligence").then(r=>{if(!r.ok)throw Error();return r.json()}).then(render)
 .catch(()=>put("message","未能读取研究档案，请检查结果摘要。"));
