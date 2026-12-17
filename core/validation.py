"""Fixed-parameter, non-overlapping tests. The original article is never re-fitted."""
from datetime import datetime, timedelta
import csv
import json
from pathlib import Path
import re

import engine
import market
import screening


def windows(start, end, step=24):
    left = datetime.fromisoformat(start)
    right = datetime.fromisoformat(end) + timedelta(hours=1)
    count, remainder = divmod(right - left, timedelta(hours=step))
    if count < 3 or remainder or left.hour % step or left.minute or left.second:
        raise ValueError("留后期不足三根完整信号 K 线或边界未对齐")
    cuts = [left + timedelta(hours=step*(count*i//3)) for i in range(4)]
    return [(a.isoformat(" "), (b-timedelta(hours=1)).isoformat(" ")) for a, b in zip(cuts, cuts[1:])]


def evaluate(rule, symbol, spans):
    spot = rule["market"] == "spot"
    alt = dict(rule, symbol=symbol)
    key = market.dataset(alt) if hasattr(market,"dataset") else symbol + ("_spot" if spot else "")
    bars, digest = market.load(key)
    screening.coverage(alt, bars)
    daily = is_daily(rule)
    step = 1 if daily else engine.STEPS[rule["interval"]]
    if spot and not daily and step < 24:
        bars = [b for b in bars if b.time >= "2023-03-25"]
    index = {bar.time: i for i, bar in enumerate(bars)}
    if daily and symbol == rule["symbol"]:
        start,end = spans[0]
        left,right = index[start],index[end]+1
        if right-left < 6:
            raise ValueError("留后期不足三个双日窗口")
        cuts = [left+(right-left)*j//3 for j in range(4)]
        spans = [(bars[a].time,bars[b-1].time) for a,b in zip(cuts,cuts[1:])]
    prepared = engine.prepare(bars, alt, engine.aggregate(bars, step))
    results = []
    for start, end in spans:
        metrics, _, _ = engine.simulate(bars, alt, start=index[start], end=index[end]+1,
                                        bps=10, funding_on=rule["market"]=="perp", **prepared)
        results.append(metrics)
    return dict(symbol=symbol, snapshot=digest, results=results)


def positive(stats):
    return stats["trades"] > 0 and stats["total"] > 0


def is_daily(rule):
    return rule.get("market") in ("spot","cn","us") and rule["interval"]=="1d"


def peer_symbol(rule):
    if rule.get("market")=="cn":
        return "600036" if rule["symbol"]=="510300" else "510300"
    if rule.get("market")=="us":
        return "QQQ" if rule["symbol"]=="SPY" else "SPY"
    return "ETHUSDT" if rule["symbol"]=="BTCUSDT" else "BTCUSDT"


def check(rule, test):
    peer = peer_symbol(rule)
    result = dict(passed=False, wins=0, errors=[])
    for key, symbol in [("segments", rule["symbol"]), ("peer", peer)]:
        try:
            spans = [(test["start"], test["end"])]
            if key == "segments" and not is_daily(rule):
                spans = windows(*spans[0], step=engine.STEPS[rule["interval"]])
            result[key] = evaluate(rule, symbol, spans)
        except (ValueError, OSError, EOFError, KeyError, csv.Error) as exc:
            result["errors"].append(symbol + " · " + (str(exc) if isinstance(exc, ValueError) else "行情无法校验"))
    result["wins"] = sum(positive(r) for r in result.get("segments", {}).get("results", []))
    result["passed"] = (not result["errors"] and result["wins"] >= 2
                        and positive(result["peer"]["results"][0]))
    return result


def conflicts(article, rule, first, last):
    """Flag explicit single-study timestamps and candle counts for human review."""
    notices = []
    stamp = r"(\d{4}-\d\d-\d\d \d\d:\d\d)"
    bounds = re.findall("first trade to last exit\\s+" + stamp + r"\s+to\s+" + stamp + r"\s+UTC", article, re.I)
    if len(bounds) == 1:
        for label, claimed, actual in zip(("首笔入场", "末笔退出"), bounds[0], (first, last)):
            if actual[:16] != claimed:
                notices.append(f"{label}原文为 {claimed}，本机为 {actual[:16]} UTC，需核对时间戳口径。")
    step = engine.STEPS[rule["interval"]]
    amounts = re.findall(rf"\b(\d[\d,]*) bars of {step} hours?\b", article, re.I)
    if len(amounts) == 1:
        days = (datetime.fromisoformat(rule["end"]) - datetime.fromisoformat(rule["start"])).days+1
        expected = days * 24 // step
        if int(amounts[0].replace(",", "")) != expected:
            notices.append(f"原文提到 {amounts[0]} 根 {step} 小时 K 线，按完整区间应为 {expected:,} 根。")
    return notices


def study(folder, number, row):
    result = check(row["rule"], row["test"])
    with (folder / f"trades-{number}.csv").open() as stream:
        trades = [t for t in csv.DictReader(stream)
                  if t["variant"] == "base" and t["split"] == "article" and t["reason"] != "mark"]
    result["notices"] = conflicts((folder / "article.txt").read_text(), row["rule"],
                                  trades[0]["entry"], trades[-1]["exit"])
    if row["rule"].get("market")=="cn":
        result["notices"].append("前复权行情可能因后续分红回溯变化，缺少逐日可得的复权因子，仅作观察。")
    if result["notices"]:
        result["passed"] = False
    return result


def repeat(folder):
    rows = json.loads((folder / "results.json").read_text())
    return {str(i): study(folder, i, r) for i, r in enumerate(rows, 1) if r.get("results")}


if __name__ == "__main__":
    import sys
    import audit
    folder = Path(sys.argv[1])
    audit.verify(folder)
    output = repeat(folder)
    if len(sys.argv) > 2 and json.loads(Path(sys.argv[2]).read_text()) != output:
        raise SystemExit("附加检验与记录不一致")
    print(json.dumps(output, ensure_ascii=False, indent=2, allow_nan=False))
