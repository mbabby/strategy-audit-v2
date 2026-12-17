"""As-of valuations, historical S&P membership and open-to-open total return bars."""
import csv,gzip,json
from collections import Counter,defaultdict
from datetime import date
from math import isfinite
from evolution import financials,sources
from factors.data import digest
from factors.study import seal
from foundation.ingest import market,packed
from recovery.paper import load as checked
from . import engine,accounts
from .accounts import HOME

RATES=market.BASE/"data/portfolio/DFF.csv"
START="2013-12"
LAST="2026-11"
N=120
REVIEW=3
HORIZONS=(1,3,12,36)


def snapshots(db):
    db.read_parquet(str(sources.DATA/"prices.parquet")).create_view("quotes")
    membership=defaultdict(list)
    db.read_parquet(str(sources.DATA/"intervals.parquet")).create_view("intervals")
    for s,start,stop in db.sql("""select ticker,start::date,"end"::date from intervals
                      where start<'2024-02-01' and ("end" is null or "end">='2013-11-01')""").fetchall():
        membership[s].append((str(start),str(stop) if stop else "9999"))
    days=[str(x) for x, in db.sql("""select date::date from quotes where ticker='SPY'
          and date between '2013-11-01' and '2026-11-30' and high>low and volume>0 order by date""").fetchall()]
    starts=[i for i in range(1,len(days)) if days[i-1][:7]!=days[i][:7]]
    if (len(starts)!=N+max(HORIZONS) or days[starts[0]][:7]!=START or
            days[starts[-1]][:7]!=LAST or days!=sorted(set(days))):
        raise ValueError("session calendar")
    db.execute("create temp table tickers(s varchar)")
    db.executemany("insert into tickers values(?)",[(s,) for s in [*membership,"SPY"]])
    splits=defaultdict(list)
    for s,d,k in db.sql("""select ticker,date::date,stock_splits from quotes join tickers on s=ticker
              where date>='2012-01-01' and stock_splits>0 and stock_splits<>1 order by date""").fetchall():
        splits[s].append((str(d),k))
    wanted=sorted({days[i+j] for i in starts for j in (-1,0,1)})
    db.execute("create temp table dates(day date)")
    db.executemany("insert into dates values(?)",[(d,) for d in wanted])
    q=defaultdict(dict)
    # Also keep the last valid quote in each month for the missing-exit diagnostic.
    rows=db.sql("""with clean as (
       select ticker,date::date as d,open*adj_close/close as o,adj_close as c,close as px,source,
              row_number() over(partition by ticker,date_trunc('month',date) order by date desc) as rn
       from quotes join tickers on s=ticker where date between '2013-11-01' and '2026-11-30'
       and source not like 'carried%' and high>low and volume>0 and low>0 and open>0 and close>0
       and adj_close>0 and low<=least(open,close)*1.00001 and high>=greatest(open,close)*.99999)
       select ticker,d,o,c,px,source from clean where rn=1 or d in (select day from dates)
       order by ticker,d""").fetchall()
    for s,d,o,c,px,source in rows:
        if str(d) in q[s] or not all(isfinite(x) for x in (o,c,px)):
            raise ValueError("bad quote")
        q[s][str(d)]=[o,c,px,source]
    with RATES.open(encoding="utf-8-sig") as f:
        rates={r["observation_date"]:float(r["DFF"])/100 for r in csv.DictReader(f) if r["DFF"] not in ("",".")}
    cash={days[0]:1.}
    for j in range(1,len(days)):
        gap=(date.fromisoformat(days[j])-date.fromisoformat(days[j-1])).days
        cash[days[j]]=cash[days[j-1]]*(1+(rates[days[j-2]] if j>1 else 0.)*gap/360)
    return membership,days,starts,splits,q,cash


def construct(db,annual):
    membership,days,starts,splits,q,cash=snapshots(db)
    codes=financials.links(db)
    months=[]
    latest={}
    pointer=0
    for n,i in enumerate(starts):
        signal=days[i-1]
        month=dict(signal=signal,entry=days[i],delay=days[i+1])
        months.append(month)
        if n>=N+REVIEW-1:
            continue
        while pointer<len(annual) and annual[pointer]["filed"]<signal:
            r=annual[pointer]
            if r["end"]>latest.get(r["cik"],{}).get("end",""):
                latest[r["cik"]]=r
            pointer+=1
        labels=sorted(s for s,spans in membership.items() if any(a<=signal<b for a,b in spans))
        if not 490<=len(labels)<=515:
            raise ValueError("membership coverage")
        identities={s:financials.issuer(codes,s,signal) for s in labels}
        counts=Counter(x[0] for x in identities.values() if x)
        pool={}
        skips=Counter()
        for s,link in identities.items():
            if not link or counts[link[0]]>1:
                skips["identity"]+=1
                continue
            if link[0] not in latest or signal not in q[s]:
                skips["inputs"]+=1
                continue
            _,_,close,source=q[s][signal]
            x=engine.assess(latest[link[0]],signal,source,close,splits[s])
            if isinstance(x,str):
                skips[x]+=1
                continue
            pool[s]=dict(**x,link=link[1])
        month.update(stocks=pool,skips=dict(skips),members=len(labels))
    return dict(months=months,quotes=dict(q),cash=cash)


def build(verify=False):
    annual,meta=accounts.load()
    hashes=sources.archive(False)
    if market.sha(packed(hashes))!=meta["payload"]["archive"]:
        raise ValueError("changed raw files")
    with sources.connect() as db:
        result=construct(db,annual)
    raw=packed(result)
    info=dict(source=meta["sha"],cash=sources.checksum(RATES),sha=market.sha(raw))
    path=HOME/"panel.gz"
    key=seal(HOME/"panel.json",info,verify)
    if not path.exists() and not verify:
        market.atomic_save(path,gzip.compress(raw,compresslevel=2,mtime=0))
    if gzip.decompress(path.read_bytes())!=raw:
        raise ValueError("panel mismatch")
    print("panel",key,len(result["months"]),flush=True)


def load():
    meta=checked(HOME/"panel.json")
    raw=gzip.decompress((HOME/"panel.gz").read_bytes())
    if market.sha(raw)!=meta["payload"]["sha"]:
        raise ValueError("bad panel")
    return json.loads(raw),meta["sha"]
