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
const names={spy:"SPY",legacy:"V19 质量估值",trailing:"历史现金流",forecast:"预测现金流",moat:"加入护城河",guard:"过滤风险",gate:"机会门槛",matched:"同预算对照",adaptive:"自适应配置"};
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
function show(d,h){
  const {stats,tests,passed}=d.metrics[h];
  const t=head("results",["组合","平均累计","最差一批","主动比例","双倍成本","延迟一天","退出全损"]);
  for(const [key,label] of Object.entries(names)){
    const row=t.insertRow();
    for(const x of [label,...["net","worst","active","stress","delay","loss"].map(k=>pct(stats[key][k]))])row.insertCell().textContent=x;
  }
  const a=tests.adaptive_spy;
  put("reason",(passed?"通过":"未通过")+"检验　·　相对 SPY "+points(a.gap)+" 个百分点，分块重采样 95% 区间为 "+points(a.low)+" 至 "+points(a.high)+"。十轮中胜出 "+a.wins+" 轮、持平 "+a.ties+" 轮。未确认退出 "+stats.adaptive.unresolved+" 笔。");
  $("timeline").replaceChildren();
  for(const y of d.rounds.filter(x=>x.h===h)){
    const b=button($("timeline"),"第 "+y.round+" 轮",()=>put("round",y.first+" 至 "+y.last_entry+" 起投　·　训练对数 "+y.fit_n+"　·　已到期 "+y.n+" 批　·　自适应 "+pct(y.adaptive)+"　/　SPY "+pct(y.spy)));
    add(b,"b",y.enable?"允许选股":"只持指数");
    if(y.round===10)b.click();
  }
}
async function search(event){
  if(event)event.preventDefault();
  $("details").replaceChildren();put("evidence","");put("company","正在读取历史面板…");
  const ticker=$("ticker").value.toUpperCase().trim();
  if(!/^[A-Z0-9.-]{1,20}$/.test(ticker))return put("company","请使用历史股票代码。");
  try{
    const response=await fetch("/api/earning/"+ticker+"/"+$("asof").value);
    if(!response.ok)throw Error();
    const x=await response.json();
    if(x.status==="unavailable")return put("company",x.signal+"　无可复核的财报与行情组合");
    put("company",x.name+"　·　"+x.signal+"　·　"+(x.blocked?"触发预警":x.in_gate?"通过机会门槛":"未入选"));
    fact("details","预测自由现金流 · 亿美元",(x.pred/1e8).toFixed(2));
    fact("details","护城河证据",x.moat+" / 4");
    fact("details","恶化风险分数",x.risk.toFixed(2));
    fact("details","上年现金流 · 亿美元",(x.flow/1e8).toFixed(2));
    fact("details","预测现金流收益率",pct(x.forecast_yield));
    fact("details","机会门槛",pct(x.hurdle));
    const flags={erosion:"利润率下降",contraction:"收入收缩",debt:"权益缓冲薄弱",liquidity:"流动性",cash:"现金流恶化",accrual:"盈利兑现",loss:"亏损"};
    put("evidence","模型截止 "+x.model+"　·　申报 "+x.filed+"　·　风险线索 "+(x.flags.map(k=>flags[k]).join("、")||"无")+"　·　机会门槛组，未应用年度开关　");
    add($("evidence"),"a","原始年报 ↗").href="https://www.sec.gov/Archives/edgar/data/"+x.cik+"/"+x.acc.replaceAll("-","")+"/"+x.acc+"-index.html";
  }catch{put("company","无法加载这一天的历史记录。")}
}
async function start(){
  const response=await fetch("/api/earning");
  if(!response.ok)throw Error();
  const d=await response.json(),v=d.validation,m=v.metrics;
  for(const [label,x] of [["企业",d.firms],["可核对年报",m.all.n],["缺失后续结果",v.missing]])add(add($("numbers"),"span",label),"b",x);
  for(const [k,label] of [["flagged","预警组"],["clear","未预警组"]]){
    const g=add($("risk"),"div","");
    add(g,"b",pct(m[k].frequency));add(g,"span","　"+label+"　"+m[k].missed+" / "+m[k].n);
    add(g,"i","").style.width=m[k].frequency*100+"%";
  }
  fact("signals","模型平均绝对误差",pct(m.all.mae));
  fact("signals","沿用上一年",pct(m.all.naive));
  fact("signals","近年中位数",pct(m.all.typical));
  put("prediction","护城河证据至少两项时，现金流恶化比例为 "+pct(m.strong.frequency)+"，不足两项时为 "+pct(m.weak.frequency)+"。均为历史关联。");
  for(const h of [1,3,12,36])button($("period"),h+" 个月",()=>show(d,h));
  $("period").lastChild.click();
  const t=head("cases",["股票与出处","事件日期","检查日","当时年报披露日","结果","同行预警"]);
  const status={flag:"预警",clear:"漏报",financial:"金融业排除",missing:"数据不足",stale:"报表过旧","no filing":"无年报",scale:"单位异常"};
  for(const x of v.cases){
    const r=t.insertRow(),link=add(r.insertCell(),"a",x.ticker+" ↗");
    if(x.source.startsWith("https://www.sec.gov/"))link.href=x.source;
    for(const s of [x.event,x.date,x.filed||"—",status[x.status],x.peers?x.peer_flags+" / "+x.peers:"—"])r.insertCell().textContent=s;
  }
  put("caption","事后选取 "+v.cases.length+" 个案例，其中 "+d.cases_in_panel+" 家曾进入可投资数据池。该组不能用于估计全市场命中率。");
  put("hash",(d.local?"本地结果":"公开快照")+"　·　"+d.first+" 至 "+d.end+"　·　SHA-256 "+d.sha);
  $("work").hidden=false;$("message").hidden=true;
  if(d.searchable){$("lookup").hidden=false;$("search").onsubmit=search;await search()}
}
start().catch(()=>put("message","无法核验研究档案，请检查本机数据。"));
