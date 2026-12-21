"""Keep the original public archive read-only. Add two later June vintages."""
from collections import Counter,defaultdict
from decision27 import DOC,digest,checksum
from compound31.market import (connect,links,issuer,prices,invest,LOCAL,factors,rounded,
                               settle,snapshots,filings,days,SOURCES)
from winner30.archive import read
from winner30.inputs import archive
from expect32.inputs import panel
from expect32.exits import TAPE as REVISIONS
from compound31.rights import apply,RIGHTS
from .signals import ROSTER,NAMES,firm,drivers,context,outcome
import json

PLAN=DOC/"v33-design.json.gz"
TAPE=DOC/"v33-targets.json.gz"
POLICY=dict(years=list(range(2016,2026)),limit=6,picks=2,fee=.001,annual=.0228,
            primary="chain vs plain and placebo; dual vs chain; annual net vs mechanical and SPY",
            fusion="equal forecast mean before ranking",stress="best ticket to SPY, issuer debut, late vintages",
            score="0.5 quality-value-momentum, 0.5 predicted operating strength",
            risk="next annual revenue decline or operating margin down at least two percentage points")


def extension(fs,by):
    # Same identifier, split, liquidity and share-basis rules as V31.
    symbols={s for names in ROSTER.values() for s in names.split()}
    for n,_,h in json.loads(SOURCES.read_text()):
        if checksum(LOCAL/n)!=h:
            raise ValueError(n)
    with connect() as db:
        _,calendar,_,oldsp,raw,_=snapshots(db)
        codes=links(db)
        events=filings(db,fs)
        june={int(d[:4]):(calendar[i-1],d) for i,d in enumerate(calendar)
              if d[5:7]=="06" and calendar[i-1][5:7]=="05"}
        new,newsp=prices(db,{d for i,pair in june.items() if i>=2023 for d in pair})
        shares=defaultdict(list)
        for s,d,n in db.sql(f"""select * from '{LOCAL}/stock_shares_outstanding.parquet'
                 where symbol in {tuple(sorted(symbols))} and report_date>='2022-01-01'
                 and shares_outstanding>0""").fetchall():
            shares[s].append((d,n))
        vol={(s,str(d)):v for s,d,v in db.sql(f"""select ticker,date::date,volume*close
                 from quotes where date::date in {tuple(june[i][0] for i in (2024,2025))}""").fetchall()}
    old={s:{d:(a,p,src,vol.get((s,d),0)) for d,(_,a,p,src) in q.items()} for s,q in raw.items()}
    for year in (2024,2025):
        signal,start=june[year]
        stop=june[year+1][1]
        pool=[]
        pay={}
        for s in sorted(symbols):
            link=issuer(codes,s,signal)
            if not link:
                continue
            i,stamp=link
            x=factors(fs.get(i,[]),signal)
            if not x or str(i) in pay or any(k=="8-K" and d<signal and days(signal,d)<1096
                                            for d,k,_ in events.get(i,[])):
                continue
            f=by[x["acc"]]
            for src,tape,sp in (("legacy",old,oldsp),("wide",new,newsp)):
                q=tape.get(s,{})
                z=invest(x,f,q,sp.get(s,[]),signal,june[year-1][0])
                if not z:
                    continue
                if src=="wide":
                    ns=[n for d,n in shares[s] if d<signal and abs(days(d,f["end"]))<=45]
                    if ns and not any(.85<n*q[signal][1]/1e6/z["cap"]<1.15 for n in ns):
                        continue
                pool.append(rounded(dict(z,s=s,link=stamp,source=src)))
                breaks=[d for d,k,_ in events.get(i,[]) if k=="8-K"]
                breaks.extend(str(d) for d,j in codes.get(s,[]) if j!=i)
                pay[str(i)]=settle(q,start,stop,None,breaks)
                break
        yield dict(year=year,start=start,signal=signal,pool=pool,
                   outcomes={"1":dict(stop=stop,spy=settle(old["SPY"],start,stop,None,[])["gross"],rows=pay)})


def design(ps,fs,by):
    seen=Counter()
    rounds=[]
    for p in ps:
        signal=p["signal"]
        sources=drivers(fs,signal)
        sets={}
        for k,name in enumerate(NAMES):
            candidates=[]
            for x in p["pool"]:
                if x["s"] not in ROSTER[name].split():
                    continue
                f=by[x["acc"]]
                fin=firm(x,f,signal)
                if fin and x["link"]<signal:
                    candidates.append(dict(cik=x["cik"],s=x["s"],acc=x["acc"],filed=f["filed"],
                                           end=f["end"],fin=fin,cap=x["cap"],debut=not seen[x["cik"]]))
            candidates.sort(key=lambda x:(seen[x["cik"]],digest([33,p["year"],x["cik"]])))
            pool=candidates[:POLICY["limit"]]
            if len(pool)<3:
                raise ValueError((p["year"],name,len(pool)))
            for x in pool:
                peers=[v for v in candidates if v["cik"]!=x["cik"]]
                x["chain"]=context(sources[name],peers,x,signal)
                x["wrong"]=context(sources[NAMES[(k+1)%4]],peers,x,signal)
                seen[x["cik"]]+=1
            sets[name]=pool
        rounds.append(dict(year=p["year"],signal=signal,start=p["start"],sources=sources,sets=sets))
    return dict(policy=POLICY,rounds=rounds)


def generate():
    annual,fs,_=archive()
    by={f["acc"]:f for f in annual}
    ps=panel()
    apply(ps,read(RIGHTS))
    apply(ps,read(REVISIONS)["changes"])
    ps=ps[1:]+list(extension(fs,by))
    z=design(ps,fs,by)
    tape=[]
    for p,r in zip(ps,z["rounds"]):
        t=p["outcomes"]["1"]
        actual={}
        for rows in r["sets"].values():
            for x in rows:
                i=x["cik"]
                if str(i) in actual:
                    raise ValueError("overlapping sectors")
                actual[str(i)]=dict(pay=t["rows"][str(i)],future=outcome(by[x["acc"]],fs[i],r["signal"]))
        tape.append(dict(year=r["year"],spy=t["spy"],stop=t["stop"],actual=actual))
    return z,tape
