"use strict";
const $=id=>document.getElementById(id),put=(id,s)=>{$(id).textContent=s};
const pct=x=>x==null?"—":(x*100).toFixed(2)+"%",points=x=>(x*100).toFixed(2);
const usd=x=>x==null?"—":"$"+x.toFixed(2);
const names={spy:"SPY",universe:"可估值池等权",yield:"现金流收益率",quality:"质量与估值排序",fixed:"固定折价 25%",learned:"自适应门槛"};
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
function show(data,h){
  const {stats,tests,passed}=data.samples[h],f=stats.learned,t=tests.spy;
  put("window",h+" 个月　/　"+data.first+" 至 "+data.end);
  put("headline",passed?"自适应门槛通过本期检验":"自适应门槛未通过本期检验");
  $("numbers").replaceChildren();
  for(const [title,x] of [["相对 SPY · 百分点",points(t.gap)],["胜过 SPY",t.wins+" / 10"],["平均投入",pct(f.invested)]]){
    add(add($("numbers"),"span",title),"b",x);
  }
  const max=Math.max(...Object.keys(names).map(k=>Math.abs(stats[k].net)),.001);
  const table=$("results");
  table.replaceChildren();$("bars").replaceChildren();
  const header=table.insertRow();
  for(const label of ["组合","平均累计","中位数","最差一批","投入比例","成本翻倍","延迟一天","退出全损"])add(header,"th",label);
  for(const [key,label] of Object.entries(names)){
    const r=stats[key],line=table.insertRow();
    add($("bars"),"span",label);
    const bar=add($("bars"),"i","");
    bar.style.width=Math.abs(r.net)/max*100+"%";
    if(r.net<0)bar.style.background="#ffae9d";
    add($("bars"),"b",pct(r.net));
    for(const cell of [label,...["net","median","worst","invested","stress","delay","loss"].map(k=>pct(r[k]))])
      line.insertCell().textContent=cell;
  }
  put("inference","自适应组相对 SPY 的差值，分块重采样 95% 区间为 "+points(t.low)+" 至 "+points(t.high)+" 个百分点。与按同样日期和预算买入质量组相比，差值为 "+points(tests.matched.gap)+" 个百分点。多月持有期存在重叠。");
  $("timeline").replaceChildren();
  for(const x of data.choices.filter(y=>y.h===h)){
    const y=data.years.find(r=>r.round===x.round&&r.h===h);
    const node=button($("timeline"),"第 "+x.round+" 轮",()=>{
      put("round",y.first+" 至 "+y.last+" 起投　·　可用 "+x.n+" 批"+(x.end?"，最近到期日 "+x.end:"")+"　·　自适应 "+pct(y.learned)+"　/　质量排序 "+pct(y.quality)+"　/　SPY "+pct(y.spy));
    });
    add(node,"b",x.chosen==="full"?"取消门槛":x.chosen==="zero"?"0%":x.chosen+"%");
    if(x.round===10)node.click();
  }
}
function inspect(x){
  const labels={eligible:"通过",wait:"等待",skip:"跳过"};
  const reasons={profit:"盈利",capital:"资本回报",equity:"权益缓冲",durable:"现金流连续性",conversion:"利润兑现"};
  put("company",x.name+"　·　"+x.signal+"　·　"+labels[x.decision]);
  $("facts").replaceChildren();
  for(const [label,value] of [["当日收盘",usd(x.price)],["基准估值 / 股",usd(x.value)],["安全边际",pct(x.margin)],
    ["估值区间",x.low==null?"—":usd(x.low)+" – "+usd(x.high)],["等待价上限",usd(x.ceiling)],["价格隐含年增长",pct(x.implied)],
    ["市盈率",x.pe==null?"—":x.pe.toFixed(1)+" 倍"],["自由现金流收益率",pct(x.yield_fcf)],["非现金资产回报近似",pct(x.roc)]]){
    const box=add($("facts"),"div","");
    add(box,"span",label);add(box,"b",value);
  }
  put("reason",x.decision==="skip"?"未通过 "+(x.failures.map(k=>reasons[k]).join("、")||"现金流估值检查"):
    x.decision==="wait"?"质量通过，收盘价仍高于固定折价门槛对应的买价。":
    x.survives?"折现率提高到 12% 后仍有至少 25% 折价。":"基准估值通过，折现率提高到 12% 后折价不足 25%。");
  put("filing","财年 "+x.period+"　·　申报 "+x.filed+"　·　"+(x.alternative?"含替代现金流科目":"标准现金流科目")+"　·　");
  const link=add($("filing"),"a","SEC "+x.accession+" ↗");
  link.href="https://www.sec.gov/Archives/edgar/data/"+x.cik+"/"+x.accession.replaceAll("-","")+"/"+x.accession+"-index.html";
}
async function start(){
  const response=await fetch("/api/value");
  if(!response.ok)throw Error();
  const d=await response.json();
  for(const h of [1,3,12,36])button($("period"),h+" 个月",()=>show(d,h));
  $("period").lastChild.click();
  const cases=$("case");
  for(const x of d.examples)cases.add(new Option(x.ticker+" · "+x.signal));
  cases.onchange=()=>inspect(d.examples[cases.selectedIndex]);
  cases.onchange();
  for(const c of d.cards){
    const box=add($("cards"),"article","");
    const link=add(box,"a",c.author+" · "+c.title+" ↗");
    if(c.url.startsWith("https://"))link.href=c.url;
    add(box,"h3",c.idea);add(box,"p",c.proxy);add(box,"p",c.caveat);
  }
  put("hash",(d.local?"本机档案":"公开快照")+"　·　"+d.issuers+" 家企业　/　"+d.reports+" 份年报　·　SHA-256 "+d.sha);
  $("work").hidden=false;$("message").hidden=true;
}
start().catch(()=>put("message","无法核对 V19 档案，请检查本地数据和公开快照。"));
