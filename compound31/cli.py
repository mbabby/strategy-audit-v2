"""Public replay is offline. Source reconciliation requires local raw archives."""
from html import escape
from decision27 import DOC,load,digest
from winner30.archive import read
from .market import PACK,build
from .quality import forward,QUALITY
from .rights import RIGHTS,adjudicate
from .evaluate import compute,REPORT
from .segments import EXTRA,analyze

PIN="089c02a8d6ac19107872a5a27db5cc41d53dd5a1898bb09ae79d569683c5fad3"


def dashboard(z):
    parts=["""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>V31 复利实验</title><style>
body{margin:auto;max-width:1000px;padding:5vw;background:#101d2d;color:#eff6f9;font:16px/1.65 system-ui}
section,details{background:#172c42;border-radius:14px;padding:1.3em;margin:1em 0;overflow:auto}
h2,summary,b{color:#77e1cc}table{width:100%;border-collapse:collapse;white-space:nowrap}
td,th{text-align:right;padding:7px;border-bottom:1px solid #32455b;font-variant-numeric:tabular-nums}
td:first-child,th:first-child{text-align:left}summary{cursor:pointer}small{color:#b9ccdc}
</style><small>STRATEGY AUDIT　/　31　 ·　 历史研究</small>
<h1>识别困境与抓住赢家，有多大差别？</h1>
<p>先看结局配对的辨别能力，再看不按结局筛选的组合。两者分开计分。反向复测只改变 A、B 顺序。</p>"""]
    for lane,name in (("loss","三年三倍与腰斩"),("distress","三年三倍与破产或接管申报")):
        r=z["pairs"][lane]
        parts.append(f'<section><b>{name} · {r["n"]} 对</b><p>GPT 选对 {r["correct"]} 对，反向复测选对 {r["reversed"]} 对，基础模型选对 {r["base"]} 对。</p></section>')
    names={x["cik"]:escape(x["s"]) for p in read(PACK)["panels"] for x in p["pool"]}
    for h,r in z["returns"].items():
        g=r["arms"]["gpt"]
        delta=g["stress"]-r["spy"]
        parts.append(f'<h2>{h} 年持有 · {len(r["rounds"])} 个起点</h2><p>平均相对 SPY {delta:+.2%}，把 {names[g["top"]]} 换为 SPY 后 {delta-g["contribution"]:+.2%}。</p>')
        parts.append('<section><table><tr><th>建仓</th><th>SPY</th><th>基础</th><th>综合</th><th>GPT</th><th>反向复测</th><th>一年后转 SPY</th></tr>')
        for row in r["rounds"]:
            vals=[row["spy"]]+[row["groups"][k]["stress"] for k in ("base","full","gpt","reverse","switch")]
            parts.append(f'<tr><td>{row["year"]}</td>'+"".join(f'<td>{v:.2%}</td>' for v in vals)+'</tr>')
        parts.append("</table></section>")
        for row in r["rounds"]:
            v=row["groups"]["gpt"]
            parts.append(f'<details><summary>{row["year"]} 年建仓 · 查看 20 笔期末倍数</summary>')
            parts.append("　".join(f'{names[i]} {p:.2f}×' for i,p in zip(v["ids"],v["pay"]))+"</details>")
    parts.append("<small>组合为扣交易摩擦与年度预算后的累计收益，个股倍数只扣摩擦。未知回款按零计。各期重叠，样本有幸存者偏差。仅用于离线复核。</small></html>")
    path=DOC.parent/"runs/v31.html"
    path.parent.mkdir(exist_ok=True)
    path.write_text("\n".join(parts),encoding="utf-8")
    print(path)


def run(task):
    if task=="verify":
        raw=build()
        if (raw!=read(PACK) or forward(raw["panels"])!=read(QUALITY) or
                adjudicate(raw["panels"])!=read(RIGHTS)):
            raise ValueError("V31 source drift")
    z=compute()
    if digest(z)!=PIN or load(REPORT)["payload"]!=z:
        raise ValueError("V31 public replay failed")
    segments=analyze(z)
    if (digest(segments)!="2f290588d711498f1ef3674304e7ba1613175fdec9646c56df97255035a8ac5d"
            or load(EXTRA)["payload"]!=segments):
        raise ValueError("size analysis")
    if task=="dashboard":
        dashboard(z)
    for h,r in z["returns"].items():
        print(f'{h} 年　GPT {r["arms"]["gpt"]["stress"]:.2%}　SPY {r["spy"]:.2%}')
    print("V31 OK",PIN)
