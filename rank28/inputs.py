"""Freeze signals independently of return settlement."""
from collections import defaultdict
from bisect import bisect_right
from decision27 import DOC,DATA,load,lock,checksum,portfolio,panel,index,cards,PRICES,PANEL,TEXT
from decision_score import load_protocol
from value import accounts
from .extension import sources,extract,construct
from .policy import require,features,indicators,candidates

LOCAL=DATA.parent/"rank28"
PLAN=DOC/"v28-plan.json"
TAPE=DOC/"v28-outcomes.json"
REVIEWS=DOC/"v28-reviews.json"
REPORT=DOC/"v28-summary.json"
OLD=DOC/"v27-offsets.json"
OFFSET_SHA="6795a4936dfb8e380629d3b748e1d3f7a1bd52ab04135420fec499378903f2bb"


def bars(db,names):
    prices=defaultdict(dict)
    data=db.execute("""select ticker,date::date,adj_close from quotes
        where ticker in (select unnest(?)) and date between '2012-09-01' and '2025-11-01'
        and volume>0 and high>low and adj_close>0 and source not like 'carried%'""",
        [sorted(names|{"SPY"})])
    while True:
        rows=data.fetchmany(50000)
        if not rows:
            break
        for s,d,v in rows:
            require(str(d) not in prices[s],"duplicate close")
            prices[s][str(d)]=v
    return prices


def build():
    base,h=panel.load()
    docs,dh=index.load()
    require(h==PANEL and dh==TEXT and checksum(DATA/"prices.parquet")==PRICES,"sources")
    annual,_=accounts.load()
    with sources.connect() as db:
        more=extract(db)
        annual.extend(more)
        require(annual==sorted(annual,key=lambda x:(x["filed"],x["acc"])),"filing order")
        p=construct(db,annual)
        require(p["months"][:120]==base["months"][:120],"V19 inputs")
        groups=[portfolio.rank_month(m)["good"] for m in p["months"][:144]]
        prices=bars(db,set().union(*groups))
    filings={x["acc"]:x for x in annual}
    calendar=sorted(prices["SPY"])
    months=[]
    quotes={}
    for i,names in enumerate(groups):
        m=p["months"][i]
        day=m["signal"]
        end=bisect_right(calendar,day)
        require(calendar[end-1]==day,"signal close")
        pool=[]
        for s in names:
            x=m["stocks"][s]
            v=indicators(calendar[end-253:end],prices["SPY"],prices[s])
            f=features(x,day,filings[x["accession"]],v)
            pool.append(dict(symbol=s,**f))
            if i<120 and i%12==0:
                quotes[f["acc"]]=cards(x,docs)
        months.append(dict(signal=day,entry=m["entry"],exit=p["months"][i+12]["entry"],
                           pool=pool,pairs=candidates(pool)))
    return months,quotes,p


def outcomes(p,months):
    p["rights"]=load_protocol()["events"]
    scorer=portfolio.Scorer(p)
    def leg(i,s):
        x=scorer.settle(i,12,[(i,s,1.)])
        return {k:x[k] for k in ("net","stress","delay","loss","unresolved","missing","cash")}
    return [dict(spy=leg(i,"SPY"),legs=[leg(i,x["symbol"]) for x in m["pool"]])
            for i,m in enumerate(months)]
