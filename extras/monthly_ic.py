"""Optional Qlib check on the frozen V19 universe. No V24 labels or forecasts."""
import argparse
import gzip
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
from collections import Counter


def validate(rows):
    dates = Counter(d for d,_,_,_ in rows)
    if not dates or min(dates.values())<3 or len({(d,s) for d,s,_,_ in rows})!=len(rows):
        raise ValueError("thin or duplicate stock/date")
    if not all(math.isfinite(x) and math.isfinite(y) for _,_,x,y in rows):
        raise ValueError("non-finite value")


def sample(root):
    from value import portfolio as pf
    from recovery.paper import load
    spec = load(root/"runs/value/protocol.json")
    if spec["sha"]!="cc24ba9b118085bd9d8d17aa0c1f8010df0ef19b09ba4c5b5a82b21dded007b1":
        raise ValueError("requires the original V19 protocol")
    protocol = spec["payload"]
    meta = load(root/"data/value/panel.json")
    raw = gzip.decompress((root/"data/value/panel.gz").read_bytes())
    if meta["sha"]!=protocol["panel"] or hashlib.sha256(raw).hexdigest()!=meta["payload"]["sha"]:
        raise ValueError("bad panel")
    for name in ("portfolio.py","library.py","engine.py"):
        if hashlib.sha256(Path(pf.__file__).with_name(name).read_bytes()).hexdigest()!=protocol["code"][name]:
            raise ValueError("V19 changed")
    p = json.loads(raw)
    p["rights"]=protocol["events"]
    score = pf.Scorer(p)
    rows,counts = [],Counter()
    for i,m in enumerate(p["months"][:protocol["n"]]):
        for symbol in pf.rank_month(m)["good"]:
            value = score.settle(i,1,[(i,symbol,1.)])
            counts.update({k:value[k] for k in ("missing","mergers","unresolved")})
            rows.append((m["entry"],symbol,m["stocks"][symbol]["margin"],value["net"]))
    validate(rows)
    return rows,dict(counts)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("core",type=Path,help="Original V19 core directory")
    args = parser.parse_args()
    from extras.qlib_ic import calc_ic
    import pandas as pd
    rows,counts = sample(args.core)
    df = pd.DataFrame(rows,columns=["datetime","stock","margin","net"]).set_index(["datetime","stock"])
    ic,rank = calc_ic(df.margin,df.net)
    if len(ic)!=120 or not all(math.isfinite(v) for v in [*ic,*rank]):
        raise ValueError("missing cross section")
    print(json.dumps(dict(sample="V19 only",months=len(ic),pairs=len(rows),mean_ic=fmean(ic),
                          mean_rank_ic=fmean(rank),positive_months=int((rank>0).sum()),**counts,
                          monthly=[[d,r] for d,r in rank.items()]),allow_nan=False))


if __name__=="__main__":
    main()
