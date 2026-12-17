"""Independent revaluation from individual fund positions and original price bars."""
import csv
import gzip
import json
from replay_portfolio import CORE, reconcile

RUN=CORE/"runs/recovery"


def main():
    symbols="SPY XLB XLE XLF XLV XLI XLP XLY XLU XLK EFA EEM IEF TLT TIP GLD SLV DBC".split()
    archive=json.loads((RUN/"result.json").read_bytes())["payload"]
    with (CORE/"data/portfolio/DFF.csv").open(encoding="utf-8-sig") as f:
        rates={r["observation_date"]:float(r["DFF"]) for r in csv.DictReader(f) if r["DFF"] not in ("",".")}
    quotes={}
    for s in symbols:
        with gzip.open(CORE/"data/frontier/US"/(s+".gz")) as f:
            for d,o,c,*_ in json.load(f):
                quotes.setdefault(d,{})[s]=(o,c)
    count=sum(reconcile(k,symbols,quotes,rates,archive,RUN,252) for k in ("main","follow"))
    print("reconciled",count,"daily account rows")


if __name__=="__main__":
    main()
