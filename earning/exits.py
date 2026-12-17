"""Additional verified cash and share consideration. Settlement only."""
from pathlib import Path
from math import prod
from foundation.ingest import read
from evolution.sources import DATA,connect
from value import deals
from .model import gap

TERMS=read(Path(__file__).with_name("deals.json"))


def rights():
    out=deals.rights()
    with connect() as db:
        db.read_parquet(str(DATA/"prices.parquet")).create_view("quotes")
        for x in TERMS:
            ticker,day,amount=x["ticker"],x["date"],x["cash"]
            if ticker in out:
                raise ValueError("duplicate event")
            if x["stock"]:
                d,opening,src=db.execute("""select date::date,open,source from quotes where ticker=?
                    and date>?::date and volume>0 and high>low order by date limit 1""",
                    [x["stock"],day]).fetchone()
                if src!="yahoo" or opening<=0 or gap(day,str(d))>7:
                    raise ValueError("unverified successor")
                future=db.execute("""select stock_splits from quotes where ticker=? and date>?::date
                        and stock_splits>0 order by date""",[x["stock"],d]).fetchall()
                amount+=opening*prod(k for k, in future)*x["ratio"]
                day=str(d)
            out[ticker]=(day,amount)
    return out
