"""Dated, issuer-level inputs. Pool construction never checks future tradability."""
from collections import Counter,defaultdict
from datetime import date
from bisect import bisect_right
from functools import lru_cache
from decision27 import DOC,DATA,PRICES,TEXT,load,checksum,index,connect,digest
from decision_score import load_protocol
from rank28.extension import snapshots,financials
from earning import accounts
from change29.rules import preceding
from change29.source import LOCAL as OLD
from .policy import need,financial,latest,attach,select,HORIZONS

LOCAL=DATA.parent/"winner30"
ANNUAL="9fd59fc6879fd7eadb0e5446474d8ad205236409ebf94841c4c1e445532c3d1d"
EXTRA="bb3a58ca0e2883e5eca0e867e11a5bc19148b40810796510f8a64791501f64a7"
V29="2a5aaf2869f21daf9674211daba1c868b76b99a81eb5360e6809a879bce38f10"
OFFSET="6795a4936dfb8e380629d3b748e1d3f7a1bd52ab04135420fec499378903f2bb"


def innovation(f,b,docs):
    if not b:
        return None,None
    need(b["cik"]==f["cik"] and b["filed"]<f["filed"] and b["end"]<f["end"],"prior")
    if any(x["acc"] not in docs for x in (f,b)):
        return None,None
    def net(x,good,bad):
        d=docs[x["acc"]]
        need(d["filed"]==x["filed"] and d["cik"]==x["cik"],"text identity")
        return d["topics"][good]-d["topics"][bad]
    return tuple(net(f,k,v)-net(b,k,v) for k,v in (("demand","erosion"),("adapt","replace")))


def strength(prices,days):
    need(len(days)==253,"calendar")
    m=y=None
    if days[0] in prices:
        if days[-22] in prices:
            m=prices[days[-22]]/prices[days[0]]-1
        if days[-1] in prices:
            y=prices[days[-1]]/prices[days[0]]-1
    return m,y


def archive():
    annual,meta=accounts.load("annual")
    docs,h=index.load()
    extra=load(OLD/"extra.json")
    need(h==TEXT and extra["sha"]==EXTRA and meta["sha"]==ANNUAL and
         checksum(DATA/"prices.parquet")==PRICES,"archives")
    docs.update(extra["payload"])
    history=defaultdict(list)
    for f in annual:
        history[f["cik"]].append(f)
    return annual,history,docs


def price_data():
    with connect() as db:
        w,days,starts,_,q,cash=snapshots(db)
        links=financials.links(db)
        months=[dict(signal=days[t-1],entry=days[t],delay=days[t+1]) for t in starts]
        bars=defaultdict(dict)
        cursor=db.execute("""select ticker,date::date,adj_close from quotes join tickers on s=ticker
             where date between '2012-09-01' and '2026-11-30' and volume>0 and high>low
             and source not like 'carried%' and adj_close>0""")
        while True:
            batch=cursor.fetchmany(40000)
            if not batch:
                break
            for s,d,v in batch:
                need(str(d) not in bars[s],"duplicate day")
                bars[s][str(d)]=v
    return dict(months=months,quotes=q,cash=cash,rights=load_protocol()["events"]),w,links,bars


def benchmark():
    p=load(DOC/"v29-plan.json")
    old=load(DOC/"v27-offsets.json")
    need(p["sha"]==V29 and old["sha"]==OFFSET,"old benchmark")
    out=[]
    for i,b in enumerate(old["payload"]):
        m=p["payload"]["months"][i]
        names=[x["symbol"] for x in m["pool"][:20]]
        for a,z in b["pairs"]:
            names[names.index(a)]=z
        need(len(set(names))==20 and b["entry"]==m["entry"],"frozen trade")
        out.append(names)
    return out


def prepare():
    annual,history,docs=archive()
    p,w,links,bars=price_data()
    market=sorted(bars["SPY"])
    records={}
    for i in range(0,156,3):
        m=p["months"][i]
        day=m["signal"]
        pos=bisect_right(market,day)
        need(market[pos-1]==day,"calendar alignment")
        records[i]=(latest(annual,day),market[pos-253:pos])
    legacy=benchmark()
    cohorts=[]
    for i in range(0,120,3):
        m=p["months"][i]
        day=m["signal"]
        fs,days=records[i]
        labels=sorted(s for s,spans in w.items() if any(a<=day<b for a,b in spans))
        need(490<=len(labels)<=515,"index")
        ids={s:financials.issuer(links,s,day) for s in labels}
        counts=Counter(k[0] for k in ids.values() if k)
        rows=[]
        for s,k in ids.items():
            if not k or counts[k[0]]>1 or k[0] not in fs or day not in p["quotes"].get(s,{}):
                continue
            f=fs[k[0]]
            y=f["years"][0]
            if 60<=int(f["sic"][:2])<=67 or y.get("assets",0)<1e8:
                continue
            v=financial(f)
            # Keep losses and negative cash flows. No requirement for future filings or R&D.
            if v["quality"] is None or abs(v["quality"])>2 or v["growth"] is None:
                continue
            b=preceding(f,history[k[0]])
            adoption,technology=innovation(f,b,docs)
            mom,prior=strength(bars[s],days)
            rows.append(dict(symbol=s,cik=k[0],link=k[1],acc=f["acc"],filed=f["filed"],end=f["end"],
                    sic=f["sic"],previous=b["acc"] if b else None,prior_filed=b["filed"] if b else None,
                    momentum=mom,prior=prior,adoption=adoption,technology=technology,**v))
        attach(rows)
        chosen=select(rows)
        # Only the preselected full portfolio can trigger the dynamic exit overlays.
        reviews={}
        span=max(h for h in HORIZONS if i+h<156)
        for j in chosen["full"]:
            x=rows[j]
            s=x["symbol"]
            buy=p["quotes"][s].get(m["entry"])
            marks=[]
            for q in range(3,span,3):
                later,calendar=records[i+q]
                now=calendar[-1]
                quote=p["quotes"][s].get(now)
                price=quote[1]/buy[0] if quote and buy else None
                f=later.get(x["cik"])
                val=financial(f) if f else {}
                bad=None
                if val.get("growth") is not None and val.get("margin") is not None:
                    bad=(val["growth"]<0 and val["margin"]<-.02) or (
                        val["growth"]<-.1 and val["conversion"] is not None and val["conversion"]<0)
                yr=strength(bars[s],calendar)[1]
                spy=strength(bars["SPY"],calendar)[1]
                weak=yr<spy-.10 if None not in (yr,spy) else None
                marks.append(dict(q=q,signal=now,price=price,weak=weak,bad=bad,
                                  filed=f["filed"] if f else None,acc=f["acc"] if f else None))
            reviews[s]=marks
        cohorts.append(dict(i=i,entry=m["entry"],signal=day,pool=rows,members=len(labels),
                            chosen=chosen,legacy=legacy[i],reviews=reviews))
    return cohorts,p,history
