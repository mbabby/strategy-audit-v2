"""Rebuild traded quantities, cash and fees from raw opens and reported closing values."""
import csv
import gzip
import json
from replay_portfolio import CORE, reconcile

RUN=CORE/"runs/frontier"


def main():
    archive=json.loads((RUN/"result.json").read_bytes())["payload"]
    protocol=json.loads((RUN/"protocol.json").read_bytes())["payload"]
    with (CORE/"data/portfolio/DFF.csv").open(encoding="utf-8-sig") as f:
        rates={r["observation_date"]:float(r["DFF"]) for r in csv.DictReader(f) if r["DFF"] not in ("",".")}
    count=0
    for venue,symbols in (("US",protocol["universe"]),("SPOT",["BTCUSDT","ETHUSDT"])):
        quotes={}
        for s in symbols:
            with gzip.open(CORE/"data/frontier"/venue/(s+".gz")) as f:
                for d,o,c,*_ in json.load(f):
                    quotes.setdefault(d,{})[s]=(o,c)
        us=venue=="US"
        for sample in (("main","final") if us else ("crypto","crypto_final")):
            count+=reconcile(sample,symbols,quotes,rates if us else None,archive,RUN,252 if us else 365)
    print("reconciled",count,"daily account rows")


if __name__=="__main__":
    main()
