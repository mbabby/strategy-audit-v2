"""Walk-forward screens, held-out evaluation and paired uncertainty estimates."""
from statistics import fmean
from collections import defaultdict
from random import Random

from factors.evaluate import probability
from factors.panel import rank
from factors.ideas import scores, select
from .learning import FIELDS, ROUNDS, SLOTS, ARMS

STAGES = (("2014","2016"),("2017","2018"),("2019","2020"),("2021","2022"),("2023","2025"))
BUDGET = ROUNDS*len(SLOTS)*len(ARMS)


def window(months, stage):
    start, end = STAGES[stage]
    subset = [m for m in months if m["signal"][:4]>=start and m["end"][:4]<=end]
    # V12's common archive also omits Nov/Dec 2019 (its train/check boundary).
    expected = [f"{y}-{k:02}" for y in range(int(start),int(end)+1)
                for k in range(1,13) if not (k>10 and y in (2019,int(end)))]
    if [m["signal"][:7] for m in subset] != expected:
        raise ValueError("missing or overlapping period")
    return subset


def prepare(m):
    stocks = m["stocks"]
    ranks = {k: rank({s:r["x"][k] for s,r in stocks.items()}) for k in FIELDS}
    pools = defaultdict(list)
    for s,r in stocks.items():
        pools[r["sic"][:2]].append(s)
    peers = {}
    for s,r in stocks.items():
        names = [v for v in pools[r["sic"][:2]] if v!=s]
        peers[s] = sorted(names,key=lambda v:(abs(stocks[v]["beta"]-r["beta"]),v))[:3]
    return m, ranks, peers


def returns(obs, cost=10, adverse=False):
    if obs["state"] == "cash":
        return 0.
    rate = cost/10000
    return (1+obs["stress" if adverse else "r"])*(1-rate)/(1+rate)-1


def portfolio(prepped, rule):
    m, ranks, peers = prepped
    stocks = m["stocks"]
    legs = [rule[k].split("_",1)[::-1] for k in ("first","second")]
    total, a, b = scores(dict(legs=legs,operation=rule["op"]),ranks)
    chosen = select(total)
    def avg(names, cost=10, when="now", adverse=False):
        return fmean(returns(stocks[s][when],cost,adverse) for s in names)
    active = avg(chosen)
    # Only matched names enter either side of this diagnostic. Reuse of controls is allowed.
    paired = [s for s in chosen if peers[s]]
    paired_gain = fmean(avg([s])-avg(peers[s],0) for s in paired) if paired else 0.
    baseline = avg(stocks,0)
    return dict(signal=m["signal"], symbols=chosen, net=active, base=baseline,
                excess=active-baseline, first=active-avg(select(a)), second=active-avg(select(b)),
                matched=paired_gain, paired=len(paired)/len(chosen),
                double=avg(chosen,20)-baseline, delayed=avg(chosen,when="late")-avg(stocks,0,"late"),
                adverse=avg(chosen,adverse=True)-avg(stocks,0,adverse=True),
                unresolved=sum(any(stocks[s][w]["state"] in ("cash","unresolved") for w in ("now","late"))
                               for s in chosen))


def summarize(rows):
    summary = {k:fmean(r[k] for r in rows) for k in
               ("excess","net","base","matched","paired","double","delayed","adverse")}
    summary.update(months=len(rows), single=min(fmean(r[k] for r in rows) for k in ("first","second")),
                   unresolved=sum(r["unresolved"] for r in rows), worst=min(r["excess"] for r in rows),
                   wins=fmean(r["excess"]>0 for r in rows))
    return summary


def feedback(rows):
    if any(r["signal"] >= "2023" for r in rows):
        raise ValueError("holdout feedback forbidden")
    a = summarize(rows)
    tests = {"excess":"跑输等权","single":"不如较强单因子","matched":"同行业相近风险无优势",
             "double":"成本敏感","delayed":"延迟失效","adverse":"退出价敏感"}
    return dict(bp={k:round(a[k]*1e4,2) for k in [*tests,"worst"]},
                failures=[label for k,label in tests.items() if a[k]<=0],
                wins=round(a["wins"],3), missing=a["unresolved"])


def compare(rows):
    """All proposals contribute equally. The unit of analysis is a month."""
    control, learning = [[fmean(day["excess"] for day in items)
                          for items in zip(*[rows[arm][s] for s in SLOTS])] for arm in ARMS]
    diff = [a-b for a,b in zip(learning,control)]
    return dict(control=fmean(control), learning=fmean(learning), difference=fmean(diff),
                wins=sum(v>0 for v in diff), months=len(diff)),diff


def confidence(values):
    # Circular 6-month blocks preserve cross-strategy dependence within each month.
    rng = Random(13001)
    means = []
    n = len(values)
    for _ in range(4999):
        sample = []
        while len(sample) < n:
            i = rng.randrange(n)
            sample.extend(values[(i+k)%n] for k in range(6))
        means.append(fmean(sample[:n]))
    means.sort()
    return [means[124],means[-125]]


def grade(rows, development, valid, coverage):
    stats = summarize(rows)
    x = [r["excess"] for r in rows]
    stats["adjusted_p"] = min(1.,BUDGET * max(probability(x,b) for b in (3,6)))
    checks = {"mutation":valid,"walk_forward":development["excess"]>0,
              "holdout":stats["excess"]>0,"single":stats["single"]>0,
              "industry_beta":stats["matched"]>0 and stats["paired"]>=.8,
              "cost":stats["double"]>0,"delay":stats["delayed"]>0,
              "exit":stats["adverse"]>0 and not stats["unresolved"],
              "multiplicity":stats["adjusted_p"]<=.05,
              "coverage":coverage["min_price"]>=.95 and coverage["min_joint"]>=.80}
    stats["failed"] = [k for k,v in checks.items() if not v]
    return stats
