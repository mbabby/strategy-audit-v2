"use strict";
const get = k => document.getElementById(k);
function el(root,tag,text,cls) {
  const n=document.createElement(tag);
  if (text!==undefined) n.textContent=text;
  if (cls) n.className=cls;
  root.append(n);
  return n;
}
const bp = x => (x>0?"+":"")+(x*10000).toFixed(1);
const pct = x => (x*100).toFixed(2)+"%";
const labels = {control:"对照组",learning:"学习组"};
const failures = {mutation:"无效或重复修改",walk_forward:"当轮验证",holdout:"留出期超额",single:"强单因子",
  industry_beta:"行业与风险匹配",cost:"双倍成本",delay:"延迟一天",exit:"退出压力或成交缺口",
  multiplicity:"多重检验",coverage:"样本覆盖"};
const fields = {momentum:"中期动量",noise:"波动",gap:"隔夜缺口",bounce:"近月表现",
  high:"收盘与高点比",cash:"现金比",equity:"权益比",volume:"相对成交量"};
const ops = {mean:"平均值",product:"乘积",weakest:"较小值"};
function formula(rule) {
  return [rule.first,rule.second].map(e=>{
    const [direction,key]=e.split("_");
    return fields[key]+(direction==="high"?"↑":"↓");
  }).join("、")+"　取"+ops[rule.op];
}
function statistic(id,value,hint) {
  const block=el(get(id),"div");
  el(block,"b",value);
  el(block,"span",hint);
}
function render(d) {
  if (!d.overall) {
    get("status").textContent="尚无本地实验。运行 python3 run.py evolve build 和 python3 run.py evolve run 后查看。";
    return;
  }
  get("status").hidden=true;
  get("work").hidden=false;
  const a=d.overall, c=d.coverage;
  statistic("effect",bp(a.difference),"学习组减对照组 · 基点");
  const mean=d.comparison.reduce((sum,row)=>sum+row.holdout.learning,0)/d.comparison.length;
  statistic("effect",bp(mean-a.seed),"学习组减原始因子 · 基点");
  statistic("effect",a.passed+" / "+d.trials.length,"通过全部检验");
  const chart=get("chart");
  el(chart,"small","2023–25 年共同留出期　/　各轮学习增益（基点）");
  const scale=Math.max(1e-6,...d.comparison.map(t=>Math.abs(t.holdout.difference)));
  for (const r of d.comparison) {
    const v=r.holdout.difference;
    const line=el(chart,"div",undefined,"line");
    el(line,"span","第 "+r.g+" 轮");
    const b=el(el(line,"i"),"em");
    b.style.width=Math.abs(v)*50/scale+"%";
    b.style.left=(v>0?50:50+v*50/scale)+"%";
    b.style.background=v>0?"#71e1b9":"#f3aa84";
    el(line,"output",bp(v));
  }
  el(chart,"p","综合差值的 95% 区间为 "+a.interval.map(bp).join(" 至 ")+" 基点。三轮共享 34 个月，仅作回顾检验。");
  for (const [value,label] of [[c.issuers,"匹配公司"],[c.records.toLocaleString(),"匹配财报"],
    [pct(c.mean_price),"月均价量覆盖"],[pct(c.mean_joint),"月均共同覆盖"]]) statistic("numbers",value,label);
  get("quality").textContent="最低单月价量覆盖 "+pct(c.min_price)+"，同时有可用财报的比例最低为 "+pct(c.min_joint)+"。门槛分别为 95% 和 80%。";
  get("issues").textContent=c.months+" 个月中，"+c.joint.toLocaleString()+" 个股票月可用于两组比较。缺买价 "+c.cash+" 次，现金收购 "+c.merger+" 次，未确认退出 "+c.unresolved+" 次。";
  get("proof").textContent="仅供研究　·　冻结指纹 "+d.frozen+"　·　复算指纹 "+d.signature;
  const body=get("table").tBodies[0];
  function fill() {
    body.replaceChildren();
    const gen=Number(get("stage").value),arm=get("arm").value;
    const rows=d.trials.filter(r=>r.g===gen && (arm==="both"||r.arm===arm));
    for (const r of rows) {
      const h=d.proposals[gen-1][r.arm][r.slot];
      const row=el(body,"tr");
      el(row,"td",labels[r.arm]);
      el(el(row,"td"),"button",r.slot+"　"+h.proposal.title);
      for (const key of ["development","excess","improvement","single","matched","double"])
        el(row,"td",bp(r[key]),r[key]>0?"good":"bad");
      el(row,"td",r.failed.length?"未通过":"通过",r.failed.length?"bad":"good");
      row.onclick=()=>{
        for (const t of body.rows) t.classList.toggle("active",t===row);
        const detail=get("detail");
        detail.replaceChildren();
        el(detail,"h3",labels[r.arm]+" / "+r.slot+"　"+h.proposal.title);
        const parent=gen===1?d.parents[r.slot]:d.proposals[gen-2][r.arm][r.slot].rule;
        el(detail,"p","父代公式　"+formula(parent),"hint");
        if (r.arm==="learning") {
          const memory=d.memory[gen-1];
          const diagnostic=memory.scores[r.slot];
          el(detail,"p","上轮反馈（"+memory.period.join("–")+"）　"+(diagnostic.failures.join("、")||"未触发收益警报")+"。相对等权 "+diagnostic.bp.excess+" 基点，相对强单因子 "+diagnostic.bp.single+" 基点。");
        } else {
          el(detail,"p","对照组只收到历史公式，未提供历史收益与失败原因。","hint");
        }
        el(detail,"div",(h.valid?"本轮公式　":"沿用父代　")+formula(h.rule),"fields");
        el(detail,"p",h.proposal.change);
        el(detail,"p","反证条件　"+h.proposal.falsifier);
        el(detail,"p","延迟一日 "+bp(r.delayed)+"　缺价按全损 "+bp(r.adverse)+"　校正 p 值 "+r.adjusted_p.toFixed(4),"hint");
        if (r.failed.length) el(detail,"div","未通过　"+r.failed.map(k=>failures[k]).join("、"),"record");
      };
    }
    const index=rows.findIndex(r=>r.arm==="learning");
    if (body.rows[0]) body.rows[Math.max(index,0)].click();
  }
  get("stage").onchange=fill;
  get("arm").onchange=fill;
  fill();
}
fetch("/api/evolve",{cache:"no-store"}).then(r=>{
  if (!r.ok) throw Error();
  return r.json();
}).then(render).catch(()=>{
  get("work").hidden=true;
  get("status").hidden=false;
  get("status").textContent="读取失败，请运行 python3 run.py evolve verify 检查档案。";
});
