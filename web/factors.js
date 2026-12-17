"use strict";
const get = id => document.getElementById(id);
const el = (root, tag, text, cls) => {
  const n = document.createElement(tag);
  if (text !== undefined) n.textContent = text;
  if (cls) n.className = cls;
  root.append(n);
  return n;
};
const pct = x => (100*x).toFixed(1)+"%";
const bp = x => (x > 0 ? "+" : "")+(10000*x).toFixed(1);
const labels = {cash:"现金资产比",equity:"权益资产比",momentum:"中期动量",bounce:"近月涨幅",
  noise:"日收益波动",volume:"相对成交量",gap:"隔夜收益",high:"距高点比率"};
const ops = {weakest:"较小值",mean:"平均值",product:"乘积"};
function render(d) {
  if (!d.summary) {
    get("status").textContent = "尚无本机实验。完成数据中心建库后，运行 python3 run.py factors build 和 python3 run.py factors run。";
    return;
  }
  const s = d.summary;
  get("status").hidden = true;
  get("work").hidden = false;
  for (const [n,label] of [[d.results.length,"锁定提案"],[s.months,"回测月份"],[d.results.filter(r=>r.passed).length,"通过全部检查"]]) {
    const block = el(get("numbers"),"div");
    el(block,"b",n);
    el(block,"small",label);
  }
  get("mean").textContent = "月均 "+pct(s.mean);
  get("floor").textContent = "最低 "+pct(s.floor)+"　·　研究门槛 95%　·　未覆盖部分无法推断";
  const curve = get("curve");
  const points = d.coverage.map((m,i)=>[480*i/(d.coverage.length-1),100-100*m.prices/m.members].join(",")).join(" ");
  for (const [tag, coords, color, line] of [["polygon","0,100 "+points+" 480,100","#215766","none"],
    ["polyline",points,"none","#76e8bc"],["polyline","0,5 480,5","none","#f8be70"]]) {
    const path = document.createElementNS(curve.namespaceURI,tag);
    path.setAttribute("points",coords);
    path.setAttribute("fill",color);
    path.setAttribute("stroke",line);
    path.setAttribute("stroke-width",1.8);
    if (line === "#f8be70") path.setAttribute("stroke-dasharray","5 4");
    curve.append(path);
  }
  for (const [name,value] of [["当期成分",s.possible],["价量齐备",s.available],["同时有财报",s.matched]]) {
    const row = el(get("data"),"div",undefined,"col");
    el(row,"span",name);
    el(el(row,"div",undefined,"rail"),"i").style.width = pct(value/s.possible);
    el(row,"b",value.toLocaleString());
  }
  get("limits").textContent = "额外取得 "+s.extra+" 个历史代码的报价，仍有 "+s.missing+" 个未取得。入选价量样本中有 "+s.no_entry+" 次无开盘买价，"+s.no_exit+" 次买入后缺退出价，分别按现金与全损处理。财报镜像共 "+s.issuers+" 家，"+s.reporting+" 家有可用报表。";
  get("proof").textContent = "仅作历史研究　·　锁定指纹 "+d.frozen+"　·　结果指纹 "+d.signature;
  const body = document.querySelector("#list tbody");
  let active = d.results[0];
  function detail(r,tr) {
    active = r;
    for (const row of body.rows) row.classList.toggle("active",row===tr);
    const root = get("detail");
    root.replaceChildren();
    const h = r.idea;
    if (h) {
      el(root,"h3",r.id+"　"+h.title);
      el(root,"p",h.legs.map(([field,side])=>labels[field]+(side==="high"?"↑":"↓")).join("、")+"　取"+ops[h.operation],"hint");
      el(root,"p",h.mechanism);
      el(root,"p","竞争解释　"+h.rival);
      el(root,"p","预设反证　"+h.falsifier);
      const row = r.report[get("phase").value];
      el(root,"p","相对等权胜率 "+pct(row.wins)+"　最差月份 "+bp(row.worst)+" 基点","hint");
    }
    el(root,"p",r.failed.length ? "未通过　"+r.failed.join("、") : "通过历史检查，尚需前瞻验证","reasons");
  }
  function populate() {
    body.replaceChildren();
    for (const r of d.results) {
      const tr = el(body,"tr");
      el(tr,"td",r.id);
      const name = el(tr,"td");
      el(name,"button",r.idea?.title || "无效提案");
      el(name,"small",r.arm==="price"?"价量组":"财报与价量组");
      const a = r.report?.[get("phase").value];
      el(tr,"td",a?.months ?? "—");
      for (const key of ["excess","incremental","stress","delayed"])
        el(tr,"td",a?bp(a[key]):"—",a && a[key]>0?"good":"bad");
      el(tr,"td",a?.p_adjusted?.toFixed(4) ?? "—");
      el(tr,"td",r.passed?"通过":"未通过",r.passed?"good":"bad");
      tr.onclick = () => detail(r,tr);
      if (active===r) detail(r,tr);
    }
  }
  get("phase").onchange = populate;
  populate();
}
fetch("/api/factors",{cache:"no-store"}).then(r => {
  if (!r.ok) throw Error();
  return r.json();
}).then(render).catch(()=>{
  get("work").hidden=true;
  get("status").hidden=false;
  get("status").textContent="档案未能读取。请用 python3 run.py factors verify 离线复核。";
});
