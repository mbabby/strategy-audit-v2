"use strict";
const el = id => document.getElementById(id);
const fmt = (x,n=4) => x == null ? "—" : x.toFixed(n);
const sign = (x,n=4) => (x>0?"+":"")+fmt(x,n);
const names = {A:"纯财务",B:"直接预测",C:"屏蔽反馈",D:"真实反馈",E:"打乱反馈"};
const checks = {coverage:"覆盖 ≥ 38 家",search:"胜 C ≥ 3%",direct:"胜 B ≥ 3%",financial:"胜 A",placebo:"胜 E",years:"胜 C ≥ 3 年",targets:"单项恶化 ≤ 5%"};
const verdict = {supported:"支持",unclear:"不明确",contradicted:"矛盾"};
function node(host,tag,text,cls=""){
  const e=document.createElement(tag);
  if(text!=null) e.textContent=text;
  if(cls) e.className=cls;
  host.append(e);
  return e;
}
function table(id,fields,rows){
  const host=el(id);
  host.replaceChildren();
  const t=node(host,"table");
  const hdr=node(node(t,"thead"),"tr");
  fields.forEach(f=>node(hdr,"th",f));
  const body=node(t,"tbody");
  rows.forEach(r=>{
    const tr=node(body,"tr",null,r[0].startsWith("D ")?"active":"");
    r.forEach(x=>node(tr,"td",x));
  });
}
function show(r){
  const delta=(r.loss.D/r.loss.C-1)*100;
  el("change").textContent=sign(delta,2)+"%";
  el("decision").textContent=(r.ready_for_review?"通过历史筛选，待复核":"未通过晋级条件")+"　·　"+r.wins+" / 4 年胜过 C";
  const max=Math.max(.00001,...r.folds.map(f=>Math.abs(f.loss.D-f.loss.C)));
  for(const f of r.folds){
    const d=f.loss.D-f.loss.C;
    const row=node(el("annual"),"div",null,"year");
    node(row,"span",f.year);
    const bar=node(node(row,"div"),"i",null,d>0?"bad":"");
    bar.style.width=49*Math.abs(d)/max+"%";
    bar.style[d>0?"left":"right"]="50%";
    node(row,"span",sign(d));
    el("period").add(new Option(f.year,f.year));
  }
  function scores(){
    const f=r.folds.find(v=>String(v.year)===el("period").value)||r;
    el("coverage").textContent=f.n+" / "+(f===r?40:10)+" 家有可比结果　·　观察期只切换表格，晋级仍按四年判定";
    table("scores",["组别","综合误差","收入增长","营业利润率变化","自由现金流变化","三次综合误差"],
      Object.keys(names).map(a=>[a+" "+names[a],fmt(f.loss[a]),...f.mae[a].map(x=>fmt(x/100,2)),a==="A"?"确定值":f.repeats[a].map(x=>fmt(x)).join("　")]));
  }
  scores();
  el("period").onchange=scores;
  for(const k in checks){
    const ok=r.gates[k];
    node(el("checks"),"span",(ok?"✓ ":"× ")+checks[k],ok?"":"bad");
  }
  function range(arr){return "["+sign(Math.min(...arr))+", "+sign(Math.max(...arr))+"]";}
  el("sensitivity").textContent="D − C　逐年剔除 "+range(r.leave_year_out)+"　逐家公司剔除 "+range(Object.values(r.leave_company_out))+"　计入全部缺失值的可能范围 "+range(r.missing_bounds);
  function trace(){
    const t=r.trace.find(x=>x.arm===el("arm").value&&x.generation===Number(el("generation").value));
    el("methods").textContent=t.year+" 年开发批次　·　"+t.memory+" 条过往记录　·　"+t.n+" 家参与选择　·　父代误差 "+fmt(t.loss[0])+(t.identical!=null?"　·　打乱后 "+t.identical+" 条标签组合碰巧相同":"");
    const labels={wrong_way:"方向错",overshoot:"过大",unchanged:"未改",tie:"持平",helped:"改善",hidden:"屏蔽"};
    const tags=xs=>xs.map(v=>labels[v]||v).join(" · ");
    table("memory",["申报编号","已兑现日","模型所见","实际标签","反馈来源"],t.examples.map(x=>[x.acc,x.reported,tags(x.seen.outcome),tags(x.actual_tags),x.source_acc||"—"]));
    el("proposals").replaceChildren();
    ["first","second"].forEach((key,i)=>{
      const x=t.proposals[key],ok=t.selected===i+1;
      const box=node(el("proposals"),"article",null,ok?"chosen":"");
      node(box,"h3","候选 "+(i+1)+"　"+fmt(t.loss[i+1])+"　"+(ok?"保留":t.loss[i+1]==null?"无效":"淘汰"));
      node(box,"strong",x.instruction);
      node(box,"p","假设　"+x.hypothesis);
      node(box,"p","反例　"+x.falsifier);
    });
    el("retained").textContent=(t.selected?"通过候选 "+t.selected:"保留父代")+"　·　生效规则 "+t.next.length+" 条　·　最近更新 "+(t.ancestor?"第 "+t.ancestor+" 代":"初始方法");
  }
  el("arm").onchange=el("generation").onchange=trace;
  trace();
  r.cases.forEach((x,i)=>el("issuer").add(new Option(x.year+" · "+x.name,i)));
  function company(){
    const x=r.cases[Number(el("issuer").value)],j=Number(el("rep").value);
    el("caseid").textContent=x.acc+"　·　披露 "+x.filed+"　·　结果 "+(x.reported||"缺失")+"　·　三次平均 D − C "+(x.delta==null?"—":sign(x.delta));
    const rows=Object.keys(names).map(a=>{
      const claim=x.claims[a]?.[j];
      return [a+" "+names[a],...x.points[a][j].map(v=>fmt(v/100,2)),claim?claim.pos+" / "+claim.neg:"—",verdict[claim?.review]||"—"];
    });
    rows.push(["实际值",...(x.actual||[null,null,null]).map(v=>v==null?"—":fmt(v/100,2)),"—","—"]);
    table("points",["方法","收入增长","营业利润率变化","自由现金流变化","正 / 反","引文抽查"],rows);
    for(const a of "BCDE") node(el("points"),"p",a+"　"+x.claims[a][j].driver);
  }
  el("issuer").onchange=el("rep").onchange=company;
  company();
  el("cost").textContent=r.model+"　·　"+r.calls+" 批　·　输入 "+r.tokens.input_tokens.toLocaleString()+" / 输出 "+r.tokens.output_tokens.toLocaleString()+" tokens　·　同模型匿名引文抽查 "+Object.keys(verdict).map(k=>verdict[k]+" "+(r.review[k]||0)).join("，");
  el("status").hidden=true;
  el("report").hidden=false;
}
fetch("/api/learn").then(res=>{
  if(!res.ok) throw Error("archive");
  return res.json();
}).then(show).catch(()=>{el("status").textContent="无法完成复核，请检查 V24 归档和本机服务。";});
