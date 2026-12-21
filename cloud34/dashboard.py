"""Portable offline review of the frozen research. External links open only on click."""
from html import escape
from .data import DOC,load
from .study import DESIGN,jobs,validate
from .forward import BOOK
from .controls import analysis
from .evidence import EVENTS
from .guidance import expectations

CSS="""*{box-sizing:border-box}body{background:#081725;color:#e2edf4;font:16px/1.65 system-ui;
max-width:1160px;padding:3vw;margin:auto}header,article,details{border:1px solid #294458;
background:#102638;border-radius:15px;margin:14px 0;padding:20px;overflow:auto}
header{background:linear-gradient(120deg,#143047,#0c363c)}small,a{color:#99c6db}h1{font-size:clamp(24px,4vw,40px);
line-height:1.3;margin:14px 0}h2,b,summary{color:#72e1cc}summary{cursor:pointer}h2{font-size:21px;
margin-top:30px}i{font-style:normal;color:#ffb877}table{border-collapse:collapse;width:100%;white-space:nowrap;
font-variant-numeric:tabular-nums;text-align:right}td,th{border-bottom:1px solid #244252;padding:8px}
td:first-child,th:first-child{text-align:left}th{font-size:14px;color:#adc7da}
tr:hover{background:#153648}aside{display:flex;gap:4px;height:90px;align-items:center;
background:linear-gradient(transparent 49%,#345568 50%,transparent 51%)}aside a{flex:1;display:block;
position:relative;background:#65dfc1;border-radius:2px}aside a.down{background:#ffb877}
a{text-underline-offset:4px}nav a{margin-right:20px}small{display:block}"""
NAMES=dict(plain="财务与价格",deep="产业深研",sham="整包错配",bear="独立反方",dual="正反合并",
           quant="简单量化",deepOps="只按深研经营预测",plainOps="只按财务预测",equal="同池等权",spy="SPY",
           role="只加产品角色",shuffle="保留角色，打乱证据",hidden="隐藏角色，保留证据")
DRIVER=dict(spending="资本开支",orders="订单",inventory="库存",valuation="估值",trend="趋势",
            margin="利润率",substitution="技术替代",unclear="不确定")


def table(header,rows):
    return ("<table><tr>"+"".join(f"<th>{h}</th>" for h in header.split())+"</tr>"+
            "".join("<tr>"+"".join(f"<td>{x}</td>" for x in r)+"</tr>" for r in rows)+"</table>")


def render(z,path=DOC.parent/"runs/v34.html"):
    a=analysis(z)["controls"]
    b=load(BOOK)["payload"]
    p=b["plan"]
    v={j["arm"]:validate(j,b["votes"]["answers"][j["key"]]) for j in jobs(p)}
    g=z["quality"]
    d=z["deepMinus"]["equal"]
    parts=[f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>算力研究台 · V34</title>
<style>{CSS}</style><header><small>STRATEGY AUDIT　 /　 34　　 季度研究台　 ·　 历史快照</small>
<h1>算力产业的预测优势，能变成收益吗？</h1>
<p>深研营收增速误差 <b>{g["deep"]["growth"]:.2f}</b> 个百分点　 ·　 每季相对等权
<i>{d["mean"]:+.2%}</i>　 ·　 {d["positive"]} / 14 季跑赢等权</p>
<nav><a href="#growth">经营预测</a><a href="#perf">投资回报</a><a href="#next">前瞻登记</a>
<a href="#history">逐季复核</a></nav></header>
<h2 id="growth">预测误差　<small>8 家公司，112 条结果。前三列均为越低越好。</small></h2><article>"""]
    values=[(NAMES[k],g[k]) for k in ("plain","deep","sham","bear","dual")]
    values.extend((NAMES[k]+" *",item["metrics"]) for k,item in a.items())
    parts.append(table("研究条件 营收误差（点） 营业利润率误差（点） 下行概率误差（Brier）",
                       [(name,f'{m["growth"]:.2f}',f'{m["margin"]:.2f}',f'{m["risk"]:.3f}') for name,m in values]))
    parts.append('</article><small>* 看到主结果后追加。匿名化无法消除模型历史记忆。</small>'
                 '<h2 id="perf">季度组合</h2><article>')
    parts.append(table("组合 季度均值 几何年化 季末最大回撤 胜等权",
        [(NAMES[k],f'{s["mean"]:.2%}',f'{s["cagr"]:.2%}',f'{s["quarterDD"]:.2%}',
          s["wins"] if k!="equal" else "—") for k,s in z["stats"].items()]))
    parts.append('</article><small>买卖各 10 基点，除 SPY 外各组每季扣 0.57% 固定预算。仅覆盖一个产业周期。</small>'
                 '<h2 id="next">前瞻登记　<i>待核验</i></h2><article>')
    parts.append(f'<p>{p["day"]}　·　使用 {p["signal"]} 收盘数据　·　封存于 {b["sealed"][:19]} UTC</p>')
    ref=expectations()
    parts.append(table("企业 财务组营收 深研营收 反方营收 公司指引 深研减指引 深研营业利润率 下行概率 主要因素",
        [(x["symbol"],*[str(v[k][i]["growth"])+"%" for k in ("plain","deep","bear")],
          f'<a href="{escape(ref[x["symbol"]]["url"])}">{ref[x["symbol"]]["guidance"]:.1f}%</a>',
          f'{ref[x["symbol"]]["gap"]:+.1f} 点',
          str(v["deep"][i]["margin"])+"%",str(v["deep"][i]["risk"])+"%",DRIVER[v["deep"][i]["driver"]])
         for i,x in enumerate(p["rows"])]))
    parts.append('<small>营收为单季同比。公司指引采用管理层预测中值，未输入模型。指引链接可查原文。</small>'
                 '</article><h2 id="history">逐季复核　<small>深研减同池等权。点击柱形可跳到该期。</small></h2><aside>')
    for q in z["quarters"]:
        gap=q["portfolios"]["deep"]["net"]-q["portfolios"]["equal"]["net"]
        h=max(2,min(44,abs(gap)*74))
        parts.append(f'<a class="{"down" if gap<0 else "up"}" href="#d{q["day"]}" title="{q["day"]} {gap:+.2%}" '
                     f'style="height:{h}px;top:{h/2 if gap<0 else -h/2}px"></a>')
    parts.append('</aside><small>◆ 深研选股。营收为单季同比。证据编号链接至原始披露。</small>')
    for q,r in zip(z["quarters"],load(DESIGN)["payload"]["rounds"]):
        s=q["portfolios"]
        parts.append(f'<details id="d{q["day"]}"><summary>{q["day"]} → {q["stop"]}　深研 {s["deep"]["net"]:+.2%}'
                     f'　等权 {s["equal"]["net"]:+.2%}</summary>')
        parts.append("<p>季度资本开支同比　"+"　".join(f'{k} {x["g"]:+.1f}%' for k,x in r["buyers"].items())+"</p>")
        rows=[]
        for x,f in zip(q["rows"],r["rows"]):
            refs=" ".join(f'<a href="{escape(EVENTS[j]["url"])}">{j+1}</a>' for j in f["sources"])
            rows.append([("◆ " if x["s"] in s["deep"]["names"] else "")+x["s"],
                         *[f'{x[k]["growth"]:.1f}%' for k in ("plain","deep","sham","bear","y")],
                         x["y"]["filed"],f'{q["prices"][x["s"]]-1:+.2%}',refs or "—"])
        parts.append(table("标的 财务 深研 错配 反方 实际 公布日 个股毛收益 产业证据",rows)+"</details>")
    path.parent.mkdir(exist_ok=True,parents=True)
    path.write_text("\n".join(parts)+"</html>",encoding="utf-8")
    return path
