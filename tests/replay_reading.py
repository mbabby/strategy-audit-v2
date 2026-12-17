"""Offline second implementation. No project imports. Requires the local panel and sealed tickets."""
import csv
import gzip
import json
import hashlib
from datetime import date
from pathlib import Path
from bisect import bisect_left
from math import isclose

ROOT=Path(__file__).resolve().parents[1]/"core"
RUN=ROOT/"runs/reading"
HOME=ROOT/"data/value"


def valid(ok):
    if not ok:
        raise ValueError("independent replay mismatch")


def unpack(path):
    record=json.loads(path.read_bytes())
    raw=json.dumps(record["payload"],sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
    valid(hashlib.sha256(raw).hexdigest()==record["sha"])
    return record["sha"],record["payload"]


def replay():
    source,meta=unpack(HOME/"panel.json")
    raw=gzip.decompress((HOME/"panel.gz").read_bytes())
    valid(hashlib.sha256(raw).hexdigest()==meta["sha"])
    p=json.loads(raw)
    chain,rule=unpack(RUN/"protocol.json")
    pred,tape=unpack(ROOT/"data/earning/predictions.json")
    valid(pred==rule["base"] and tape["prices"]==source and rule["cost"]==.001)
    q,m=p["quotes"],p["months"]
    dates={s:sorted(bars) for s,bars in q.items()}
    with (ROOT/"data/portfolio/DFF.csv").open(encoding="utf-8-sig") as file:
        rates={x["observation_date"]:float(x["DFF"]) for x in csv.DictReader(file) if x["DFF"] not in ("",".")}
    sessions=sorted(p["cash"])
    cash={sessions[0]:1.}
    for i,b in enumerate(sessions[1:],1):
        a=sessions[i-1]
        days=(date.fromisoformat(b)-date.fromisoformat(a)).days
        rate=rates[sessions[i-2]] if i>=2 else 0.
        cash[b]=cash[a]*(1+rate*days/36000)
        valid(isclose(cash[b],p["cash"][b],abs_tol=1e-12,rel_tol=0))
    with (RUN/"cohorts.csv").open(encoding="utf-8-sig") as file:
        rows={(int(x["i"]),int(x["h"]),x["arm"]):x for x in csv.DictReader(file)}
    valid(len(rows)==4800)
    count=0
    for n in range(1,11):
        signature,batch=unpack(RUN/f"round-{n:02}.json")
        valid(batch["previous"]==chain)
        chain=signature
        fit=batch["fit"]
        valid(not fit["end"] or fit["end"]<fit["cutoff"])
        for t,h in ((t,h) for t in batch["targets"] for h in (1,3,12,36)):
            i=t["i"]
            valid(all(abs(w-.05)<1e-12 for s,w in t["orders"]["legacy"]))
            for s,x in t["positions"].items():
                valid(x["signal"]==m[i]["signal"] and all(y["filed"]<x["signal"] for y in x["peers"]))
            for arm,orders in t["orders"].items():
                row=rows.pop((i,h,arm))
                for field in ("net","loss","stress","delay"):
                    mode="delay" if field=="delay" else "entry"
                    fee=.002 if field=="stress" else .001
                    a,b=m[i][mode],m[i+h][mode]
                    wealth=cash[b]/cash[a]
                    for s,w in orders:
                        buy=a
                        if buy not in q[s]:
                            continue
                        units=w*cash[buy]/cash[a]/(1+fee)/q[s][buy][0]
                        if any(e["ticker"]==s and e["cancel"] and buy<e["cancel"]<=b for e in rule["events"]):
                            sale=0
                        elif b in q[s]:
                            sale=q[s][b][0]
                        else:
                            last=dates[s][bisect_left(dates[s],b)-1]
                            _,adj,px,_=q[s][last]
                            event,amount=rule["rights"].get(s,("",0))
                            if last<=event<=b and (date.fromisoformat(event)-date.fromisoformat(last)).days<=7:
                                sale=amount*adj/px*cash[b]/cash[event]
                            else:
                                sale=0 if field=="loss" else adj
                        wealth+=units*sale*(1-fee)-w*cash[b]/cash[a]
                    valid(isclose(wealth-1,float(row[field]),abs_tol=1e-11,rel_tol=0))
                    count+=1
    valid(not rows and chain==unpack(RUN/"result.json")[1]["head"])
    print("Independent replay OK",count,"values")


if __name__=="__main__":
    replay()
