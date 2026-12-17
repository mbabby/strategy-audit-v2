import csv
from html import escape as esc
from pathlib import Path

STYLE = Path(__file__).with_name("style.css").read_text()
BRAND = '<span class="logo">Strategy Audit</span>'


def pct(value):
    return "—" if value is None else f"{value:.2%}"


def items(lines):
    return "<ul>" + "".join(f"<li>{esc(line)}</li>" for line in lines) + "</ul>"


def chart(folder, number):
    with (folder / f"equity-{number}.csv").open() as fp:
        rows = list(csv.DictReader(fp))
    series = [[float(r[key]) for r in rows] for key in ("benchmark", "strategy")]
    low = min(min(line) for line in series)
    high = max(max(line) for line in series)
    span = max(.01, high-low)
    paths = []
    for values, color in zip(series, ["#94a5ae", "#007566"]):
        points = " ".join(f"{900*i/(len(values)-1):.2f},{8+164*(high-v)/span:.2f}"
                          for i, v in enumerate(values))
        paths.append(f'<polyline fill="none" stroke="{color}" stroke-width="2" points="{points}"/>')
    return f"""<div class="figure"><div class="row"><small>测试期净值 · 初始 1.00</small>
    <small><b class="teal">━ 策略</b>　━ 标的价格</small></div>
    <svg viewBox="0 0 960 184" role="img" aria-label="策略与标的价格走势">
    {''.join(paths)}<g font-size="14" fill="#536974"><text x="910" y="14">{high:.2f}</text>
    <text x="910" y="175">{low:.2f}</text></g></svg>
    <div class="row"><small>{rows[0]['utc'][:10]}</small><small>{rows[-1]['utc'][:10]}</small></div></div>"""


def condition(c):
    n = c["period"]
    names = {"sma_gap": f"SMA({n}) / SMA({c['other']}) − 1",
             "low_breakout": f"收盘价 / 前 {n} 根最低价 − 1",
             "volume_sma_gap": f"成交量 / 成交量 SMA({n}) − 1",
             "rma_gap": f"收盘价 / RMA({n}) − 1",
             "cmo": f"CMO({n})",
             "dema_gap": f"收盘价 / DEMA({n}) − 1",
             "ema_atr": f"(收盘价 − EMA({n})) / ATR({c['other']})",
             "wilder_min": f"最近 {c['other']} 根 Wilder RSI({n}) 最小值",
             "wilder_max": f"最近 {c['other']} 根 Wilder RSI({n}) 最大值",
             "ema_gap": f"EMA({n}) / EMA({c['other']}) − 1",
             "return": f"{n} 根涨跌幅", "rsi": f"简单 RSI({n})", "wilder": f"Wilder RSI({n})",
             "funding": "最近结算费率", "funding_p95": f"费率 − 前 {n} 天 95 分位",
             "breakout": f"相对前 {n} 根最高收盘涨幅", "high_breakout": f"相对前 {n} 根最高价涨幅",
             "volume_breakout": f"相对前 {n} 根最大成交量增幅", "atr": f"ATR({n})",
             "bb_z": f"布林标准分({n})", "vwap_gap": "日内 VWAP 偏离", "utc_hour": "UTC 起始小时"}
    op = {"cross_up": "上穿", "cross_down": "下穿"}.get(c["op"], esc(c["op"]))
    return f"{names[c['indicator']]} {op} {c['value']}"


def metrics(values):
    return '<div class="metrics">' + "".join(
        f'<div><small>{label}</small><strong class="number">{value}</strong></div>'
        for label, value in values) + "</div>"


def outcome(row):
    return pct(row["total"]) if row["trades"] or row["marked"] else "无交易"


def evidence(result):
    score = result["robustness"]
    points = score["points"]
    if points is None:
        return '<p class="notice">暂不评分 · '+esc(score["reason"])+'</p>'
    rows = "".join(f"<li>{i['label']}　<b>{i['points']} / {i['maximum']}</b>　{esc(i['reason'])}</li>"
                   for i in score["items"])
    note = score["reason"] or "历史压力测试"
    return f"""<div class="rating"><div><small>收益稳健性</small>
    <strong class="number">{points} / 5</strong></div><div><b>{esc(note)}</b>
    <p class="muted">只统计留后检查通过项。与原文复现程度分开计算，不能解释为盈利概率。</p>
    <details><summary>查看计分依据</summary><ul>{rows}</ul></details></div></div>"""


def explain_change(change):
    if not change:
        return "无变化"
    field = change["field"]
    label = {"entry":"入场时间","exit":"退出时间","side":"方向","reason":"退出原因",
             "entry_px":"入场价","exit_px":"退出价","net":"净收益"}[field]
    def value(x):
        if x is None:
            return "无"
        return pct(x) if field == "net" else esc(str(x))
    return f"第 {change['number']} 笔 · {label}<br><small>{value(change['original'])} → {value(change['alternative'])}</small>"


def explain(result):
    probes = result["probes"]
    lines = []
    if probes:
        rows = []
        for p in probes:
            if "error" in p:
                rows.append(f"<tr><td>{esc(p['label'])}</td><td colspan='5'>{esc(p['error'])}</td></tr>")
                continue
            gap = "—" if p["gap_pp"] is None else f"{p['gap_pp']:+.2f}"
            rows.append(f"""<tr><td>{esc(p['label'])}</td><td>{p['trades']}</td><td>{outcome(p)}</td>
            <td>{p['effect_pp']:+.2f}</td><td>{gap}</td><td>{explain_change(p['first_change'])}</td></tr>""")
        lines.append("""<h3>差异诊断 · 全期</h3><p class="muted">每行只改一个条件。变化以本次回测为基准，差距以原文为基准，单位为百分点。
        首处变化比较本机两次模拟的逐笔记录。没有作者成交清单，不能据此确定作者采用了哪种口径。</p>""")
        lines.extend(('<div class="scroll"><table><thead><tr><th>单项改动</th><th>闭合笔数</th><th>累计收益</th><th>变化</th><th>距原文</th><th>首处变化</th></tr></thead><tbody>',
                      "".join(rows), "</tbody></table></div>"))
        if result["count_delta"] and result["delta"] is not None:
            for p in probes:
                if p.get("count_gap") == 0 and abs(p["gap_pp"]) >= 1:
                    lines.append(f"<p class='notice'>{esc(p['label'])}可使笔数一致，但收益仍差 {p['gap_pp']:+.2f} 个百分点。</p>")
                    break
    tests = result["sensitivity"]
    if tests:
        lines.append("<h3>相邻参数 · 留后期</h3><p class='muted'>单边 10 bp，永续计资金费。仅扰动首个可调整窗口，不选取最佳参数。</p>")
        lines.append(items([t["label"]+"　"+(t["error"] if "error" in t else
                     f"{t['trades']} 笔 · "+(pct(t["total"]) if t["trades"] else "无交易")) for t in tests]))
    else:
        lines.append("<p class='muted'>没有可用的相邻窗口，参数扰动项未计分。</p>")
    return "".join(lines)


def card(number, result, folder):
    r = result["rule"]
    name = esc(r["name"])
    if "error" in result:
        return ""
    test = result["test"]
    article, standard = result["results"]["base"][:2]
    markets = {"spot":"现货", "perp":"永续", "us":"美股复权", "cn":"A 股前复权", "unspecified":"原文未明示"}
    entry = " 且 ".join(map(condition, r["entry"])) or "按指定时间"
    if r["setup"]:
        if r["rebound_pct"]:
            entry = "从触发以来最低收盘价反弹 " + pct(r["rebound_pct"])
        entry = "先满足 " + " 且 ".join(map(condition, r["setup"])) + "，随后 " + entry
    if r["entry_hours"]:
        entry += " · UTC 入场小时 " + ", ".join(map(str,r["entry_hours"]))
    joiner = " 或 " if r["exit_mode"] == "any" else " 且 "
    exits = [joiner.join(map(condition, r["exit"]))] if r["exit"] else []
    if exits and r["exit_bars"]>1:
        exits[0] += f" 连续 {r['exit_bars']} 根"
    if r["before_funding"]:
        exits.append("结算前小时收盘")
    elif r["hold"]:
        exits.append(f"持有 {r['hold']} 根")
    if r["stop_pct"]:
        exits.append("入场价止损 " + pct(r["stop_pct"]))
    if r["trailing_pct"]:
        exits.append("按已完成小时最有利价格移动止损 " + pct(r["trailing_pct"]))
    claim = "未披露" if r["claim_pct"] == -999 else f"{r['claim_pct']:+g}%"
    diff = "—" if result["delta"] is None else f"{result['delta']:+.2f}"
    headline = metrics([("原文累计收益",claim), ("按提取条件",outcome(article)),
                        ("差距 · 百分点",diff), ("统一成本",outcome(standard))])
    original_count = r["claim_trades"] if r["claim_trades"]>=0 else "未披露"
    split_names = {"article":"提取条件","standard":"统一成本","train":"前段","test":"测试段"}
    rows = []
    for variant, records in result["results"].items():
        for row in records:
            label = split_names[row["split"]] + ("" if variant=="base" else " · "+esc(variant))
            style = "focus" if row == test else ""
            rows.append(f"""<tr class="{style}"><td>{label}</td><td>{row['bps']}</td>
            <td>{'计入' if row['funding_on'] else '无'}</td><td>{row['trades']}</td>
            <td>{outcome(row)}</td><td>{pct(row['drawdown'])}</td><td>{pct(row['ex_best'])}</td></tr>""")
    market = markets[result['market']]
    reported = markets[r["market"]]
    requested = r["start"]+" 至 "+r["end"]
    direction = {"both":"双向反手","short":"做空","long":"做多"}[r["side"]]
    first, second = ("转多","转空") if r["side"]=="both" else ("入场","退出")
    quotes = ("<details><summary>查看收益与笔数引文</summary>"+items(r["claim_evidence"])+"</details>"
              if r["claim_evidence"] else "")
    return f"""<section><div class="row"><small>{r['symbol']} · {market} · {direction} · {r['interval']}</small>
    <span class="tag">{result['status']}</span></div><h2>{name}</h2>
    {headline}<p>闭合交易　原文 {original_count} / 重算 {article['trades']}　·　期末未平 {article['marked']}</p>
    <p class="notice">复现核对　累计收益与闭合笔数通过汇总校验。未核对作者的逐笔成交。</p>
    {evidence(result)}{quotes}<blockquote>{esc(r['evidence'])}</blockquote>
    <details><summary>逐项查看原文证据</summary>{proof_html(r)}</details>
    <p>{first}　{entry}</p><p>{second}　{' 或 '.join(exits)}</p>
    <p>原文　{reported} · {esc(requested)}</p>
    <p>执行　{market} · {article['start'][:10]} 至 {article['end'][:10]} · 仓位 {pct(r['size'])}</p>
    <p class="muted">提取条件采用单边 {article['bps']} bp · {'计入资金费' if article['funding_on'] else '无资金费'} · 统一成本为单边 10 bp，永续计资金费</p>
    <details><summary>查看提取假设</summary>{items(r['assumptions'])}</details>
    {explain(result)}
    <h3>留后测试　{test['start'][:10]} 至 {test['end'][:10]} · {result['verdict']}</h3>
    {metrics([("累计净收益",outcome(test)),("最大回撤",pct(test['drawdown'])),("闭合交易",test['trades']),("胜率",pct(test['win_rate']))])}
    {chart(folder,number) if test['trades'] else ''}
    {items(result['flags'])}
    <h3>成本与参数敏感性</h3><div class="scroll"><table><thead><tr><th>区间与版本</th>
    <th>单边 bp</th><th>资金费</th><th>闭合笔数</th><th>净收益</th><th>最大回撤</th><th>移除最佳一笔</th></tr></thead>
    <tbody>{''.join(rows)}</tbody></table></div></section>"""


def proof_html(rule):
    labels={"entry":"入场", "exit":"退出", "market":"市场与周期","dates":"回测区间","costs":"交易成本"}
    return "".join(f"<h3>{label}</h3>"+items(rule["proof"][key]) for key,label in labels.items())


def render(meta, plan, summaries, folder):
    count = sum("results" in r for r in summaries)
    title = f"{count} 条规则通过汇总核对"
    brief = "　·　".join(esc(r["rule"]["name"]) for r in summaries if "results" in r)
    if len(summaries)>count:
        brief += f"　·　另跳过 {len(summaries)-count} 条候选"
    cards = "".join(card(i, r, folder) for i, r in enumerate(summaries, 1))
    hashes = "".join(f"<p><code>{name}　{value}</code></p>" for name, value in meta["snapshots"].items())
    source = esc(meta["source"])
    if source.startswith("https://"):
        source = f'<a href="{source}" rel="noreferrer">查看原文 ↗</a>'
    warming = "从起始日计算" if meta["options"].get("warmup")=="cold" else "使用可用历史预热"
    return f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>策略复核 · {meta['id']}</title><style>{STYLE}</style>
    <header>{BRAND}<small>V7　/　严格复核　/　{meta['created'][:10]} UTC</small></header><main>
    <div class="hero"><small>{source}　 /　 {esc(meta['parser'])}　 /　 {warming}</small>
    <h1>{title}</h1><p>{brief}</p></div>{cards}
    <section><h2>文章审阅 · AI 提示</h2>{items(plan['issues'])}</section>
    <section><h2>复核口径</h2>
    <p>收盘确认，下一根开盘成交。全期按末根收盘估值，未平仓不计入闭合笔数。前段和测试段约按 70/30 切分，分别空仓起步，末根数据开盘平仓。1 bp = 0.01%。</p>
    <p>币安行情用 UTC，现货日线采用原生日档。美股按复权价，A 股按前复权收益与未复权开盘价核算整手。股票日期为交易所本地交易日。回撤按底层日线或小时收盘权益估算。未模拟盘口或强平。</p>
    <p>汇总接近要求闭合笔数相同、累计收益差小于 1 个百分点。原文引文按字面和数字核对，含义仍需结合上下文。重复选择参数会产生偏差。</p>
    <details><summary>数据指纹与复跑方式</summary>{hashes}
    <p>解压复核包，运行 <code>python3 audit.py --verify run</code>。使用原始成交表可另行逐笔对照。</p></details>
    </section><footer>{meta['id']} · {esc(meta['archive'])}</footer></main></html>"""
