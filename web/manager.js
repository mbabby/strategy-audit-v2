"use strict";
const $=id=>document.getElementById(id);
const pct=v=>(100*v).toFixed(2)+"%", pp=v=>(100*v).toFixed(2)+" 个百分点";
const fmt=v=>v.toFixed(4), pts=v=>(v/100).toFixed(2);
const names={numeric:"纯财务模型","6.3-direct":"GPT-6.3 · 直接","6.3-challenge":"GPT-6.3 · 反证",
             "6.2-direct":"GPT-6.2 · 直接","6.2-challenge":"GPT-6.2 · 反证"};
const reasons={wrong_way:"方向错误",overshoot:"修正过度",unchanged:"保留基线",tie:"误差相同",helped:"改善",unresolved:"缺少结果"};
const targets=["收入增长","营业利润率变化","自由现金流变化 / 资产"];
const add=(parent,tag,value)=>{const e=document.createElement(tag);e.textContent=value;parent.append(e);return e;};
function table(id,heads,rows,focus){
  const box=$(id);box.replaceChildren();
  const t=add(box,"table",""), head=t.createTHead().insertRow();
  heads.forEach(x=>add(head,"th",x));
  const body=t.createTBody();
  rows.forEach(r=>{const tr=body.insertRow(); if(r[0]===focus) tr.className="focus";
    r.forEach(v=>add(tr,"td",v));});
}
function options(id,map,action){
  $(id).replaceChildren();
  for(const [value,label] of Object.entries(map)) $(id).add(new Option(label,value));
  $(id).onchange=action;
}
function render(d){
  const {risk,horizons}=d.portfolio,primary=d.tests[d.primary], direct=d.tests["6.3-direct"];
  $("status").textContent="10 轮 · 100 家公司 · 400 份模型预测 · 评分覆盖 "+d.n+"%　/　研究语义与自主学习尚未验收，暂不计算总分";
  $("headline").textContent="6.3 直接预测，误差降低 "+pct(-direct.delta/d.scores.numeric.loss);
  $("verdict").textContent="最佳组由事后比较得出。预设的 6.3 反证组赢了 "+primary.wins+" 轮，结果覆盖未达到 95%。两种模型下，强制反证都增加了平均误差。";
  const cards=[
    ["投资收益","investment",pct(horizons[36].v19),"V19 三年期均值 · SPY "+pct(horizons[36].spy)],
    ["风险管理","risk",pct(risk.v17.drawdown),"V17 历史最大回撤 · V16 "+pct(risk.v16.drawdown)],
    ["企业预测","prediction",primary.wins+" / 10 轮","预设反证组胜过纯财务模型"],
    ["研究质量","research","800 条引用","编号均有效 · 语义支持待核实"],
    ["自主学习","learning","未验证","已记录错误 · 未改写研究规则"],
    ["稳定与泛化","generalization",d.splits.reserved+" 家预留","历史候选 · 前瞻企业结果 0 份"]
  ];
  for(const [name,key,v,note] of cards){
    const card=add($("cards"),"article","");card.className="panel";
    add(card,"small","权重 "+d.weights[key]+"%");add(card,"span",name);add(card,"b",v);add(card,"p",note);
  }
  function scores(){
    const selected=$("period").value, r=d.rounds.find(x=>String(x.year)===selected);
    table("scores",["研究组","收入增长","利润率变化","现金流变化 / 资产","综合误差","相对基线"],
      Object.keys(names).map(k=>{
        const v=d.scores[k], a=r?r.mae[k]:v.mae, loss=r?r.losses[k]:v.loss;
        return [names[k],...a.map(pts),fmt(loss),k==="numeric"?"—":pct(loss/(r?r.losses.numeric:d.scores.numeric.loss)-1)];
      }),names[d.primary]);
    [...$("annual").children].forEach((e,i)=>e.setAttribute("aria-pressed",String(d.rounds[i]===r)));
    $("yearstat").textContent=r?r.year+" 年核验 "+r.n+" 家 · 直接组误差 "+fmt(r.losses["6.3-direct"])+" · 基线 "+fmt(r.losses.numeric):
      "十轮等权 · 直接组 "+direct.wins+" 胜 · 反证组 "+primary.wins+" 胜";
  }
  options("period",{all:"全部年份",...Object.fromEntries(d.rounds.map(r=>["y"+r.year,r.year+" 年"]))},scores);
  const sizes=d.rounds.map(r=>-r.effects["6.3-direct"]/r.losses.numeric);
  d.rounds.forEach((r,i)=>{
    $("period").options[i+1].value=r.year;
    const b=add($("annual"),"button",""),bar=add(b,"i","");
    bar.style.height=Math.max(2,Math.abs(sizes[i])*66/Math.max(...sizes.map(Math.abs)))+"px";
    if(sizes[i]<0)bar.style.background="#ff977b";
    add(b,"span",r.year); b.title=r.year+" · "+pct(sizes[i]);b.onclick=()=>{$("period").value=r.year;scores();};
  });
  scores();
  const range=a=>a.map(fmt).join(" 至 ");
  table("effects",["十轮配对比较","综合误差差值","95% 区间","缺失边界"],
    [["model","6.3 减 6.2"],["method","反证减直接"],["interaction","两模型的方法效果之差"]].map(([k,name])=>{
      const t=d.tests[k];return [name,fmt(t.delta),range([t.low,t.high]),range(d.stress.bounds[k])];
    }));
  function inspect(){
    const r=d.cases.find(x=>x.acc===$("issuer").value);
    if(!r){$("premise").textContent="没有匹配记录";["details","source","reason"].forEach(k=>$(k).replaceChildren());return;}
    const a=r.arms[$("arm").value], base=r.arms.numeric.point;
    $("premise").textContent=a.driver;
    $("source").textContent="SIC "+r.industry+" · "+r.acc+" · 正向与风险摘录所在章节 "+a.pos.section+" / "+a.neg.section;
    table("details",["预测项目（百分点）","财务基线","模型预测","实际","修正结果"],
      targets.map((t,j)=>[t,pts(base[j]),pts(a.point[j]),r.actual?pts(r.actual[j]):"—",r.actual?reasons[a.reasons[j]]:reasons.unresolved]));
    const missing={sales:"收入",cashflow:"现金流",operating:"营业利润",no_next_filing:"下一份年报",invalid_level:"有效口径"};
    $("reason").textContent=r.reported?"下一份年报披露于 "+r.reported+"。方向错误与修正过度均相对财务基线判断。":
      "未计分 · 归档缺少"+d.stress.gaps[r.acc].reason.map(k=>missing[k]).join("、");
  }
  function filter(){
    const k=$("kind").value;
    $("issuer").replaceChildren();
    d.cases.filter(r=>k==="all"||(r.actual?r.arms[$("arm").value].reasons.includes(k):k==="unresolved"))
      .forEach(r=>$("issuer").add(new Option(r.filed+" · "+r.name,r.acc)));
    $("issuer").onchange=inspect;inspect();
  }
  options("arm",Object.fromEntries(Object.entries(names).slice(1)),filter);
  options("kind",{all:"全部结果",...reasons},filter);filter();
  function showPortfolio(){
    const x=horizons[$("months").value];
    $("portfolio").textContent="累计净收益均值　V19 "+pct(x.v19)+"　V21 "+pct(x.v21)+"　SPY "+pct(x.spy)+"　 /　V21 缺行情 "+x.missing+" 次，退出未确认 "+x.unresolved+" 次";
    table("pairs",["比较项","历史组合对照","平均差值"],[
      ["选股","质量折价组减可估值池等权",pp(x.selection)],["估值","固定折价组减同日同预算对照",pp(x.valuation)],
      ["等待与仓位","配对预算组减直接买入",pp(x.timing)],["持仓权重","V21 减 V19",pp(x.sizing)]]);
  }
  options("months",{"1":"1 个月","3":"3 个月","12":"12 个月","36":"36 个月"},showPortfolio);
  $("months").value="36";showPortfolio();
  table("risk",["组合","年化收益","最大回撤","最长未收复天数","年换手倍数"],
    [["v16","V16"],["v17","V17"],["front","动态被动基准"]].map(([k,n])=>[n,pct(risk[k].cagr),pct(risk[k].drawdown),risk[k].underwater,risk[k].turnover.toFixed(2)]));
  $("paper").textContent=d.paper.error?"前瞻账本校验失败，已停止展示。":d.paper.v16?
    ["v16","v17"].map(k=>k.toUpperCase()+" 截至 "+d.paper[k].end+" · "+d.paper[k].n+" 天 · 净值 "+d.paper[k].nav.toFixed(4)).join("　 /　 "):"未绑定本地前瞻账本";
  $("content").hidden=false;
}
fetch("/api/manager").then(r=>{if(!r.ok)throw Error();return r.json();}).then(render)
.catch(()=>{$("status").textContent="无法核实研究结果，请运行 python3 run.py manager audit";});
