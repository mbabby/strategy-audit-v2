"""Two pinned ETF panels. No membership selection from future returns."""
import csv
from datetime import date
from math import isfinite
from evolution import sources
from foundation.ingest import market, get
from factors.data import digest
from factors.study import seal

DATA = market.BASE/"data/portfolio"
RUN = market.BASE/"runs/portfolio"
FRED = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFF"
SETS = {"main":"XLB XLE XLF XLV XLI XLP XLY XLU XLK",
        "transfer":"IYM IYE IYF IYH IYJ IYK IYC IDU IYW"}
END = "2026-12-15"
START = "2011-01-03"


def inputs(build):
    if build:
        sources.fetch("prices.parquet",sources.PRICE)
        if not (DATA/"DFF.csv").exists():
            market.atomic_save(DATA/"DFF.csv",get(FRED))
    prices = sources.DATA/"prices.parquet"
    rates = DATA/"DFF.csv"
    hashes = dict(prices=sources.checksum(prices),rates=sources.checksum(rates))
    seal(DATA/"manifest.json",hashes,not build)
    return prices,rates,hashes


def calendar(keys):
    if (len(keys)!=len(set(keys)) or keys!=sorted(keys) or keys[0]!=START or keys[-1]!=END
            or any(not 230<=sum(d.startswith(str(y)) for d in keys)<=255 for y in range(2011,2027))):
        raise ValueError("unexpected market calendar")


def load(name,build=False):
    prices,rates,ids=inputs(build)
    symbols=["SPY",*SETS[name].split()]
    quotes={s:{} for s in symbols}
    with sources.connect() as db:
        db.read_parquet(str(prices)).create_view("quotes")
        rows=db.execute("""
          SELECT ticker,date::date,open,close,adj_close,volume,high,low FROM quotes
          WHERE ticker IN (SELECT unnest(?)) AND date BETWEEN ?::DATE AND ?::DATE
          ORDER BY ticker,date""",[symbols,START,END]).fetchall()
    for s,day,o,c,adj,v,h,l in rows:
        d=day.isoformat()
        if (d in quotes[s] or not all(x and isfinite(x) and x>0 for x in (o,c,adj,v,h,l))
                or h<=l or not l<=min(o,c)<=max(o,c)<=h):
            raise ValueError("bad bar "+s+d)
        quotes[s][d]=[o*adj/c,adj]
    dates=list(quotes["SPY"])
    calendar(dates)
    if any(list(q)!=dates for q in quotes.values()):
        raise ValueError("different ETF calendars")
    with rates.open(encoding="utf-8-sig") as file:
        series={r["observation_date"]:float(r["DFF"])/100 for r in csv.DictReader(file)
                if r["DFF"] not in ("",".")}
    cash=[0.,0.]
    for i in range(2,len(dates)):
        days=(date.fromisoformat(dates[i])-date.fromisoformat(dates[i-1])).days
        rate=series[dates[i-2]]
        if not -.05<=rate<.30 or days>7:
            raise ValueError("cash rate or calendar gap")
        cash.append(rate*days/360)
    close=[[quotes[s][d][1] for d in dates] for s in symbols]
    daily=[]
    for i,d in enumerate(dates):
        opens=[quotes[s][d][0] for s in symbols]
        daily.append((d,[o/col[i-1] if i else 1. for o,col in zip(opens,close)],
                      [col[i]/o for o,col in zip(opens,close)],cash[i]))
    return dict(ids=ids,dates=dates,symbols=symbols,close=close,daily=daily,
                sha=digest([symbols,dates,daily]))


def build():
    for name in SETS:
        p=load(name,True)
        print(name,len(p["dates"]),p["sha"],p["symbols"])
