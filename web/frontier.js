"use strict";
const $=id=>document.getElementById(id);
const name={ai:"AI 经理",front:"动态基准",matched:"风险近邻",random:"随机搜索",anchor:"中性配置",
  "6040":"股债 60/40",spy:"持有 SPY",exposure:"同仓位 SPY",cash:"现金"};
const palette={ai:"#71f3cd",front:"#ffbc74",matched:"#b7adff",random:"#ff9db5"};
let data;
const pct=x=>x==null?"—":(Math.abs(x)<.00005?0:100*x).toFixed(2)+"%";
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
function chart(monthly,group){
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
    const line=svg(root,"polyline",{points:pts,fill:"none",stroke:palette[arm],"stroke-width":arm==="ai"?2.7:1.7});
    svg(line,"title",{},name[arm]+" "+dec(seq[i].at(-1)));
    const l=add($("keys"),"span");
    add(l,"i",undefined,"dot").style.background=palette[arm];l.append(name[arm]+" "+dec(seq[i].at(-1)));
  });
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
function matrix(){
  const isMain=$("period").value==="main",s=data.samples[$("period").value].stats;
  rows("matrix",["方案","累计收益",isMain?"年化收益":"交易日","最大回撤","年化波动","日尾部损失","夏普","平均仓位"],
    ["ai","front","matched","random","anchor","6040","spy","exposure","cash"].map(k=>{
      const v=s[k];return [name[k],pct(v.total),isMain?pct(v.cagr):v.days,pct(v.drawdown),pct(v.vol),pct(v.tail),dec(v.sharpe),pct(v.exposure)];
    }));
}
function hero(){
  const s=data.samples.main,k=$("against").value,v=s.checks[k],ci=v.monthly;
  $("window").textContent=s.first+" — "+s.last+"　 /　 相对"+name[k];
  $("title").textContent=s.passed?"通过全部历史检查":"持续超额收益尚未得到验证";
  $("numbers").replaceChildren();
  item($("numbers"),"AI 年化净收益",pct(s.stats.ai.cagr));
  item($("numbers"),"年化差 · 百分点",pp(v.deltas.cagr));
  item($("numbers"),"胜出年份",v.wins+" / 10");
  $("summary").textContent="月均差 "+dec(ci.mean*10000)+" 基点，95% 区间为 "+dec(ci.low*10000)+" 至 "+dec(ci.high*10000)+" 基点。最终判断同时要求跑赢三组对照。";
  chart(s.monthly,["ai",k]);
  $("checkText").textContent="相对"+name[k]+"，完整十年。三项风险上限为波动 12%、回撤 20%、尾损 1.8%。";
  const labels={growth:"年化净收益更高",years:"至少 7 年胜出",halves:"前后五年均胜出",confidence:"月均差区间下界大于零",double_cost:"双倍成本仍胜出",delay:"延迟一天仍胜出",risk:"实际风险在预算内"};
  rows("checks",["设定条件","结果"],Object.entries(labels).map(([id,label])=>[label,v.checks[id]?"通过":"未通过"]));
}
function scatter(){
  const r=data.rounds[Number($("year").value)],opt=$("pick"),root=$("map");
  const m={...r.passive,ai:r.ai},values=Object.values(m);
  opt.replaceChildren();root.replaceChildren();
  const max=Math.max(.01,...values.map(v=>v.drawdown)),floor=Math.min(0,...values.map(v=>v.cagr)),roof=Math.max(.01,...values.map(v=>v.cagr));
  const x=v=>60+606*v/max,y=v=>258-231*(v-floor)/(roof-floor);
  for(let i=0;i<=4;i++){
    const z=floor+(roof-floor)*i/4;
    svg(root,"line",{x1:60,x2:668,y1:y(z),y2:y(z),stroke:"#dae5ea"});
    svg(root,"text",{x:1,y:y(z)+4,fill:"#587080","font-size":12},pct(z));
    svg(root,"text",{x:x(max*i/4),y:282,fill:"#587080","font-size":12,"text-anchor":"middle"},pct(max*i/4));
  }
  const better=Object.values(r.passive).filter(v=>v.cagr>r.ai.cagr&&["vol","tail","drawdown"].every(k=>v[k]<=r.ai[k]));
  $("cutoff").textContent="截至 "+r.train_end+"　/　"+r.feasible+" 项符合风险限制";
  $("dominance").textContent=better.length?"训练期有 "+better.length+" 个被动方案收益更高，三项风险均未增加。":"训练期未找到收益更高且三项风险均不增加的被动方案。";
  function inspect(k){
    const v=m[k];opt.value=k;$("point").replaceChildren();
    for(const [label,value] of Object.entries({"年化净收益":v.cagr,"最大回撤":v.drawdown,"年化波动":v.vol,"日尾部损失":v.tail})){
      const row=add($("point"),"div",undefined,"bar");add(row,"span",label);add(row,"b",pct(value));
    }
  }
  for(const k of Object.keys(m)){
    add(opt,"option",k==="ai"?"AI 入选组合":k+(k===r.front?" · 主基准":"")+(k===r.matched?" · 风险近邻":"")).value=k;
  }
  for(const k of [...Object.keys(r.passive).filter(v=>v!==r.front),r.front,"ai"]){
    const v=m[k],color=k==="ai"?"#0a9a75":k===r.front?"#de812f":r.curve.includes(k)?"#214863":"#fff";
    const circle=svg(root,"circle",{cx:x(v.drawdown),cy:y(v.cagr),r:k==="ai"||k===r.front?7:4,fill:color,stroke:color==="#fff"?"#92aab7":"#fff"});
    svg(circle,"title",{},k+" · "+pct(v.cagr));circle.onclick=()=>inspect(k);
  }
  opt.onchange=()=>inspect(opt.value);inspect("ai");
}
function show(){
  if(data.published)document.querySelector(".mast small").textContent+="　/　公开实验快照";
  const main=data.samples.main,a=main.annual,e=main.attribution.rate;
  const labels={allocation:"资产配置",selection:"类内选择",timing:"择时",sizing:"仓位管理",anchor_gap:"中性配置相对动态基准",total:"AI 相对动态基准"};
  for(const [key,label] of Object.entries(labels)){
    const row=add($("effects"),"div",undefined,"bar");
    row.style.cssText="padding:8px 0;border-bottom:1px solid #e4eaed";
    add(row,"span",label);add(row,"b",pp(e[key]),e[key]>0?"pos":"neg");
  }
  $("bridge").textContent="中性配置按四类等权，总仓位 80%。对数收益贡献可相加，与上方复合年化差的计算方式不同。";
  data.rounds.forEach((r,i)=>add($("year"),"option",r.year+" 年决策").value=i);
  $("year").value=String(data.rounds.length-1);
  rows("years",["年份","主基准配置","风险近邻配置","AI 经理","动态基准","风险近邻","随机搜索","相对主基准"],data.rounds.map(r=>{
    const y=r.year;return [y,r.front,r.matched,...["ai","front","matched","random"].map(k=>pct(a[k][y])),pp(a.ai[y]-a.front[y])];
  }));
  const c=data.samples.crypto.stats;
  $("crypto").textContent="BTC 与 ETH · 2019–2025 年，按自然日年化。AI "+pct(c.ai.cagr)+"，同仓位等权 "+pct(c.matched.cagr)+"，满仓等权 "+pct(c.equal.cagr)+"。";
  const t=data.stocks;
  $("stocks").textContent=t?.months?.length?"历史成分股 · "+t.months.length+" 个可用月份。排名前 10% 月均 "+pct(t.summary.ai.mean)+"，同池等权 "+pct(t.summary.equal.mean)+"。":"尚未载入 V13 历史个股面板。";
  $("hash").textContent=(data.published?"公开实验快照　":"本机复算指纹　")+data.signature;
  $("period").onchange=matrix;$("year").onchange=scatter;$("against").onchange=hero;
  hero();scatter();matrix();$("status").hidden=true;$("work").hidden=false;
}
fetch("/api/frontier").then(r=>{if(!r.ok)throw Error();return r.json()}).then(v=>{
  if(!v.samples){$("status").textContent="请先运行 python3 run.py frontier build 和 python3 run.py frontier run。";return;}
  data=v;show();
}).catch(()=>{$("status").textContent="档案读取失败，请运行 python3 run.py frontier verify 核对。";});
