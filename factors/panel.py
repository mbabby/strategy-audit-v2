"""Build eligible sets before looking up any forward returns."""
from bisect import bisect_left, bisect_right
from collections import defaultdict
from math import sqrt
from statistics import fmean

from .data import (BASE, DATA, asof, catalog, digest, market, membership, read)
from .filings import ARCHIVE, DIR, available

PERIODS = {"train": ("2014", "2019"), "check": ("2020", "2022"), "test": ("2023", "2025")}
PRICE = dict(momentum="126日至21日前收益", bounce="近21日收益", noise="63日收益波动",
             volume="近5日均量/63日均量", gap="21日平均隔夜收益", high="收盘/126日最高收盘")
ACCOUNT = dict(cash="现金及等价物/资产", equity="股东权益/资产")


def inputs():
    b = catalog.book()
    p = read(DATA / "prices.json")
    raw = (DATA / "sp.csv").read_bytes()
    calendar = (BASE / "US.sessions").read_bytes()
    if market.sha(raw) != p["members"] or market.sha(calendar) != b["inputs"]["US.sessions"]:
        raise ValueError("constituent or calendar mismatch")
    reports = read(ARCHIVE)
    for name, expected in reports["partitions"].items():
        if market.sha((DIR / (name+".parquet")).read_bytes()) != expected:
            raise ValueError("financial partition changed " + name)
    ids = dict(foundation=digest(b), prices=digest(p), financials=digest(reports))
    return ids, membership(raw), read(BASE / "US.sessions"), b["files"], p, reports


def windows(days, period):
    start, stop = PERIODS[period]
    ends = [i for i in range(len(days)-1) if days[i][:7] != days[i+1][:7]]
    for i, j in zip(ends, ends[1:]):
        if i >= 126 and j+2 < len(days) and start <= days[i][:4] and days[j+2][:4] <= stop:
            yield i, j


def features(rows, dates):
    if any(d not in rows for d in dates):
        return None
    recent = [rows[d] for d in dates]
    c = [r[2] for r in recent]
    v = [r[5] for r in recent]
    returns = [c[i]/c[i-1]-1 for i in range(-63, 0)]
    mu = fmean(returns)
    return dict(momentum=c[-22]/c[0]-1, bounce=c[-1]/c[-22]-1,
                noise=sqrt(fmean((r-mu)**2 for r in returns)),
                volume=fmean(v[-5:])/fmean(v[-63:]),
                gap=fmean(recent[i][1]/c[i-1]-1 for i in range(-21, 0)),
                high=c[-1]/max(c[-126:]))


def outcome(rows, entry, exit_day):
    if entry not in rows:
        return [0.0, "cash"]
    if exit_day not in rows:
        return [-1.0, "lost"]
    return [rows[exit_day][1]/rows[entry][1]-1, "ok"]


def build(source, periods):
    ids, hist, days, base, extra, statements = source
    dates = sorted(hist)
    index = defaultdict(list)
    months = []
    for period in periods:
        for i, j in windows(days, period):
            d = days[i]
            names = asof(hist, dates, d)
            month = dict(signal=d, member_date=dates[bisect_right(dates, d)-1],
                         period=period, count=len(names), entry=days[i+1], exit=days[j+1],
                         delayed_entry=days[i+2], delayed_exit=days[j+2], stocks={})
            months.append(month)
            for s in names:
                index[s].append((month, i))
    if not months:
        raise ValueError("empty archive")
    for s in sorted(index):
        key = "US." + s
        if key in base:
            root, sha = BASE, base[key]
        elif s in extra["files"]:
            root, sha = DATA, extra["files"][s]
        else:
            continue
        quotes, _ = catalog.file_rows(root / "US" / (s+".gz"), sha)
        rows = {r[0]: r for r in quotes if r[0] <= months[-1]["delayed_exit"]}
        for m, i in index[s]:
            x = features(rows, days[i-126:i+1])
            if x is None:
                continue
            report = available(statements["records"].get(s, ()), m["signal"])
            if report:
                x.update(report["ratios"])
            m["stocks"][s] = dict(x=x, report=report, now=outcome(rows, m["entry"], m["exit"]),
                                    late=outcome(rows, m["delayed_entry"], m["delayed_exit"]))
    return months


def rank(values):
    ordered = sorted(values.values())
    n = len(ordered)
    return {s: (bisect_left(ordered, x) + bisect_right(ordered, x)) / (2*n)
            for s, x in values.items()}


def groups(months, financial):
    fields = list(PRICE) + (list(ACCOUNT) if financial else [])
    for m in months:
        stocks = {s: r for s, r in m["stocks"].items() if not financial or r["report"]}
        if len(stocks) < 20:
            raise ValueError("too few observable securities " + m["signal"])
        ranks = {k: rank({s: r["x"][k] for s, r in stocks.items()}) for k in fields}
        yield m, stocks, ranks
