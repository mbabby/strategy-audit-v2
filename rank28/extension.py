"""Dated fork of value.accounts and value.panel to leave sealed V19 unchanged.
Only the XBRL date window, index membership end and signal count differ.
"""
import csv,math
from math import isfinite
from datetime import date
from collections import Counter,defaultdict
from value.accounts import TAGS,STOCKS,SHARES,FLOWS,DATA
from value import engine
from value.panel import RATES,START,LAST,HORIZONS,N
from evolution import sources,financials


def extract(db):
    for t in ("sub","num"):
        db.read_parquet([str(DATA/t/f"{y}q{q}.parquet") for y in range(2024,2026)
                         for q in range(1,5)],union_by_name=True).create_view(t)
    db.execute("""create temp table annual as
         select adsh,cik::bigint company,name,sic,period,strptime(period,'%Y%m%d')::date as ending,
         strptime(filed,'%Y%m%d')::date as published
         from sub where form='10-K' and try_strptime(filed,'%Y%m%d')::date -
         try_strptime(period,'%Y%m%d')::date between 1 and 120 and filed>='20240201' and filed<'20251101' """)
    rows=db.execute(f"""select adsh,company,name,sic,ending,published,
        list(struct_pack(tag:=tag,dt:=ddate,v:=try_cast(value as double)))
        from annual join num using(adsh)
        where tag in {tuple(TAGS)} and version like 'us-gaap%'
          and coalesce(coreg,'')='' and coalesce(segments,'')=''
          and qtrs=case when tag in {tuple(STOCKS)+('CommonStockSharesOutstanding',)} then '0' else '4' end
          and uom=case when tag in {tuple(SHARES)} then 'shares' else 'USD' end
          and (ddate=period or (tag in {tuple(FLOWS)} and
             (ending-try_strptime(ddate,'%Y%m%d')::date between 350 and 380 or
              ending-try_strptime(ddate,'%Y%m%d')::date between 715 and 745)))
        group by 1,2,3,4,5,6 order by 6,1""")
    result=[]
    while True:
        batch=rows.fetchmany(2000)
        if not batch:
            break
        for acc,cik,name,sic,end,day,items in batch:
            if not sic or len(sic)!=4 or not sic.isdigit() or not cik:
                continue
            grouped=defaultdict(set)
            for item in items:
                if item["v"] is None or not math.isfinite(item["v"]):
                    continue
                lag=round((end.year-int(item["dt"][:4]))*12+end.month-int(item["dt"][4:6]))
                grouped[round(lag/12),TAGS[item["tag"]]].add(item["v"])
            annual=[{k:next(iter(v)) for (j,k),v in grouped.items() if i==j and len(v)==1}
                    for i in range(3)]
            result.append(dict(acc=acc,cik=cik,name=name,sic=sic,end=str(end),filed=str(day),years=annual))
    return result


def snapshots(db):
    db.read_parquet(str(sources.DATA/"prices.parquet")).create_view("quotes")
    membership=defaultdict(list)
    db.read_parquet(str(sources.DATA/"intervals.parquet")).create_view("intervals")
    for s,start,stop in db.sql("""select ticker,start::date,"end"::date from intervals
                      where start<'2025-11-01' and ("end" is null or "end">='2013-11-01')""").fetchall():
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
        if n>=144:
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
