"use strict";
const el=id=>document.getElementById(id);
function add(parent,tag,text,cls){
  const node=document.createElement(tag);
  if(text!=null) node.textContent=text;
  if(cls) node.className=cls;
  parent.append(node);
  return node;
}
const pct=x=>x==null?"—":(100*x).toFixed(2)+"%";
const pp=x=>(100*x).toFixed(2)+" 个百分点";
const names={A:"传统参数搜索",B:"AI 独立提案",C:"AI + 失败记忆"};
const triggers={above:"收盘高于均线",below:"收盘低于均线",gain:"涨超 2%",loss:"跌超 2%",breakout:"突破前高",washout:"跌破前低"};
const gates={none:"无过滤",up:"长期上行",down:"长期下行",loud:"放量",quiet:"缩量",calm:"波动收窄",turbulent:"波动放大",strong:"收盘偏强",weak:"收盘偏弱"};
function describe(rule){
  return rule.window+" 日"+triggers[rule.trigger]+"　/　"+gates[rule.gate]+"　/　持有 "+rule.days+" 日";
}
function render(data){
  if(!data.ready){
    el("status").textContent=data.opened?"验证窗口已打开，正在等待结果。若中断，请执行 python3 core/lab.py recover。":
      "已完成 "+data.rounds+" / 3 轮。备好行情后，在终端运行 python3 core/lab.py run。此页只读，刷新查看进度。";
    return;
  }
  el("ready").hidden=el("score").hidden=false;
  el("count").textContent=data.rows.filter(x=>x.passed).length+" / "+data.rows.length;
  el("status").textContent="三组各 12 次　·　2025.01 — 2026.11 历史验证　·　IWM / EFA / GLD 等权";
  const base=data.rows.find(x=>x.test.metrics);
  el("baseline").textContent="三只 ETF 无费持有 "+pct(base?.test.metrics.benchmark)+"。每组显示有效规则的累计净收益中位数。重试指复用前轮失败的触发与过滤组合。点选组别查看记录。";
  let arm="C";
  function records(){
    el("items").replaceChildren();
    el("title").textContent=arm+"　"+names[arm]+"　/　逐条复核";
    for(const b of el("groups").children) b.setAttribute("aria-pressed",b.dataset.arm===arm);
    for(const row of data.rows.filter(x=>x.arm===arm && (+el("round").value===0 || x.step===+el("round").value)).reverse()){
      const article=add(el("items"),"article");
      article.id=row.id;
      const i=row.idea||{},m=row.test.metrics;
      const title=add(article,"h3");
      add(title,"small",row.id+"　第 "+row.step+" 轮");
      title.append(String(i.title||"无效提案"));
      if(!row.valid){add(article,"p",row.dev.fail.join(" · "));continue;}
      add(article,"p",describe(i.rule));
      if(i.parent){
        const parent=data.rows.find(x=>x.id===i.parent);
        const aside=add(article,"aside",null,"learn");
        const link=add(aside,"a","源自 "+i.parent);
        link.href="#"+i.parent;
        link.onclick=()=>{el("round").value="0";records();location.hash=i.parent;el(i.parent).scrollIntoView();};
        aside.append("　"+i.change);
        add(aside,"div","原方案　"+describe(parent.idea.rule));
      }
      if(m) add(article,"p","验证净收益 "+pct(m.net)+"　·　相对持有 "+pp(m.edge),m.edge>0?"positive":"negative");
      add(article,"aside",row.passed?"通过全部检验":(row.test.fail.length?row.test.fail.join(" · "):"探索阶段未过关"));
      const more=add(article,"details");
      add(more,"summary","查看预测、反例与分市场结果");
      const dl=add(more,"dl");
      function field(k,v){add(dl,"dt",k);add(dl,"dd",v);}
      field("机制",i.mechanism);field("预测",i.prediction);field("反例",i.rival);field("否决条件",i.falsifier);
      field("探索期",pct(row.dev.metrics?.net)+"　"+(row.dev.fail.join(" · ")||"通过"));
      if(m){
        field("成本翻倍",pct(m.stress));field("延迟一天",pct(m.delay));
        field("校正后 p",m.adjusted.toFixed(4));
        for(const [s,d] of Object.entries(row.test.details))
          field(s,"净收益 "+pct(d.total)+" / 持有 "+pct(d.benchmark)+" / 回撤 "+pct(d.drawdown)+" / "+d.trades+" 笔平仓");
      }
    }
  }
  for(const [key,name] of Object.entries(names)){
    const v=data.summary[key],b=add(el("groups"),"button");
    b.dataset.arm=key;
    const label=add(b,"b");
    add(label,"i",key);label.append(name);
    add(b,"strong",pct(v.median),v.median>0?"positive":"negative");
    add(b,"span","盈利 "+v.positive+"　/　跑赢持有 "+v.beat+"　/　通过 "+v.passed);
    add(b,"small",v.families+" 种组合　·　"+v.retries+" 次重试　·　"+v.changes+" 次引用失败");
    b.onclick=()=>{arm=key;records();};
  }
  el("round").onchange=records;
  records();
  const h=data.h01;
  add(el("h01"),"p","BTC 与 ETH 等权　·　20 日均线 "+pct(h.net)+"　/　匹配随机中位数 "+pct(h.random)+"　/　"+(h.trimmed_log<=0?"各剔除最佳一笔后优势消失":h.verdict));
  add(el("h01"),"small","保持仓位段长度、交易次数与起止仓位，随机重排 "+h.draws+" 次。该时期已在 V8 研究，仅供探索。");
  el("stamp").textContent="探索期 2021—2024　·　次日开盘交易，单边 10 bp　·　历史研究，不下单。冻结指纹 "+data.seal;
}
fetch("/api/lab").then(r=>{if(!r.ok)throw Error();return r.json();}).then(render).catch(()=>{
  el("status").textContent="档案无法读取，请在本机运行 python3 core/lab.py verify 检查。";
});
