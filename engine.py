"""Hourly signals, next-open fills and a cash ledger in units of initial equity."""
import bisect
import copy
import math
import operator
from collections import deque
from itertools import accumulate, groupby
from datetime import date, timedelta
from statistics import fmean

from market import Bar

OPS = {">": operator.gt, "<": operator.lt, ">=": operator.ge, "<=": operator.le}
FEES = (0, 5, 10, 20)


def rate_gap(bars, days):
    history = deque()
    ordered = []
    gap = None
    size = days * 3
    for bar in bars:
        if bar.rate is not None:
            if len(history) == size:
                rank = .95 * (size - 1)
                lo = int(rank)
                cutoff = ordered[lo] + (rank - lo) * (ordered[lo + 1] - ordered[lo])
                gap = bar.rate - cutoff
                ordered.pop(bisect.bisect_left(ordered, history.popleft()))
            history.append(bar.rate)
            bisect.insort(ordered, bar.rate)
        yield gap


STEPS = {"1h": 1, "4h": 4, "1d": 24}


def aggregate(bars, step):
    """Keep the index of the final hourly observation for each closed UTC bucket."""
    if step == 1:
        return bars, range(len(bars))
    def bucket(item):
        stamp = item[1].time
        return stamp[:10], int(stamp[11:13]) // step

    output, last = [], []
    for _, group in groupby(enumerate(bars), bucket):
        rows = list(group)
        parts = [r for _, r in rows]
        output.append(Bar(parts[0].time, parts[0].open, parts[-1].close, None,
                          max(r.high for r in parts), min(r.low for r in parts),
                          sum(r.volume for r in parts)))
        last.append(rows[-1][0])
    return output, last


def smooth(values, n, weight):
    result = [None] * len(values)
    if n <= len(values):
        result[n-1] = fmean(values[:n])
        for i in range(n, len(values)):
            result[i] = result[i-1] + weight * (values[i] - result[i-1])
    return result


def indicator(bars, cond):
    kind, n, other = cond["indicator"], cond["period"], cond["other"]
    if kind == "funding_p95":
        yield from rate_gap(bars, n)
        return
    close = [bar.close for bar in bars]
    if kind == "ema_gap":
        fast = smooth(close, n, 2/(n+1))
        slow = smooth(close, other, 2/(other+1))
        for a, b in zip(fast, slow):
            yield None if a is None or b is None else round(a/b-1, 12)
        return
    if kind == "atr":
        tr = [max(r.high, close[i-1])-min(r.low, close[i-1]) if i else r.high-r.low
              for i, r in enumerate(bars)]
        yield from smooth(tr, n, 1/n)
        return
    changes = [b-a for a, b in zip(close, close[1:])]
    if kind == "wilder":
        yield None
        gains = smooth([max(x, 0) for x in changes], n, 1/n)
        losses = smooth([max(-x, 0) for x in changes], n, 1/n)
        for gain, loss in zip(gains, losses):
            if gain is None:
                yield None
            else:
                yield 100*gain/(gain+loss) if gain+loss else 50.
        return
    total = list(accumulate(close, initial=0.))
    squares = list(accumulate((x*x for x in close), initial=0.))
    gains = list(accumulate((max(x, 0) for x in changes), initial=0.))
    rate = None
    highs = deque()
    for i, bar in enumerate(bars):
        if bar.rate is not None:
            rate = bar.rate
        value = None
        if kind == "funding":
            value = rate
        elif kind == "utc_hour":
            value = int(bar.time[11:13])
        elif kind == "vwap_gap":
            if not i or bars[i-1].time[:10] != bar.time[:10]:
                turnover = volume = 0.
            turnover += (bar.high+bar.low+bar.close)/3 * bar.volume
            volume += bar.volume
            if turnover:
                value = bar.close*volume/turnover-1
        elif kind == "bb_z" and i+1 >= n:
            mean = (total[i+1]-total[i+1-n])/n
            variance = (squares[i+1]-squares[i+1-n])/n - mean**2
            if variance > 0:
                value = (bar.close-mean)/math.sqrt(variance)
        elif kind == "sma_gap" and i + 1 >= max(n, other):
            a = (total[i+1] - total[i+1-n]) / n
            b = (total[i+1] - total[i+1-other]) / other
            value = round(a/b - 1, 12)
        elif kind == "return" and i >= n:
            value = round(close[i]/close[i-n] - 1, 12)
        elif kind == "rsi" and i >= n:
            up = gains[i] - gains[i-n]
            down = up - (close[i] - close[i-n])
            value = 100*up/(up+down) if up+down > 0 else 50.
        elif kind in ("breakout", "high_breakout", "volume_breakout"):
            current = bar.volume if kind == "volume_breakout" else bar.close
            if i >= n and highs[0][1]:
                value = current / highs[0][1] - 1
            reference = bar.high if kind == "high_breakout" else current
            while highs and highs[0][0] <= i-n:
                highs.popleft()
            while highs and reference >= highs[-1][1]:
                highs.pop()
            highs.append((i, reference))
        yield value


def triggered(previous, value, cond):
    op, level = cond["op"], cond["value"]
    if value is None:
        return False
    if op == "cross_up":
        return previous is not None and previous <= level < value
    if op == "cross_down":
        return previous is not None and previous >= level > value
    return OPS[op](value, level)


def signals(hourly, conditions, frames=None, mode="all"):
    output = [False]*len(hourly)
    if not conditions:
        return output
    bars, indexes = frames or (hourly, range(len(hourly)))
    columns = []
    for cond in conditions:
        funding = cond["indicator"].startswith("funding")
        series = list(indicator(hourly if funding else bars, cond))
        if funding:
            series = [series[i] for i in indexes]
        columns.append([triggered(series[i-1] if i else None, v, cond) for i, v in enumerate(series)])
    combine = all if mode == "all" else any
    for i, row in zip(indexes, zip(*columns)):
        output[i] = combine(row)
    return output


def simulate(bars, rule, entries, exits, start, end, bps, *, funding_on=True, mark_end=False,
             first_signal=False, setup=None):
    fee = bps / 10000
    side = 1 if rule["side"] == "long" else -1
    size = rule.get("size", 1.)
    stop = rule.get("stop_pct", 0)
    equity = peak = 1.
    drawdown = 0.
    trades, curve = [], []
    position = None
    funding = 0.
    hold = rule["hold"] * STEPS[rule.get("interval", "1h")]

    def settle(px, reason):
        nonlocal equity, position
        gross = side * (px/price - 1)
        cost = fee * (1 + (0 if reason == "mark" else px/price))
        net = size * (gross - cost - funding)
        equity *= 1 + net
        trades.append(dict(entry=bars[position].time, exit=bar.time, entry_px=price,
                           exit_px=px, gross=gross, cost=cost, funding=funding,
                           size=size, net=net, equity=equity, reason=reason))
        position = None

    armed = setup is None
    for i in range(start, end):
        bar = bars[i]
        if position is not None:
            if funding_on:
                funding += side * (bar.rate or 0.) * bar.open / price
            timed = hold and i - position >= hold
            if exits[i-1] or timed or (i == end-1 and not mark_end):
                settle(bar.open, "hold" if timed else "signal" if exits[i-1] else "boundary")
        can_enter = i > 0 and (first_signal or i > start) and (mark_end or i < end-1)
        if position is None and can_enter and equity > 0:
            if armed and entries[i-1]:
                position, price, funding = i, bar.open, 0.
                armed = setup is None
            elif setup is not None and setup[i-1]:
                armed = True
        if position is not None and stop:
            level = price * (1-side*stop)
            if side == 1 and bar.low <= level:
                settle(min(level, bar.open), "stop")
            elif side == -1 and bar.high >= level:
                settle(max(level, bar.open), "stop")
        if position is not None and rule.get("before_funding"):
            settle(bar.close, "pre_settlement_close")
        if position is not None and i == end-1 and mark_end:
            settle(bar.close, "mark")
        marked = equity
        if position is not None:
            marked *= 1 + size * (side * (bar.close/price - 1) - funding - fee)
        peak = max(peak, marked)
        drawdown = min(drawdown, marked/peak - 1)
        if marked <= 0:
            raise ValueError("权益耗尽，无法估算强平")
        if bar.time[11:13] == "23" or i in (start, end-1):
            benchmark = bar.open if i == end-1 and not mark_end else bar.close
            curve.append([bar.time, marked, benchmark / bars[start].open])
    returns = [t["net"] for t in trades if t["reason"] != "mark"]
    stats = dict(trades=len(returns), marked=len(trades)-len(returns), total=equity-1, drawdown=drawdown,
                 win_rate=sum(r > 0 for r in returns)/len(returns) if returns else None,
                 ex_best=equity/(1+max(returns))-1 if returns else None,
                 benchmark=curve[-1][2]-1, start=bars[start].time, end=bars[end-1].time)
    return stats, trades, curve


def variants(rule):
    yield "base", rule
    if any(c["indicator"] == "funding_p95" for c in rule["entry"] + rule["exit"]):
        for days in (365, 90):
            for op in (">", ">="):
                alt = copy.deepcopy(rule)
                for cond in alt["entry"] + alt["exit"]:
                    if cond["indicator"] == "funding_p95" and cond["op"] in (">", ">="):
                        cond.update(period=days, op=op)
                if alt != rule:
                    yield f"{days} 天 {op}", alt


def settings(rule):
    indicators = rule.get("setup", []) + rule["entry"] + rule["exit"]
    if rule["market"] != "unspecified":
        return rule["market"]
    if rule["side"] == "short" or any(c["indicator"].startswith("funding") for c in indicators):
        return "perp"
    return "spot"


def study(rule, bars, options=None):
    from extract import upgrade
    rule = upgrade(rule)
    options = options or {}
    start = options.get("start") or rule["start"]
    end = options.get("end") or rule["end"]
    dated = start != "-" and end != "-"
    start = start if start != "-" else "2021-01-01"
    end = end if end != "-" else "2026-11-30"
    if start > end or end < bars[0].time[:10] or start > bars[-1].time[:10]:
        raise ValueError("指定区间无可用数据或起止日期无效")
    flags = []
    if rule["market"] == "unspecified":
        flags.append("原文市场未明确，本次按" + ("现货" if settings(rule)=="spot" else "永续") + "试算。")
    if not dated:
        flags.append("缺少完整起止日期，使用快照内的默认区间。")
    if rule["fee_bps"] < 0:
        flags.append("未给出单边成本，按 10 bp 试算。")
    if start < bars[0].time[:10] or end > bars[-1].time[:10]:
        flags.append("请求区间超出快照，已按可用行情截取。")
    step = STEPS[rule["interval"]]
    actual = settings(rule)
    if actual == "spot" and step < 24:
        if start <= "2023-03-24":
            flags.append("现货小时前段有缺口，小时和四小时试算从 2023-04-01 起。")
            start = "2023-04-01"
            if end < start:
                raise ValueError("小时现货连续历史不足，无法覆盖指定区间")
        bars = [b for b in bars if b.time >= "2023-03-25"]
    if actual == "spot" and step == 24 and start <= "2023-03-24":
        flags.append("部分现货日内有缺失小时，按实际可用小时线聚合。")
    left = next(i for i,b in enumerate(bars) if b.time[:10] >= start)
    right = next((i for i,b in enumerate(bars) if b.time[:10] > end), len(bars))
    if options.get("warmup") == "cold":
        bars = bars[left:right]
        right, left = len(bars), 0
        flags.append("关闭历史预热，指标从区间首根开始计算。")
    if right-left < 2*step:
        raise ValueError("不足两根完整周期")
    cut = left + int((right-left)*.7)//step*step
    if start == "2021-01-01" and end == "2026-11-30":
        cut = next(i for i,b in enumerate(bars) if b.time.startswith("2025-02-21"))
    if not left < cut < right or right-cut < 2:
        raise ValueError("样本无法切分")
    frames = aggregate(bars,step)
    ledger, results, curve = [], {}, []
    fee = rule["fee_bps"] if rule["fee_bps"] >= 0 else 10
    perp = actual == "perp"
    use_rate = perp and rule["funding"] != "exclude"
    if perp and rule["funding"] == "unknown":
        flags.append("原文未明确资金费，默认计入。")
    for name, variant in variants(rule):
        entries = signals(bars, variant["entry"], frames)
        setup = signals(bars, variant["setup"], frames) if variant["setup"] else None
        if variant["entry_hours"]:
            for i in frames[1]:
                if i+1 < len(bars):
                    allowed = int(bars[i+1].time[11:13]) in variant["entry_hours"]
                    entries[i] = allowed and (not variant["entry"] or entries[i])
        exits = signals(bars, variant["exit"], frames, variant["exit_mode"])
        if variant["exit_bars"] > 1:
            streak = 0
            for i in frames[1]:
                streak = streak+1 if exits[i] else 0
                exits[i] = streak >= variant["exit_bars"]
        scenarios = [("train",left,cut,10,perp), ("test",cut,right,10,perp)]
        if name == "base":
            scenarios = [("article",left,right,fee,use_rate), ("standard",left,right,10,perp),
                         ("train",left,cut,10,perp)] + [("test",cut,right,bps,perp) for bps in FEES]
        rows = []
        results[name] = rows
        for split, a, b, bps, charge in scenarios:
            whole = split in ("article", "standard")
            stats, trades, points = simulate(bars, variant, entries, exits, a, b, bps,
                                              funding_on=charge, mark_end=whole, first_signal=whole, setup=setup)
            rows.append(dict(split=split,bps=bps,funding_on=charge,**stats))
            if whole or bps == 10:
                ledger.extend(dict(variant=name, split=split, **t) for t in trades)
                if split == "test" and name == "base":
                    curve = points
    by_fee = {row["bps"]: row for row in results["base"] if row["split"] == "test"}
    test = by_fee[10]
    original = results["base"][0]
    delta = None if rule["claim_pct"] == -999 else original["total"]*100 - rule["claim_pct"]
    count_delta = None if rule["claim_trades"] < 0 else original["trades"] - rule["claim_trades"]
    if delta is not None and abs(delta) >= 1:
        flags.append(f"累计收益较原文相差 {delta:+.2f} 个百分点。")
    if count_delta:
        flags.append(f"闭合笔数与原文相差 {count_delta:+d} 笔。")
    if not original["trades"] and not original["marked"]:
        status = "无交易"
    elif (options or rule["market"] == "unspecified" or not dated or rule["fee_bps"] < 0
          or (perp and rule["funding"] == "unknown") or start != rule["start"]
          or end != rule["end"] or any("截取" in x for x in flags)):
        status = "情景回测"
    elif delta is None or count_delta is None:
        status = "缺原文对照"
    elif abs(delta) >= 1 or count_delta:
        status = "复现有差异"
    else:
        status = "汇总接近"
    if test["trades"] < 100:
        flags.append(f"测试期仅 {test['trades']} 笔完整交易，低于 100 笔观察线。")
    if test["trades"] and test["total"] <= 0:
        flags.append("计入交易成本与资金费后，测试期没有正收益。")
    if test["total"] < test["benchmark"]:
        flags.append("收益低于同区间标的价格涨幅，基准未扣成本。")
    if test["total"] > 0 and test["ex_best"] <= 0:
        flags.append("剔除最赚钱的一笔后，累计收益不再为正。")
    if by_fee[0]["total"] > 0 >= by_fee[20]["total"]:
        flags.append("单边成本从 0 提高到 20 bp 会抹去全部利润。")
    if test["drawdown"] < -.3:
        flags.append("按小时收盘估算的最大回撤超过 30%。")
    if len(results) > 1:
        counts = [rows[-1]["trades"] for rows in results.values()]
        if len(set(counts)) > 1:
            flags.append(f"改变分位窗口或边界后，测试期笔数在 {min(counts)} 到 {max(counts)} 之间变化。")
    verdict = "样本不足" if test["trades"] < 100 else "需复核" if flags else "待验证"
    return dict(rule=rule, results=results, test=test, flags=flags, verdict=verdict, status=status,
                market=actual, delta=delta, count_delta=count_delta), ledger, curve
