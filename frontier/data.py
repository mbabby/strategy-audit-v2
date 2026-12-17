"""V15. US-listed assets share one session grid. Spot uses an independent UTC ledger."""
import csv
from datetime import date
from math import isfinite
from evolution import sources
from factors.data import digest
from factors.study import seal
from foundation import ingest as feed, catalog
from portfolio import data as old

BASE=feed.market.BASE
HOME=BASE/"data/frontier"
RUN=BASE/"runs/frontier"
BUCKETS=("XLB XLE XLF XLV XLI XLP XLY XLU XLK","EFA EEM","IEF TLT TIP","GLD SLV DBC")
ETF=["SPY",*(" ".join(BUCKETS)).split()]
SPOT=["BTCUSDT","ETHUSDT"]
END=old.END


def panel(symbols,quotes,rates=None):
    dates=[q[0] for q in quotes[symbols[0]]]
    if rates is not None:
        old.calendar(dates)
    elif (dates[0]!="2018-03-01" or dates[-1]!=END or
          any((date.fromisoformat(b)-date.fromisoformat(a)).days!=1 for a,b in zip(dates,dates[1:]))):
        raise ValueError("spot gap")
    for s in symbols:
        bars=quotes[s]
        feed.validate(bars,END)
        if [r[0] for r in bars]!=dates or any(r[3]<=r[4] for r in bars):
            raise ValueError("bad sessions "+s)
    closes=[[r[2] for r in quotes[s]] for s in symbols]
    daily=[]
    for i,d in enumerate(dates):
        opens=[quotes[s][i][1] for s in symbols]
        cash=0.
        if rates is not None and i>=2:
            gap=(date.fromisoformat(d)-date.fromisoformat(dates[i-1])).days
            rate=rates[dates[i-2]]
            if not -.05<=rate<.30 or gap>7:
                raise ValueError("cash gap")
            cash=rate*gap/360
        daily.append((d,[o/c[i-1] if i else 1. for o,c in zip(opens,closes)],
                      [c[i]/o for c,o in zip(closes,opens)],cash))
    return dict(symbols=symbols,dates=dates,close=closes,daily=daily)


def crosscheck(p):
    """Compare adjusted close returns. Large discrepancies invalidate the run."""
    results={}
    with sources.connect() as db:
        db.read_parquet(str(sources.DATA/"prices.parquet")).create_view("quotes")
        for s,c in zip(ETF,p["close"]):
            if s=="DBC":
                continue
            q=db.execute("""select date::date,adj_close from quotes where ticker=?
                and date between ?::date and ?::date order by date""",[s,p["dates"][0],END]).fetchall()
            if [str(d) for d,v in q]!=p["dates"]:
                raise ValueError("second calendar "+s)
            diffs=[abs(c[i]/c[i-1]-q[i][1]/q[i-1][1]) for i in range(1,len(c))]
            if not all(isfinite(x) and x<.01 for x in diffs):
                raise ValueError("return discrepancy "+s+" "+str(max(diffs)))
            results[s]=dict(n=len(diffs),over10bp=sum(x>.001 for x in diffs),worst=max(diffs))
    return results


def load(build=False):
    if build:
        sources.fetch("prices.parquet",sources.PRICE)
        if not (old.DATA/"DFF.csv").exists():
            feed.market.atomic_save(old.DATA/"DFF.csv",feed.get(old.FRED))
    quotes={}
    for venue,symbols in (("US",ETF),("SPOT",SPOT)):
        for s in symbols:
            if build:
                feed.fetch_one(HOME,venue,s,feed.HISTORY)
            rows,_=catalog.file_rows(HOME/venue/(s+".gz"))
            quotes[s]=[r for r in rows if r[0]<=END and (venue=="US" or r[0]>="2018-03-01")]
    with (old.DATA/"DFF.csv").open(encoding="utf-8-sig") as file:
        rates={r["observation_date"]:float(r["DFF"])/100 for r in csv.DictReader(file)
               if r["DFF"] not in ("",".")}
    us=panel(ETF,quotes,rates)
    spot=panel(SPOT,quotes)
    checks=crosscheck(us)
    info=dict(etf=digest(us),spot=digest(spot),check=checks,
              inputs={k:digest(v) for k,v in quotes.items()},
              parquet=sources.checksum(sources.DATA/"prices.parquet"),
              cash=sources.checksum(old.DATA/"DFF.csv"))
    sha=seal(HOME/"manifest.json",info,not build)
    return us,spot,sha
