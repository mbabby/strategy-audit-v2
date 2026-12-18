"use strict";
const el=id=>document.getElementById(id);
const fmt=(x,n=4)=>x==null?"—":x.toFixed(n);
const sign=(x,n=4)=>x==null?"—":(x>0?"+":"")+fmt(x,n);
const names={A:"纯财务",B:"直接预测",C:"误差学习",D:"经济归因",E:"打乱归因"};
const targets={sales:"收入增长",margin:"营业利润率变化",fcf:"自由现金流变化"};
const flags={profit:"营业盈利",loss:"营业亏损",rapid:"收入增长超过 10%",slump:"收入下降",sales_down:"收入下降",sales_up:"收入增长",erosion:"利润率下降",expansion:"利润率上升",burn:"自由现金流为负",investment:"资本开支占资产至少 5%",release:"资本开支下降",squeeze:"资本开支上升",cash_rise:"经营现金流上升",cash_fall:"经营现金流下降",fcf_rise:"自由现金流上升",fcf_fall:"自由现金流下降",all:"所有样本"};
const actions={half:"修正减半",zero:"取消修正",reverse:"反转修正",up:"增加 1/4 额度",down:"减少 1/4 额度",amplify:"放大至 1.5 倍"};
const channels={scale_up:"收入规模扩大",scale_down:"收入规模收缩",cost_up:"经营成本上升",cost_down:"经营成本下降",ocf_up:"经营现金流上升",ocf_down:"经营现金流下降",capex_up:"资本开支上升",capex_down:"资本开支下降",unknown:"不确定"};
function node(parent,tag,text,cls=""){
  const n=document.createElement(tag);
  if(text!=null)n.textContent=text;
  n.className=cls;
  parent.append(n);
  return n;
}
function table(id,cols,data){
  const host=el(id);
  host.replaceChildren();
  const t=node(host,"table");
  const head=node(node(t,"thead"),"tr");
  cols.forEach(v=>node(head,"th",v));
  const body=node(t,"tbody");
  data.forEach(row=>{
    const tr=node(body,"tr",null,row[0].startsWith("D ")?"active":"");
    row.forEach(x=>node(tr,"td",x));
  });
}
function show(d){
  const arms=Object.keys(d.learning).sort();
  const counts=[36,...[0,1,2].map(i=>arms.reduce((s,a)=>s+d.learning[a].stages[i],0))];
  el("decision").textContent=counts[3]+" / 36 次晋级";
  el("coverage").textContent=d.n+" / 240 家可比　·　"+(d.passed?"通过历史门槛":"未通过历史门槛");
  ["候选评选","初筛通过","复验同向","统计通过"].forEach((s,i)=>{
    const row=node(el("annual"),"div",null,"lane");
    node(row,"span",s);
    node(node(row,"div"),"i").style.width=(counts[i]/36*100)+"%";
    node(row,"strong",counts[i]);
  });
  table("scores",["研究方法",...d.folds.map(f=>f.year+" · "+f.n+" 家"),"五年均值"],
    Object.keys(names).map(a=>[a+" "+names[a],...d.folds.map(f=>fmt(f.loss[a])),fmt(d.loss[a])]));
  const q=d.quality;
  el("quality").textContent="数据复核　·　"+q.test_conflicts+" 家留出公司的收入字段存在多种口径。极端样本 Uranium Energy 收入骤降，放大了利润率误差。仅作敏感性检查，去掉该样本后 A 为 "+fmt(q.drop_max.A)+"，B 为 "+fmt(q.drop_max.B)+"。表中保留原成绩。";
  table("curve",["反馈方式","第一轮","第二轮","第三轮","第四轮","速度变化","加速路径","渠道命中率"],
    arms.map(a=>{
      const l=d.learning[a],v=l.mechanisms.rate;
      return [a+" "+names[a],...l.curve.map(x=>sign(x,5)),sign(l.speed,5),l.positive+" / 3",v==null?"—":fmt(v*100,1)+"%"];
    }));
  arms.forEach(a=>[1,2,3].forEach(i=>el("path").add(new Option(a+i+" · "+names[a],a+i))));
  [1,2,3,4].forEach(i=>el("round").add(new Option("第 "+i+" 轮",i)));
  el("path").value="D1";
  el("round").value="2";
  function trace(){
    const x=d.trace.find(t=>t.path===el("path").value&&t.round===Number(el("round").value));
    el("counts").textContent=x.memory+" 条历史案例　·　"+x.n[0]+" 家初筛　·　"+x.n[1]+" 家复验　·　"+(x.accept?"晋级":"保留父代");
    el("ideas").replaceChildren();
    x.options.forEach((r,i)=>{
      const active=x.chosen===i;
      const box=node(el("ideas"),"article",null,active?"chosen":"");
      node(box,"small","候选 "+(i+1)+"　"+(active?"入选复验":"未入选")+"　初筛改善 "+sign(x.screen_scores[i],5));
      node(box,"h3",flags[r.when]+" · "+targets[r.metric]+" · "+actions[r.action]);
      node(box,"p","假设　"+r.hypothesis);
      node(box,"p","替代解释　"+r.rival);
      node(box,"p","否决条件　"+r.falsifier);
      node(box,"small","预测渠道　"+channels[r.mechanism]+"　·　留出匹配 "+(r.diagnosis.rate==null?"—":r.diagnosis.hits+" / "+r.diagnosis.n));
    });
    const c=x.confirm;
    el("votes").textContent="复验改善 "+sign(c.mean,5)+"　·　受影响企业中 "+c.wins+" / "+c.n+" 家改善　·　单侧 p = "+fmt(c.p,6)+"　·　门槛 "+fmt(d.alpha,6);
  }
  el("path").onchange=el("round").onchange=trace;
  trace();
  d.issuers.forEach((x,i)=>el("firm").add(new Option(x.filed.slice(0,4)+" · "+x.name+(q.flags[x.acc]?" · 待核对":""),i)));
  function firm(){
    const x=d.issuers[Number(el("firm").value)];
    el("firmid").textContent=x.acc+"　·　披露 "+x.filed+"　·　下一份 "+(x.reported||"未定位")+"　·　主要变化 "+(channels[x.channel]||"缺失");
    if(q.flags[x.acc]) el("firmid").textContent+="　·　收入指标口径冲突，需核对年报主表";
    el("bridge").replaceChildren();
    ["收入规模贡献","成本贡献","经营现金流贡献","资本开支贡献"].forEach((name,i)=>{
      const box=node(el("bridge"),"article");
      node(box,"small",name);
      const v=x.bridge?.[i];
      node(box,"b",v==null?"—":sign(v/100,2),v==null?"":v<0?"drop":"gain");
    });
    const rows=[x.features.base,...x.predicted,x.actual].map((z,i)=>[["财务基线","直接预测 1","直接预测 2","直接预测 3","实际结果"][i],...(z?z.map(v=>fmt(v/100,2)):["—","—","—"])]);
    table("outcome",["企业指标",...Object.values(targets)],rows);
  }
  el("firm").onchange=firm;
  firm();
  el("cost").textContent=d.calls+" 批调用　·　72 条提案，按触发条件、指标和动作合并后 "+d.unique+" 种　·　输入 "+d.tokens.input_tokens.toLocaleString()+"，输出 "+d.tokens.output_tokens.toLocaleString()+" tokens";
  el("report").hidden=false;
  el("status").hidden=true;
}
fetch("/api/progress").then(r=>{
  if(!r.ok)throw Error("unverified");
  return r.json();
}).then(show).catch(()=>{el("status").textContent="V25 实验无法复核，请检查本机归档。";});
