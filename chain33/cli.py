"""Standard-library audit and offline research dashboard."""
from html import escape
from .report import DOC,read,load,digest,compute,PLAN,LABELS,REPORT,ANSWER,predictions
from .source import TAPE,generate
from .validate import build
from .transmission import sensitivity,CHECKS
from .robust import run as robust,EXTRA

PINS=("0ef8fd3155b35eec04889376938f67427d589480bc2ed101e436b9a69964f9b5",
      "1c3d9ce792fbddb505dc7616c6b4918fdc18e69d64e72af26e41a5b18e1cacc9",
      "35796542ca8d644bae1225594b19637b5614b826ed56b0e22c532a173fd7b347")
LABEL=dict(compute="算力与数据中心",semi="半导体设备",software="软件与安全",power="电力与能源")
NAMES=dict(base="机械量化",plain="仅财务",chain="产业链",placebo="错配",bear="反方",dual="正反合并",equal="同池等权",spy="SPY")
EVENT=dict(sales_accelerate="收入加速",sales_decline="收入下降",margin_down_2pp="利润率降 2 点",
           margin_up_2pp="利润率升 2 点",cash_negative="现金流为负",capex_contracts="资本开支下降")


def dashboard(z,c,u):
    parts=["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>产业研究台 · V33</title><style>
body{margin:auto;padding:4vw;max-width:1120px;background:#081923;color:#eaf4f7;font:16px/1.6 system-ui}
h2,summary,b{color:#7be5cf}small{color:#afc5de}table{width:100%;white-space:nowrap;border-collapse:collapse;
font-variant-numeric:tabular-nums}td,th{text-align:right;padding:8px;border-bottom:1px solid #2a4759}
td:first-child,th:first-child{text-align:left}summary{cursor:pointer}section,details{border-radius:12px;
background:#112b3c;padding:16px;margin:12px 0;overflow:auto}tr:hover{background:#1c4056}
em{color:#ffbd8a;font-style:normal}h1{line-height:1.25}a{color:#96dcee}</style>
<small>STRATEGY AUDIT　/　33　　 2016–2026</small><h1>资本开支能预测供应商业绩吗？</h1>
<p>正反合并组合 10 年中 6 次跑赢 SPY，<em>3 次跑赢同产业等权候选。</em> 相同候选与成本下，尚未证明产业推理改善了投资回报。</p>
<section><table><tr><th>方法</th><th>营收误差（百分点）</th><th>年度均值</th><th>几何年化</th><th>跑赢同池</th></tr>"""]
    for k,name in NAMES.items():
        m=z["quality"]["all"]["stats"].get(k)
        error="—" if not m else f'{m["growth"]:.2f}'
        a=u["arms"][k]
        parts.append(f'<tr><td>{name}</td><td>{error}</td><td>{z["returns"]["all"][k]["mean"]:.2%}</td>'
                     f'<td>{a["cagr"]:.2%}</td><td>{a["vsEqualWins"] if k!="equal" else "—"}</td></tr>')
    parts.append("</table></section><small>独立反方未见正方回答。分组按当期公开信息，企业可跨年重复。以下为集团资本开支中位增速与目标公司下一财年收入中位增速。</small>")
    plan=read(PLAN)
    votes=predictions(plan,load(ANSWER)["payload"])
    for k,name in LABEL.items():
        data=c["channels"][k]
        parts.append(f'<h2>{name}　<small>年度相关系数 {data["sales"]["capex"]:+.2f}</small></h2>')
        for d,p,t,r in zip(data["points"],plan["rounds"],read(LABELS),z["years"]):
            portfolio=r["portfolios"][k]
            parts.append(f'<details><summary>{d["year"]}　开支 {d["capex"]:+.1%}　收入 {d["sales"]:+.1%}　'
                         f'合并组合 {portfolio["dual"]["net"]:+.1%}　等权 {portfolio["equal"]["net"]:+.1%}</summary>'
                         '<table><tr><th>公司</th><th>纯财务</th><th>产业链</th><th>错配</th><th>反方</th><th>实际营收增速</th><th>反方检验事件</th></tr>')
            for x in p["sets"][k]:
                i=x["cik"]
                v=votes[p["year"]][i]
                y=t["actual"][str(i)]["future"]
                act=f'{y["growth"]:.1%}' if y else "—"
                badge="◆ " if i in portfolio["dual"]["ids"] else ""
                parts.append(f'<tr><td>{badge}{escape(x["s"])}</td>'+
                             "".join(f'<td>{v[l]["growth"]}%</td>' for l in ("plain","chain","placebo","bear"))+
                             f'<td>{act}</td><td>{EVENT[v["bear"]["test"]]}</td></tr>')
            parts.append("</table></details>")
    parts.append("<small>◆ 表示正反合并持仓。预测为下一财年营收增速，— 为缺失。各行业单独展示时均分摊年度预算。仅供历史研究。</small></html>")
    path=DOC.parent/"runs/v33.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(parts),encoding="utf-8")
    print(path)


def run(task):
    if task=="verify":
        if generate()!=(read(PLAN),read(TAPE)) or build()!=read(LABELS):
            raise ValueError("source reconstruction failed")
    z=compute()
    c=sensitivity(z)
    u=robust(z,c)
    for pin,path,data in zip(PINS,(REPORT,CHECKS,EXTRA),(z,c,u)):
        if digest(data)!=pin or data!=load(path)["payload"]:
            raise ValueError(path.name)
    if task=="dashboard":
        dashboard(z,c,u)
    print("V33 OK",PINS[0])
