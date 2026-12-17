"""Diversify developmental counterexamples without access to validation records."""
from collections import Counter
from v10 import journal
from research_export import table
from .ingest import RUN


def categories(record):
    tags=set()
    for reason in record["fail"]:
        for needle,label in (("成本","成本"),("延迟","执行"),("平仓","覆盖"),("市场","跨市场"),
                             ("趋势","环境"),("持有","基准"),("匹配","择时"),("净收益","亏损")):
            if needle in reason:
                tags.add(label)
    return tags or {"其他"}


def retrieve(records,size=12,prior=()):
    frequency=Counter(prior)
    reasons=Counter()
    markets=Counter()
    signals=Counter()
    chosen=[]
    available={r["id"]:r for r in records}
    while available and len(chosen)<size:
        def rank(item):
            r=item[1]
            return (frequency[r["id"]],signals[r["rule"]["trigger"]],markets[r["batch"]],
                    -sum(1/(1+reasons[t]) for t in categories(r)),r["id"])
        key,x=min(available.items(),key=rank)
        chosen.append(available.pop(key))
        reasons.update(categories(x))
        markets[x["batch"]]+=1
        signals[x["rule"]["trigger"]]+=1
    return chosen


def report():
    records=journal.history()
    batch=retrieve(records)
    rows=[dict(id=r["id"],origin=r["batch"],categories=sorted(categories(r)),rule=r["rule"],fail=r["fail"])
          for r in batch]
    if rows:
        table(RUN/"recall.csv",rows)
    return dict(records=len(records),selected=len(rows),mechanisms=len({x["rule"]["trigger"] for x in rows}),
                origin=dict(Counter(r["origin"] for r in rows)))
