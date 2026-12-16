"""Hourly signals, next-open fills and a cash ledger in units of initial equity."""
import bisect
import copy
import math
import operator
from collections import deque
from itertools import accumulate, groupby
from statistics import fmean

import diagnostics
from market import Bar, DailyBar, capital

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


def rolling_extreme(values, width, minimum):
    """Monotone queue including the current observation. Require a complete window."""
    q = deque()
    start = 0
    compare = operator.le if minimum else operator.ge
    for i, value in enumerate(values):
        if value is None:
            q.clear()
            start = i+1
        else:
            while q and q[0][0] <= i-width:
                q.popleft()
            while q and compare(value, q[-1][1]):
                q.pop()
            q.append((i, value))
        yield q[0][1] if i-start+1 >= width else None


def indicator(bars, cond):
    kind, n, other = cond["indicator"], cond["period"], cond["other"]
    if kind == "funding_p95":
        yield from rate_gap(bars, n)
        return
    close = [bar.close for bar in bars]
    if kind == "rma_gap":
        for price, mean in zip(close, smooth(close, n, 1/n)):
            yield round(price/mean - 1, 12) if mean else None
        return
    if kind == "volume_sma_gap":
        volumes = list(accumulate((b.volume for b in bars), initial=0.))
        for i, bar in enumerate(bars, 1):
            value = volumes[i] - volumes[i-n] if i >= n else 0
            yield round(n*bar.volume/value - 1, 12) if value else None
        return
    if kind in ("wilder_min", "wilder_max"):
        values = indicator(bars, dict(cond, indicator="wilder", other=0))
        yield from rolling_extreme(values, other, kind == "wilder_min")
        return
    if kind == "low_breakout":
        previous = None
        for price, low in zip(close, rolling_extreme((b.low for b in bars), n, True)):
            yield price/previous-1 if previous else None
            previous = low
        return
    if kind == "dema_gap":
        ema = smooth(close, n, 2/(n+1))
        second = smooth(ema[n-1:], n, 2/(n+1))
        for i, price in enumerate(close):
            double = second[i-n+1] if i >= n-1 else None
            dema = 2*ema[i]-double if double is not None else None
            yield round(price/dema-1, 12) if dema and dema > 0 else None
        return
    if kind == "ema_atr":
        atr = indicator(bars, dict(cond, indicator="atr", period=other, other=0))
        for price, mean, width in zip(close, smooth(close, n, 2/(n+1)), atr):
            yield (price-mean)/width if mean is not None and width else None
        return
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
        elif kind in ("rsi", "cmo") and i >= n:
            up = gains[i] - gains[i-n]
            down = up - (close[i] - close[i-n])
            if kind == "cmo":
                value = 100*(close[i]-close[i-n])/(up+down) if up+down > 0 else None
            else:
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
             first_signal=False, setup=None, closes=None, close_tail=False):
    fee = bps / 10000
    side = 1 if rule["side"] == "long" else -1
    size = rule.get("size", 1.)
    stop = rule.get("stop_pct", 0)
    trail = rule.get("trailing_pct", 0)
    rebound = rule.get("rebound_pct", 0)
    both = rule["side"] == "both"
    trough = None
    equity = peak = 1.
    drawdown = 0.
    trades, curve = [], []
    position = None
    funding = 0.
    daily = isinstance(bars[0], DailyBar)
    cn = rule.get("market") == "cn"
    initial = capital(rule) if cn else None
    target = size
    hold = rule["hold"] * (1 if daily else STEPS[rule.get("interval", "1h")])

    def check_open(buying):
        if not cn:
            return
        # Conservative veto at an apparent locked open. Daily data cannot establish queue fills.
        prev = bars[i-1].raw_close
        tick = 0.001 if rule["symbol"]=="510300" else 0.01
        if bar.volume <= 0 or (bar.raw_open >= 1.1*prev-tick if buying else bar.raw_open <= .9*prev+tick):
            raise ValueError("A 股开盘疑似触及交易限制，无法确认成交 " + bar.time[:10])

    def settle(px, reason):
        nonlocal equity, position
        if cn and reason!="mark":
            if position == i:
                raise ValueError("A 股当日买入不可当日卖出")
            check_open(False)
        gross = side * (px/price - 1)
        cost = fee * (1 + (0 if reason == "mark" else px/price))
        net = size * (gross - cost - funding)
        equity *= 1 + net
        trades.append(dict(entry=bars[position].time, exit=bar.time, entry_px=price,
                           exit_px=px, gross=gross, cost=cost, funding=funding,
                           side="long" if side == 1 else "short",
                           size=size, net=net, equity=equity, reason=reason))
        position = None

    armed = setup is None
    for i in range(start, end):
        bar = bars[i]
        can_enter = i > 0 and (first_signal or i > start) and (mark_end or i < end-1)
        direction = 0
        if both and can_enter:
            if entries[i-1] and exits[i-1]:
                raise ValueError("同一时点多空信号冲突，无法反手")
            direction = 1 if entries[i-1] else -1 if exits[i-1] else 0
        if position is not None:
            if funding_on:
                funding += side * (bar.rate or 0.) * bar.open / price
            timed = hold and i - position >= hold
            if both and direction == -side:
                settle(bar.open, "reverse")
            elif (not both and exits[i-1]) or timed:
                settle(bar.open, "hold" if timed else "signal")
            elif i == end-1 and not mark_end:
                settle(bar.open, "boundary")
        if position is None and can_enter and equity > 0:
            enter = bool(direction) if both else armed and entries[i-1]
            if rebound and (closes is None or i-1 in closes):
                observed = bars[i-1].close
                if trough is not None:
                    trough = min(trough, observed)
                    enter = observed >= trough*(1+rebound)
                elif setup[i-1]:
                    trough = observed
            if enter:
                if cn:
                    check_open(True)
                    cash = initial*equity
                    lots = int(cash*target/(100*bar.raw_open*(1+fee)))
                    if not lots:
                        raise ValueError("资金不足一手，无法复核该买入")
                    size = lots*100*bar.raw_open/cash
                if both:
                    side = direction
                position, price, funding, best = i, bar.open, 0., bar.open
                trough = None
                armed = setup is None
            elif setup is not None and setup[i-1]:
                armed = True
        if position is not None and (stop or trail):
            level, reason = price*(1-side*stop), "stop"
            # Only completed hours can ratchet the next stop.
            moving = best*(1-side*trail)
            if trail and (not stop or side*(moving-level) > 0):
                level, reason = moving, "trailing"
            if side == 1 and bar.low <= level:
                settle(min(level, bar.open), reason)
            elif side == -1 and bar.high >= level:
                settle(max(level, bar.open), reason)
            else:
                best = max(best, bar.high) if side == 1 else min(best, bar.low)
        if position is not None and rule.get("before_funding"):
            settle(bar.close, "pre_settlement_close")
        if position is not None and i == end-1 and mark_end:
            settle(bar.close, "final_close" if close_tail else "mark")
        marked = equity
        if position is not None:
            marked *= 1 + size * (side * (bar.close/price - 1) - funding - fee)
        peak = max(peak, marked)
        drawdown = min(drawdown, marked/peak - 1)
        if marked <= 0:
            raise ValueError("权益耗尽，无法估算强平")
        if daily or bar.time[11:13] == "23" or i in (start, end-1):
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
    if rule["side"] != "long" or any(c["indicator"].startswith("funding") for c in indicators):
        return "perp"
    return "spot"


def prepare(bars, variant, frames):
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
    return dict(entries=entries, exits=exits, setup=setup,
                closes=set(frames[1]) if variant["rebound_pct"] else None)


def diagnose(rule, bars, frames, left, cut, right, fee, use_rate, perp, prepared, original, legs):
    probes, sensitivity = [], []
    for label, alt in diagnostics.perturbations(rule):
        try:
            data = prepare(bars, alt, frames)
            stats, _, _ = simulate(bars, alt, **data, start=cut, end=right, bps=10, funding_on=perp)
            sensitivity.append(dict(label=label, total=stats["total"], trades=stats["trades"]))
        except ValueError as exc:
            sensitivity.append(dict(label=label, error=str(exc)))
    if rule["claim_pct"] == -999 and rule["claim_trades"] < 0:
        return probes, sensitivity

    def attempt(label, *, series=bars, start=left, end=right, bps=fee, charge=use_rate,
                alt=rule, close_tail=False):
        try:
            data = prepared
            if series is not bars or alt is not rule:
                buckets = frames if series is bars else aggregate(series, 1 if isinstance(series[0], DailyBar) else STEPS[rule["interval"]])
                data = prepare(series, alt, buckets)
            stats, trades, _ = simulate(series, alt, **data, start=start, end=end, bps=bps,
                                         funding_on=charge, mark_end=True, first_signal=True,
                                         close_tail=close_tail)
            probes.append(diagnostics.probe(label, rule, original, legs, stats, trades))
        except ValueError as exc:
            probes.append(dict(label=label,error=str(exc)))
    attempt("去除单边成本" if fee else "单边成本设为 10 bp", bps=0 if fee else 10)
    if perp:
        attempt("不计资金费" if use_rate else "计入资金费", charge=not use_rate)
    if left:
        attempt("关闭历史预热", series=bars[left:right], start=0, end=right-left)
    if original["marked"]:
        attempt("期末收盘平仓并扣费", close_tail=True)
    if rule["end"] == bars[right-1].time[:10]:
        before = right-1
        while before > left and bars[before-1].time[:10] == rule["end"]:
            before -= 1
        if before-left >= 2*(1 if isinstance(bars[0],DailyBar) else STEPS[rule["interval"]]):
            attempt("不含结束日", end=before)
    alt = diagnostics.alternate_rsi(rule)
    if alt:
        attempt("互换 Wilder 与简单 RSI", alt=alt)
    return probes, sensitivity


def study(rule, bars, options=None, *, strict=False):
    from extract import upgrade
    rule = upgrade(rule)
    options = options or {}
    if strict:
        import screening
        screening.require(not options, "dates", "严格复核不覆盖原文参数")
        screening.eligibility(rule)
        screening.coverage(rule, bars)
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
    if rule["inferred_dates"]:
        flags.append("原文时间边界有推断，仅作情景试算。")
    if rule["rebound_pct"]:
        flags.append("触发后按信号周期收盘价跟踪最低价，反弹确认后下一期开盘入场。")
    if rule["trailing_pct"]:
        flags.append("移动止损按已完成小时更新，入场小时从开仓价起算。")
    if rule["fee_bps"] < 0:
        flags.append("未给出单边成本，按 10 bp 试算。")
    daily = isinstance(bars[0], DailyBar)
    calendar_start = "2020-01-01" if daily and rule["market"]=="cn" else bars[0].time[:10]
    if start < calendar_start or end > bars[-1].time[:10]:
        flags.append("请求区间超出快照，已按可用行情截取。")
    step = 1 if daily else STEPS[rule["interval"]]
    actual = settings(rule)
    if daily and actual=="cn":
        flags.append("前复权收益，原价核算整手。单边成本为合计假设，未拆分印花税、最低佣金或排队成交。")
    if daily and actual=="us":
        flags.append("按含分派的复权价格计算，允许分股，不模拟税费差异。")
    if actual == "spot" and not daily and step < 24:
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
    frames = aggregate(bars,step)
    # Align splits to actual bucket boundaries even when an earlier hour is missing.
    boundaries = [i+1 for i in frames[1] if left < i+1 < right]
    if not boundaries:
        raise ValueError("样本无法切分")
    cut = boundaries[max(0, int((len(boundaries)+1)*.7)-1)]
    if not daily and start == "2021-01-01" and end == "2026-11-30":
        cut = next(i for i,b in enumerate(bars) if b.time.startswith("2025-02-21"))
    if not left < cut < right or right-cut < 2:
        raise ValueError("样本无法切分")
    ledger, results, curve = [], {}, []
    fee = rule["fee_bps"] if rule["fee_bps"] >= 0 else 10
    perp = actual == "perp"
    use_rate = perp and rule["funding"] != "exclude"
    if perp and rule["funding"] == "unknown":
        flags.append("原文未明确资金费，默认计入。")
    for name, variant in variants(rule):
        prepared = prepare(bars, variant, frames)
        scenarios = [("train",left,cut,10,perp), ("test",cut,right,10,perp)]
        if name == "base":
            scenarios = [("article",left,right,fee,use_rate), ("standard",left,right,10,perp),
                         ("train",left,cut,10,perp)] + [("test",cut,right,bps,perp) for bps in FEES]
        rows = []
        results[name] = rows
        for split, a, b, bps, charge in scenarios:
            whole = split in ("article", "standard")
            stats, trades, points = simulate(bars, variant, **prepared, start=a, end=b, bps=bps,
                                              funding_on=charge, mark_end=whole, first_signal=whole)
            if split == "article":
                if strict:
                    screening.compare(rule, stats)
                probes, sensitivity = diagnose(rule, bars, frames, left, cut, right, fee, use_rate,
                                               perp, prepared, stats, trades)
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
    checks = diagnostics.claim_checks(rule)
    if (delta is not None and not checks["percent"]) or (count_delta is not None and not checks["trades"]):
        flags.append("原文数字引文不完整，提取的对照值尚待人工核对。")
    if not original["trades"] and not original["marked"]:
        status = "无交易"
    elif (options or rule["market"] == "unspecified" or not dated or rule["fee_bps"] < 0
          or rule["inferred_dates"] or rule["rebound_pct"] or rule["trailing_pct"]
          or (perp and rule["funding"] == "unknown") or start != rule["start"]
          or end != rule["end"] or any("截取" in x for x in flags)):
        status = "情景回测"
    elif delta is None or count_delta is None:
        status = "缺原文对照"
    elif abs(delta) >= 1 or count_delta:
        status = "复现有差异"
    else:
        status = "汇总接近"
    if status == "汇总接近" and not all(checks.values()):
        status = "缺原文对照"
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
        flags.append("按日收盘估算的最大回撤超过 30%。" if daily else "按小时收盘估算的最大回撤超过 30%。")
    if results["base"][2]["total"] > 0 >= test["total"] and test["trades"]:
        flags.append("前段盈利但留后期不再盈利，存在过拟合或市场变化风险。")
    if any(s.get("trades") and (s["total"] > 0) != (test["total"] > 0) for s in sensitivity) and test["trades"]:
        flags.append("相邻参数使留后收益发生盈亏切换，结果依赖参数。")
    if any("error" in s or not s.get("trades") for s in sensitivity):
        flags.append("部分参数试算没有完整交易或无法执行，稳健性证据不足。")
    score = diagnostics.robustness(results, sensitivity) if strict else diagnostics.score(status, rule, results, sensitivity)
    if len(results) > 1:
        counts = [rows[-1]["trades"] for rows in results.values()]
        if len(set(counts)) > 1:
            flags.append(f"改变分位窗口或边界后，测试期笔数在 {min(counts)} 到 {max(counts)} 之间变化。")
    verdict = "样本不足" if test["trades"] < 100 else "需复核" if flags else "待验证"
    return dict(rule=rule, results=results, test=test, flags=flags, verdict=verdict, status=status,
                market=actual, delta=delta, count_delta=count_delta, probes=probes,
                sensitivity=sensitivity, score=score), ledger, curve
