"""Only used for settlement. Mark stock consideration at the next regular open."""
from pathlib import Path
from math import prod
from foundation.ingest import read
from evolution.sources import DATA,connect
from evolution.panel import EVENTS

TERMS=read(Path(__file__).with_name("deals.json"))


def rights():
    out=dict(EVENTS)
    with connect() as db:
        db.read_parquet(str(DATA/"prices.parquet")).create_view("q")
        for x in TERMS:
            amount=x["cash"]
            day=x["date"]
            if x["stock"]:
                d,opening,src=db.execute("""select date::date,open,source from q where ticker=?
                       and date>?::date and volume>0 and high>low order by date limit 1""",
                       [x["stock"],day]).fetchone()
                if src!="yahoo" or opening<=0:
                    raise ValueError("unverified successor")
                future=db.execute("""select stock_splits from q where ticker=? and date>?::date
                               and stock_splits>0 order by date""",[x["stock"],d]).fetchall()
                amount+=opening*prod(k for k, in future)*x["ratio"]
                day=str(d)
            out[x["ticker"]]=(day,amount)
    return out
