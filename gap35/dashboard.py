"""Single-file evidence explorer, no network requests until a citation is opened."""
from html import escape
from .score import guidance
from .panel import records

STYLE="""*{box-sizing:border-box}body{margin:auto;background:#071723;color:#e1edf4;
font:16px/1.6 system-ui;max-width:1210px;padding:3vw}header,article,section{padding:20px;
border:1px solid #294353;border-radius:16px;background:#102638;margin:14px 0;overflow:auto}
header{background:linear-gradient(125deg,#123044,#10413e)}small{color:#adc7da;display:block}
h1{font-size:clamp(24px,4vw,42px);line-height:1.25;margin:14px 0}h2{font-size:21px;margin-top:32px}
a,b,h2,strong{color:#71e2cb}strong{font-size:27px}i{color:#ffa670;font-style:normal}
nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px}nav article{margin:0}
select{border:1px solid #638194;border-radius:6px;padding:7px 10px;background:#183547;color:#fff;font:inherit}
table{border-collapse:collapse;width:100%;text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
th,td{padding:9px;border-bottom:1px solid #27465a}th{color:#adc7da;font-size:14px}
th:first-child,td:first-child{text-align:left}tr:hover{background:#19374b}a{text-underline-offset:4px}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,385px),1fr));gap:18px}
.bar{display:grid;grid-template-columns:115px 1fr 68px;gap:10px;align-items:center;margin:10px 0}
.bar span{height:10px;background:#91b4d8;border-radius:4px}.bar span.hot{background:#72dfc6}
label{display:inline-block;margin:4px 8px 4px 0}output{display:block;color:#ffd099;margin:10px 0}
"""
LABEL=dict(market="分析师一致预期",guide="管理层指引",calibrated="历史偏差修正",blind="经营盲测",
           anchors="预期与指引",full="综合研究",bias="简单偏差策略",all="全部买入",passive="仅扣交易费",spy="持有 SPY")


def signed(x):
    tag="b" if x>=0 else "i"
    return f'<{tag}>{x:+.2%}</{tag}>'


def page(z):
    a=z["accuracy"]
    n=z["combined"]["n"]
    beat=z["reaction"]["beat"]
    out=[f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>预期差研究台 · V35</title>
<style>{STYLE}</style><header><small>STRATEGY AUDIT　 /　 35　　　财报事件研究</small>
<h1>营收超预期，股票就会跑赢吗？</h1>
<p>2023 年 5 月至 2026 年 8 月公告　 ·　 {n} 场　 ·　 14 轮　 ·　 4 家企业</p></header>
<nav><article><small>超过分析师营收预期</small><strong>{beat["n"]} / {n}</strong></article>
<article><small>超预期后反应窗口胜 SPY</small><strong>{beat["reaction"]["wins"]} / {beat["n"]}</strong></article>
<article><small>综合组买入次数</small><strong>{z["buys"]["full"]} / {n}</strong></article>
<article><small>综合组平均净收益减 SPY</small><strong>{signed(z["fullMinus"]["spy"]["mean"])}</strong></article></nav>
<main><article><h2>营收预测误差</h2><small>相对实际收入的平均绝对百分比误差，越低越好</small>"""]
    for k,v in sorted(a.items(),key=lambda t:t[1]["mape"]):
        w=100*v["mape"]/max(x["mape"] for x in a.values())
        out.append(f'<div class="bar">{LABEL[k]}<span class="{"hot" if k=="full" else ""}" '
                   f'style="width:{w:.1f}%"></span>{v["mape"]:.2f}%</div>')
    out.append('</article><article><h2>交易决策</h2><small>轮内等权，再对 14 轮取均值，未年化</small>'
               '<table><tr><th>策略</th><th>买入场次</th><th>净收益</th></tr>')
    for k in ["full","anchors","blind","bias","all","passive","spy"]:
        out.append(f'<tr><td>{LABEL[k]}</td><td>{z["buys"][k]}</td>'
                   f'<td>{signed(z["combined"]["returns"][k])}</td></tr>')
    out.append("""</table></article></main><small>选中股票买卖各扣 0.10%，未选中持有 SPY。
除 SPY 和仅扣交易费组外，每个机会扣 0.57% 研究预算。重叠事件不拼接成基金净值。</small>
<h2>逐场复核</h2><p>金额为百万美元。点击指引和预期查原始资料，点击实际值查当期业绩公告。</p>
<label>公司 <select id="firm"><option value="">全部</option>""")
    out.extend(f'<option>{s}</option>' for s in z["bySymbol"])
    out.append("""</select></label><label>结果 <select id="result"><option value="">全部</option>
<option value="beat">超预期</option><option value="miss">未超预期</option>
<option value="down">超预期却跑输</option></select></label>
<label>综合组 <select id="trade"><option value="">全部</option><option>买入</option><option>SPY</option></select></label>
<output id="summary"></output><section><table><thead><tr><th>公告日</th><th>企业</th><th>指引</th>
<th>分析师</th><th>综合预测</th><th>实际</th><th>预期差</th><th>公告反应</th><th>后续漂移</th>
<th>决策</th><th>预期日期</th></tr></thead><tbody id="cases">""")
    raw={(x["symbol"],x["round"]):x for x in records()}
    for e in sorted(z["events"],key=lambda x:x["truth"]["released"]):
        s,y,p=e["symbol"],e["truth"],e["post"]
        item=raw[s,e["round"]]
        c=item["consensus"]
        link=escape(guidance()[s,e["round"]+1]["url"])
        choice="买入" if e["invest"]["full"] else "SPY"
        out.append(f"""<tr data-firm="{s}" data-trade="{choice}" data-gap="{p['surprise']}"
 data-ret="{p['reaction']}" data-mae="{e['error']['full']}"><td>{y['released']}</td><td>{s}</td>
<td><a href="{escape(item['guideSource'])}">{y['guide']:,.1f}</a></td>
<td><a href="{escape(c['url'])}">{y['market']:,.1f}</a></td><td>{e['predictions']['full']:,.1f}</td>
<td><a href="{link}">{y['actual']:,.1f}</a></td><td>{signed(p['surprise']/100)}</td>
<td>{signed(p['reaction'])}</td><td>{signed(p['drift'])}</td><td>{choice}</td><td>{c['date']}</td></tr>""")
    out.append("""</tbody></table></section><small>公告反应为前一交易日收盘到后一交易日收盘，
后续漂移为公告后第 1 至第 20 个交易日。两列为相对 SPY 的毛收益差。筛选统计按事件平均。</small>
<script>
const get=id=>document.getElementById(id);
function filterRows(){
 let n=0,loss=0,wins=0;
 for(const row of get('cases').rows){
  const d=row.dataset,beat=+d.gap>0;
  const ok={'':true,beat,miss:!beat,down:beat&&+d.ret<0}[get('result').value];
  row.hidden=!ok||['firm','trade'].some(k=>get(k).value&&get(k).value!==d[k]);
  if(!row.hidden){n++;loss+=+d.mae;wins+=Number(+d.ret>0)}
 }
 get('summary').textContent=n? n+' 场　 ·　 综合预测误差 '+(loss/n).toFixed(2)+'%　 ·　 公告反应跑赢 '+wins+' 场':'没有匹配记录';
}
document.querySelectorAll('select').forEach(s=>s.addEventListener('change',filterRows));
filterRows();
</script></html>""")
    return "\n".join(out)
