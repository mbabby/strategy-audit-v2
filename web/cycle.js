"use strict";
const id = name => document.getElementById(name);
const make = (parent, tag, text) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
};
const fmt = v => v == null ? "—" : v.toFixed(4);
const pct = v => (100*v).toFixed(1)+"%";
const bp = v => (v/100).toFixed(2)+"%";
const label = {R:"连续恢复", M:"混合结果", P:"持续掉队",null:"结果不全"};
const groups = {resources:"采掘能源", machinery:"机械及装备", electronics:"电子仪器", commerce:"商贸餐饮",
  services:"商业服务",health:"医药及技术",networks:"通信公用",consumer:"消费及材料"};
const names = {A:"行业历史频率", B:"仅公司财务", C:"公司与行业", D:"真实反馈", E:"错配反馈", F:"隐藏反馈", L:"线性模型"};
const reason = {no_report:"未匹配年报",fields:"财务口径缺失",thin_peers:"同行不足"};
const verdict = {grounded:"有依据",unclear:"证据不足",contradicted:"矛盾"};
function row(name, cells) {
  const tr = make(id(name).tBodies[0],"tr");
  cells.forEach(v => make(tr,"td",v));
  return tr;
}
function options(name, entries, fn) {
  entries.forEach(([v,t]) => { make(id(name),"option",t).value=v; });
  id(name).onchange=fn;
}
function render(d) {
  const s=d.sensitivity, pairs=s.pairs.CB;
  id("decision").textContent=d.passed?"学习通过复验":"学习未通过复验";
  id("coverage").textContent="8 个行业组 · "+d.cohorts.test+" 家结果可核对 · 覆盖 "+pct(d.cohorts.test/d.firms.length);
  for (const k of ["R","M","P",null]) {
    const n=d.labels[k]??(d.firms.length-d.cohorts.test);
    const lane=make(id("annual"),"div");
    lane.className="lane";
    make(lane,"span",label[k]);
    const bar=make(make(lane,"div"),"i");
    bar.style.width=pct(n/d.firms.length);
    if(!k) bar.style.background="#7792a2";
    make(lane,"strong",n);
  }
  for(const [a,name] of Object.entries(names)){
    row("scores",[a+"　"+name,fmt(d.loss[a]??s.linear),fmt(d.auc[a]??s.all.auc[a])]);
  }
  id("bounds").textContent="加入行业后，"+pairs.industries+" / 8 组误差下降。平均变化 "+fmt(pairs.diff)+
    "，在已知样本内重抽的 95% 区间为 "+pairs.conditional95.map(fmt).join(" 至 ")+
    "。若给缺失企业分别赋予最有利或最不利的结果，完整样本差值范围为 "+pairs.full.map(fmt).join(" 至 ")+"。";
  id("within").textContent="分别计算各行业的两端 AUC 再等权平均。"+["B","C","L"].map(a=>names[a]+" "+fmt(s.same_group[a])).join("，")+"。";
  id("list").textContent="每行业按掉队概率取前 10 家。"+["B","C","L"].map(a=>names[a]+"找到 "+s.review80[a].P+" 家，另有 "+s.review80[a].unknown+" 家未知").join("。")+"。";
  for (const [g,name] of Object.entries(groups)) {
    const z=d.sectors[g], h=s.groups[g];
    const tr=row("sectors",[name,h.n,fmt(z.B),fmt(z.C),fmt(z.C-z.B),h.labels.P??0]);
    tr.cells[4].className=z.C<z.B?"gain":"drop";
  }
  id("counts").textContent=d.trace.length*2+" 条提案，"+d.distinct+" 种不同操作，"+Object.keys(d.checks).length+
    " 种进入复验，"+new Set(Object.values(d.accepted).filter(Boolean)).size+" 种晋级。";
  for(const k of "DEF"){
    const v=d.speeds[k];
    row("speed",[names[k],...v.map(fmt),fmt(v.reduce((a,b)=>a+b)/v.length)]);
  }
  function proposal() {
    const p=id("path").value;
    const t=d.trace.find(x=>x.path===p&&x.round===+id("round").value);
    id("ideas").replaceChildren();
    t.options.forEach((opt,i)=>{
      const block=make(id("ideas"),"article");
      if(i===t.selected)block.className="chosen";
      make(block,"strong",opt.rule+(i===t.selected?"　·　本轮入选":""));
      make(block,"p","学习集误差减少 "+fmt(t.scores[i]));
      for(const [k,v] of [["机制",opt.mechanism],["替代解释",opt.rival],["反证",opt.falsifier]])make(block,"p",k+"　"+v);
    });
    const winner=d.finalists[p],check=d.checks[winner];
    id("gate").textContent="四轮最终候选 "+winner+" 在独立复验中改善 "+check.wins+" / "+check.n+
      " 家，平均误差减少 "+fmt(check.gain)+"，单侧 p = "+fmt(check.p)+(d.accepted[p]?"，通过。":"，未通过。");
  }
  options("path",Object.keys(d.curves).map(k=>[k,k+" "+names[k[0]]]),proposal);
  options("round",[1,2,3,4].map(k=>[k,"第 "+k+" 轮"]),proposal);
  proposal();
  const e=d.secondary;
  id("textscore").textContent=d.evidence.length+" 家有管理层讨论摘录，其中 "+e.n+" 家可评分。原行业预测误差 "+
    fmt(e.loss.C)+"，加入原文后为 "+fmt(e.loss.text)+"。下拉菜单优先展示有摘录的公司。";
  const evidence=new Map(d.evidence.map(x=>[x.acc,x]));
  const firms=d.firms.slice().sort((a,b)=>Number(evidence.has(b.acc))-Number(evidence.has(a.acc))||a.name.localeCompare(b.name));
  function inspect(){
    const f=firms[+id("firm").value], r=evidence.get(f.acc);
    id("firmid").textContent=groups[f.group]+"　 ·　 "+f.filed+"　 ·　 "+f.acc+"　 ·　 "+label[f.label];
    id("case").replaceChildren();
    const left=make(id("case"),"article"),right=make(id("case"),"article");
    make(left,"strong","当时已知　 /　 "+f.peers+" 家同行");
    make(left,"p","收入变化 "+bp(f.features.g)+"，同行 "+bp(f.features.peer_g));
    make(left,"p","营业利润变化 "+bp(f.features.d)+"，同行 "+bp(f.features.peer_d));
    make(left,"p","恢复 · 混合 · 掉队");
    for(const a of ["B","C","D"])make(left,"p",names[a]+"　"+f.prob[a].map(pct).join(" / "));
    make(right,"strong","后续验证　 /　 "+label[f.label]);
    f.follow.forEach((t,j)=>{
      const o=f.outcomes[j];
      make(right,"p","第 "+(j+2)+" 年　"+(o?"收入 "+bp(o[0])+"，营业利润 "+bp(o[1])+"，同行利润 "+bp(o[2]):reason[t.reason]));
      if(t.acc)make(right,"small",t.filed+"　"+t.acc);
    });
    id("quote").replaceChildren();
    if(!r)return;
    const q=make(id("quote"),"article");
    make(q,"strong","经营假设　 /　 Item 7 #"+r.evidence+" · "+verdict[r.review.claim]);
    make(q,"p",r.claim);
    make(q,"strong","替代解释　 /　 "+(r.other?"Item "+r.other.section+" #"+r.counter:"未引用")+" · "+verdict[r.review.rival]);
    make(q,"p",r.rival);
    make(q,"strong","反证条件");
    make(q,"p",r.falsifier);
    make(q,"small","原文组概率权重　"+["R","M","P"].map(k=>label[k]+" "+r.forecast[k]).join(" / "));
    const link=make(make(q,"p"),"a","打开 SEC 原始申报");
    link.href="https://www.sec.gov/Archives/edgar/data/"+f.cik+"/"+f.acc.replaceAll("-","")+"/"+f.acc+"-index.htm";
  }
  options("firm",firms.map((x,i)=>[i,(evidence.has(x.acc)?"含原文研究 · ":"")+x.name]),inspect);
  inspect();
  id("status").hidden=true;
  id("report").hidden=false;
}
fetch("/api/cycle").then(r=>{if(!r.ok)throw Error();return r.json()}).then(render).catch(()=>{
  id("status").textContent="核验失败，已停止展示。请运行 python3 run.py cycle audit 检查归档。";
});
