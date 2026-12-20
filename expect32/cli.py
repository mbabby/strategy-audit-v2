"""Offline research entry point. No inference from audit, verify or dashboard."""
from html import escape
from .evaluate import compute,REPORT,PLAN,TAPE,DOC,digest,load,read
from .stress import compute_stress,EXTRA
from .peers import study,CASES

PIN="a4795e722293bb85c2386af3c683d88f746024ed7e731ed1350058da4379b82e"
MORE="b98538b72611eb409f75480992b206da8e8eddd8c8894b4b3bdcbab52cce65d9"


def dashboard(z,v):
    out=["""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>V32 企业与价格</title><style>
body{margin:auto;max-width:1080px;padding:4vw;background:#081925;color:#eaf6f4;font:16px/1.55 system-ui}
h2,summary,b{color:#7de3cb}small{color:#97b7d0}summary{cursor:pointer}h1{line-height:1.2}
section,details{background:#112c40;border-radius:12px;padding:18px;margin:15px 0;overflow:auto}
table{width:100%;white-space:nowrap;border-collapse:collapse;font-variant-numeric:tabular-nums}
td,th{text-align:right;padding:8px;border-bottom:1px solid #29485a}th:first-child,td:first-child{text-align:left}
em{color:#ffbc87;font-style:normal}tr:hover{background:#193c54}
</style><small>STRATEGY AUDIT　/　32　　历史模拟 · 2015–2026</small>
<h1>好公司，买入价合适吗？</h1>
<p>英伟达已在选股前排除。GPT 直接选股五年领先 SPY 10.60 个百分点，但只有 1 / 7 个起点跑赢。若仅将 STRL 换为 SPY，变为<em>落后 50.69 个百分点</em>。</p>
<h2>相对 SPY 的累计收益差</h2>
<small>各期等权，单位为百分点。末列从共同候选中事后删除所有一年两倍、三年三倍或五年五倍股，再按原分数补位。仅用于压力测试。</small>"""]
    for h in ("3","5","1"):
        t=z["returns"][h]
        out.append(f'<section><b>{h} 年 · {len(t["rounds"])} 个起点</b><table><tr><th>选股规则</th><th>原组合</th><th>跑赢次数</th><th>最大贡献换 SPY</th><th>极端赢家换 SPY</th><th>剔除后补位</th></tr>')
        for k,label in (("full","综合量化"),("mechanical","机械估值"),("qualityGPT","GPT 企业质量"),
                        ("sectorDCF","行业预测估值"),("pricedDCF","含价格预测估值"),("direct","GPT 直接选股")):
            a=t["stats"][k]
            out.append(f'<tr><td>{label}</td><td>{100*a["vsSpy"]["mean"]:+.2f}</td><td>{a["vsSpy"]["wins"]}</td>'
                       f'<td>{100*a["withoutBest"]:+.2f}</td><td>{100*a["tail"]:+.2f}</td>'
                       f'<td>{100*v[h]["stats"][k]["vsSpy"]:+.2f}</td></tr>')
        out.append("</table></section>")
    out.append("""<h2>逐年核对每股自由现金流</h2><small>基期为 100。原始 GPT 投资组持仓以 ◆ 标注。
    预期门槛按折现率 10%、永续增长 3% 倒推。最后一列显示股票三年期末倍数，扣交易费，未扣组合研究预算。</small>""")
    for r in z["returns"]["3"]["rounds"]:
        g=r["arms"]["direct"]
        out.append(f'<details><summary>{r["year"]} 年 · GPT 三年 {g["hold"]:.2%}　SPY {r["spy"]:.2%}</summary>'
                   '<table><tr><th>企业</th><th>质量分</th><th>投资分</th><th>隐含门槛</th><th>GPT 预测</th><th>实际</th><th>期末倍数</th></tr>')
        for x in sorted([x for x in z["decisions"] if x["year"]==r["year"]],key=lambda a:-a["invested"]):
            label=("◆ " if x["cik"] in g["ids"] else "")+escape(x["s"])
            actual="—" if x["actual"] is None else f'{100*x["actual"]:.1f}'
            out.append(f'<tr><td>{label}</td><td>{x["quality"]}</td><td>{x["invested"]}</td>'
                       f'<td>{100*x["required"]:.1f}</td><td>{100*x["price"]:.0f}</td>'
                       f'<td>{actual}</td><td>{x["pay"]:.2f}×</td></tr>')
        out.append("</table></details>")
    out.append("<small>各年企业不重复，远期收益窗口存在重叠。— 表示财务标签缺失。非实盘。</small></html>")
    path=DOC.parent/"runs/v32.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(out),encoding="utf-8")
    print(path)


def run(task):
    if task=="verify":
        from .inputs import prepare
        from .exits import build
        if prepare()!=read(PLAN) or build()!=read(TAPE):
            raise ValueError("raw reconstruction")
    z=compute()
    v=compute_stress(z)
    cases=study()
    if (digest(cases)!="fbcfe7c8c86960dc468ba8345e05949b4e423ad71e773a4b9247e2edb14c5465"
            or cases!=load(CASES)["payload"]):
        raise ValueError("industry analysis")
    if digest(z)!=PIN or z!=load(REPORT)["payload"] or digest(v)!=MORE or v!=load(EXTRA)["payload"]:
        raise ValueError("V32 replay")
    if task=="dashboard":
        dashboard(z,v)
    for h,t in z["returns"].items():
        print(f'{h} 年 · GPT {t["stats"]["direct"]["net"]:.2%} · SPY {t["spy"]:.2%}')
    print("V32 OK",PIN)
