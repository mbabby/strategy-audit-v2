"""Paired monthly portfolio tests. No selection using later years."""
from random import Random
from statistics import fmean

from .ideas import BUDGET, scores, select
from .panel import groups

DRAWS = 4999
TRIALS = 2 * BUDGET


def net(obs, bps):
    gross, state = obs
    if state != "ok":
        return gross
    cost = bps / 10000
    return (1+gross) * (1-cost)/(1+cost)-1


def simulate(m, stocks, ranks, idea):
    combined, left, right = scores(idea, ranks)
    chosen = select(combined)

    def portfolio(names, fee=10, when="now"):
        return fmean(net(stocks[s][when], fee) for s in names)

    actual = portfolio(chosen)
    return dict(signal=m["signal"], period=m["period"], count=len(stocks), size=len(chosen),
                net=actual, baseline=portfolio(stocks, 0), left=portfolio(select(left)),
                right=portfolio(select(right)), double=portfolio(chosen, 20),
                late=portfolio(chosen, 10, "late"), late_base=portfolio(stocks, 0, "late"),
                no_entry=sum(stocks[s]["now"][1] == "cash" for s in chosen),
                no_exit=sum(stocks[s]["now"][1] == "lost" for s in chosen),
                symbols=chosen)


def probability(returns, block):
    """One-sided centered circular block bootstrap under a zero-mean null."""
    n, avg = len(returns), fmean(returns)
    if avg <= 0:
        return 1.0
    rng = Random(712000 + block)
    centered = [v-avg for v in returns]
    hits = 1
    for _ in range(DRAWS):
        total = 0
        for j in range(0, n, block):
            i = rng.randrange(n)
            total += sum(centered[(i+k) % n] for k in range(min(block, n-j)))
        hits += total >= n*avg
    return hits / (DRAWS+1)


def stats(rows):
    def avg(field):
        return fmean(r[field] for r in rows)
    excess = [r["net"]-r["baseline"] for r in rows]
    years = sorted({r["signal"][:4] for r in rows})
    yearly = {y: fmean(x for x,r in zip(excess, rows) if r["signal"].startswith(y)) for y in years}
    result = dict(months=len(rows), net=avg("net"), baseline=avg("baseline"), excess=fmean(excess),
                  wins=fmean(x > 0 for x in excess), worst=min(excess), annual=yearly,
                  incremental=avg("net")-max(avg("left"), avg("right")),
                  price_increment=avg("net")-avg("right"),
                  stress=avg("double")-avg("baseline"), delayed=avg("late")-avg("late_base"),
                  missing=sum(r["no_entry"]+r["no_exit"] for r in rows))
    if rows[0]["period"] == "test":
        result["p_adjusted"] = min(1., TRIALS * max(probability(excess, b) for b in (3, 6)))
    return result


def assess(months, idea, financial):
    rows = [simulate(m, stocks, ranks, idea) for m, stocks, ranks in groups(months, financial)]
    report = {p: stats([r for r in rows if r["period"] == p]) for p in ("train", "check", "test")}
    t = report["test"]
    checks = {"验证期超额": report["check"]["excess"] > 0, "留出期超额": t["excess"] > 0,
              "强于两条单因子": t["incremental"] > 0, "双倍成本": t["stress"] > 0,
              "延迟一日": t["delayed"] > 0, "年度一致性": sum(v > 0 for v in t["annual"].values()) >= 2,
              "多重检验": t["p_adjusted"] <= .05, "成交完整": not t["missing"]}
    coverage = min(len(r["stocks"])/r["count"] for r in months)
    failed = [k for k, v in checks.items() if not v]
    if financial:
        failed.append("财报样本受限")
    if coverage < .95:
        failed.append("历史行情覆盖不足")
    return dict(report=report, failed=failed, statistical=all(checks.values()), passed=not failed), rows
