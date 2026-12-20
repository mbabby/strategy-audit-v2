"""Two quote archives plus a separate, price-independent failure census."""
from collections import defaultdict
from datetime import date
from math import isfinite
import json
from decision27 import DATA,DOC,checksum,connect,PRICES
from decision_score import load_protocol
from earning import accounts
from evolution.financials import links,issuer
from rank28.extension import snapshots
from value.engine import basis
from winner30.inputs import ANNUAL
from .rules import factors,days,score

LOCAL=DATA.parent/"investment31"
PACK=DOC/"v31-panel.json.gz"
SOURCES=DOC/"v31-sources.json"
# SEC equity cancellations. No residual common distribution. Sources in v31.md.
CANCELLED={1159167:"2026-01-23",1498710:"2025-03-12"}


def settle(q,start,stop,right,breaks):
    def out(state,value):
        return dict(state=state,gross=round(value,8))
    if start not in q:
        return out("cash",1.)
    entry=q[start][0]
    last=max(d for d in q if start<=d<=stop)
    adj,raw=q[last][:2]
    if right:
        day,amount=right
        if start<day<=stop:
            prev=max(d for d in q if start<=d<=day)
            if days(day,prev)<=7:
                a,r=q[prev][:2]
                return out("deal",amount*a/r/entry)
    if last==stop and not any(start<d<=stop for d in breaks):
        return out("priced",adj/entry)
    return out("unknown",adj/entry)


def prices(db,dates):
    q=defaultdict(dict)
    splits=defaultdict(list)
    for s,d,k in db.sql(f"select * from '{LOCAL}/stock_split_events.parquet' order by 2").fetchall():
        a,b=k.split(":")
        if min(float(a),float(b))>0:
            splits[s].append((d,float(a)/float(b)))
    db.sql(f"""create view daily as select symbol s,report_date d,close::double px,volume vol
        from '{LOCAL}/stock_prices.parquet' where report_date between '2014-01-01' and '2026-06-05'
        and volume>0 and high>low and close>0""")
    # On the ex-date reinvest cash at close. Split-adjusted dividend and price
    # are in the same units. Only event and sampling dates need to be retained.
    rows=db.sql(f"""with divs as (select symbol s,report_date d,sum(amount)::double pay
        from '{LOCAL}/stock_dividend_events.parquet' where amount>0 group by 1,2),
        marks as (select s,d,px,vol,coalesce(pay,0) cash from daily left join divs using(s,d)
        where d in {tuple(sorted(dates))} or pay is not null)
        select s,d,px,vol,cash from marks order by s,d""").fetchall()
    prev=None
    for s,d,px,vol,cash in rows:
        if s!=prev:
            prev=s
            factor=1.
        factor*=1+cash/px
        if d in dates:
            if d in q[s] or not isfinite(factor):
                raise ValueError((s,d))
            q[s][d]=(px*factor,px,"yahoo",vol*px)
    return q,splits


def filings(db,ids):
    events=defaultdict(list)
    parts=[str(LOCAL/n) for n,_,_ in json.loads(SOURCES.read_text()) if n.startswith("part")]
    db.read_parquet(parts).create_view("filings31")
    for cik,d,form,acc in db.sql("""select distinct cik::bigint,filingDate,form,accessionNumber
        from filings31 where filingDate between '2014-01-01' and '2026-10-26'
        and (form in ('25','25-NSE') or (form='8-K' and list_contains(string_split(items,','),'1.03')))
        order by 1,2,4""").fetchall():
        if cik in ids:
            events[cik].append([d,form,acc])
    return events


def rounded(x):
    return {k:round(v,8) if isinstance(v,float) else v for k,v in x.items()}


def invest(x,f,q,sp,signal,prior):
    if signal not in q or prior not in q:
        return
    adj,px,src,dollars=q[signal]
    y=f["years"][0]
    shares=y.get("shares",0)
    if not shares or not .7<=y.get("diluted",shares)/shares<=1.4 or dollars<500000:
        return
    z=basis(src,px,shares,f["end"],f["filed"],signal,sp)
    if not z:
        return
    price,n=z
    cap=price*n
    if price<2 or not 3e8<=cap<=1e13 or not .03<=cap/x["assets"]<=100:
        return
    return dict(x,cap=round(cap/1e6,3),momentum=adj/q[prior][0]-1,
                yield_fcf=x["fcf"]/cap if x["fcf"] is not None else None)


def build():
    for n,_,h in json.loads(SOURCES.read_text()):
        if checksum(LOCAL/n)!=h:
            raise ValueError(n)
    annual,h=accounts.load("annual")
    if h["sha"]!=ANNUAL or checksum(DATA/"prices.parquet")!=PRICES:
        raise ValueError("historical input")
    fs=defaultdict(list)
    by_acc={}
    for f in annual:
        fs[f["cik"]].append(f)
        by_acc[f["acc"]]=f
    with connect() as db:
        _,calendar,_,oldsp,raw,_=snapshots(db)
        codes=links(db)
        events=filings(db,fs)
        june={int(d[:4]):(calendar[i-1],d) for i,d in enumerate(calendar)
              if d[5:7]=="06" and calendar[i-1][5:7]=="05"}
        new,newsp=prices(db,{d for pair in june.values() for d in pair})
        shares=defaultdict(list)
        for s,d,n in db.sql(f"""select * from '{LOCAL}/stock_shares_outstanding.parquet'
                 where report_date>='2013-01-01' and shares_outstanding>0 order by 2""").fetchall():
            shares[s].append((d,n))
        volume={(s,str(d)):v for s,d,v in db.sql(f"""select ticker,date::date,volume*close
                 from quotes where date::date in {tuple(p[0] for p in june.values())}""").fetchall()}
    old={s:{d:(a,p,src,volume.get((s,d),0)) for d,(_,a,p,src) in v.items()} for s,v in raw.items()}
    rights=load_protocol()["events"]
    panels=[]
    for yr in range(2015,2024):
        signal,start=june[yr]
        prior=june[yr-1][0]
        finance={i:z for i,history in fs.items() if (z:=factors(history,signal))}
        selected={}
        cross=[]
        conflicts=[]
        for source,tape,split in (("legacy",old,oldsp),("wide",new,newsp)):
            for s,q in sorted(tape.items()):
                if signal not in q:
                    continue
                link=issuer(codes,s,signal)
                if not link or link[0] not in finance:
                    continue
                i,stamp=link
                if any(form=="8-K" and d<signal and days(signal,d)<1096 for d,form,_ in events.get(i,[])):
                    continue
                x=finance[i]
                z=invest(x,by_acc[x["acc"]],q,split[s],signal,prior)
                if not z:
                    continue
                if i in selected:
                    if s==selected[i]["s"] and source=="wide":
                        cross.append(abs(z["cap"]/selected[i]["cap"]-1))
                    continue
                check="legacy"
                if source=="wide":
                    end=by_acc[x["acc"]]["end"]
                    observed=[n for d,n in shares[s] if d<signal and abs(days(d,end))<=45]
                    if observed and not any(.85<n*q[signal][1]/1e6/z["cap"]<1.15 for n in observed):
                        conflicts.append([s,i])
                        continue
                    check="confirmed" if observed else "unavailable"
                selected[i]=dict(z,s=s,source=source,link=stamp,shares_check=check)
        pool=[rounded(x) for x in selected.values()]
        score(pool)
        outcomes={}
        for horizon in (1,3,5):
            if yr+horizon>2026:
                continue
            stop=june[yr+horizon][1]
            results={}
            for i,x in selected.items():
                s=x["s"]
                q=(old if x["source"]=="legacy" else new)[s]
                # A Form 25 may concern a bond. A missing mark stays unknown
                # regardless. Flag reorganization and conflicting stock identities.
                breaks=[d for d,form,_ in events.get(i,[]) if form=="8-K"]
                breaks.extend(str(d) for d,j in codes.get(s,[]) if i!=j)
                value=settle(q,start,stop,rights.get(s) if x["source"]=="legacy" else None,breaks)
                if start<CANCELLED.get(i,"9999")<=stop and start in q:
                    value=dict(state="cancelled",gross=0.)
                results[str(i)]=value
            outcomes[str(horizon)]=dict(stop=stop,spy=settle(old["SPY"],start,stop,None,[])["gross"],rows=results)
        distress=[]
        for i,x in finance.items():
            if any(form=="8-K" and start<d<=outcomes["3"]["stop"] for d,form,_ in events.get(i,[])) and not any(
                    form=="8-K" and d<=start for d,form,_ in events.get(i,[])):
                distress.append(rounded(x))
        panels.append(dict(year=yr,start=start,signal=signal,prior=prior,pool=[rounded(x) for x in pool],
                           outcomes=outcomes,distress=distress,financial=len(finance),
                           overlaps=len(cross),conflicts=conflicts,within1pct=sum(v<.01 for v in cross)))
    return dict(panels=panels,events={str(k):v for k,v in events.items()})
