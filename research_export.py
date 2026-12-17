"""Offline export of verified local source batches. No article bodies in the tables."""
import csv
import io
import json
from pathlib import Path

import market
import research
import research_view
import transport


def cell(x):
    if isinstance(x,(list,dict)):
        x=json.dumps(x,ensure_ascii=False)
    if isinstance(x,str) and x.lstrip().startswith(("=","+","-","@")):
        return "'"+x
    return x


def table(path,rows):
    out=io.StringIO()
    writer=csv.DictWriter(out,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
    writer.writeheader()
    writer.writerows({k:cell(v) for k,v in row.items()} for row in rows)
    market.atomic_save(path,out.getvalue().encode("utf-8-sig"))


def verified():
    data=[]
    for p in sorted(research.ROOT.glob("*/result.json"),key=lambda f:f.stat().st_mtime_ns,reverse=True):
        data.append(research.verify(p.parent))
    if not data:
        raise ValueError("未找到研究批次")
    return research_view.combined(data)


def export(d,out):
    out.mkdir(parents=True,exist_ok=True)
    table(out/"sources.csv",d["rows"])
    trials=[]
    trades=[]
    for t in d["experiments"]:
        record=dict(signal=transport.label(d["specs"][t["id"]]),symbol=t["symbol"],venue=t["venue"],
                    id=t["id"],error=t.get("error",""))
        if "error" not in t:
            record.update(snapshot=t["snapshot"],early=t["early"]["total"],holdout=t["test"]["total"],
                benchmark=t["test"]["benchmark"],edge=t["edge"],trades=t["test"]["trades"],
                drawdown=t["test"]["drawdown"],stress=t["stress"]["total"],p=t["p"],adjusted=t["adjusted"])
            trades.extend(dict(symbol=t["symbol"],id=t["id"],**trade) for trade in t["trades"])
        trials.append(record)
    table(out/"experiments.csv",trials)
    table(out/"trades.csv",trades)
    table(out/"fill-check.csv",d["cases"])
    research.save(out/"summary.json",dict(summary=d["summary"],signals=d["specs"],protocol=transport.PROTOCOL))
    print(d["summary"])


if __name__=="__main__":
    export(verified(),research.audit.RUNS/"v8")
