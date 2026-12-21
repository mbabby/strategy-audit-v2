"""Dated public snapshots, separated from the realized quarterly and daily records."""
import json
from statistics import median
from cloud34.archive import read,ARCHIVE
from cloud34.data import DOC,HOME as OLD,connect,market,FIRMS,LOCAL,checksum,load,age
from cloud34.study import DESIGN as OLD_DESIGN,freeze
from cloud34.ledger import gross

HOME=OLD.parent/"gap35"
EST=DOC/"v35-estimates.json"
TAPE=DOC/"v35-prices.json"
PLAN=DOC/"v35-plan.json"
VOTES=DOC/"v35-votes.json"
REPORT=DOC/"v35-report.json"
POLICY=dict(n=14,maxDays=22,side=.001,budget=.0057,entry=-1,reaction=1,exit=20,
            minGap=.01,minBeat=60,minUp=55,arms=["blind","anchors","full"],
            forecast="absolute revenue error divided by actual; same observations",
            primary="full vs analyst, guide and expanding bias; gate vs all stocks and SPY",
            weight="one equal opportunity per issuer within each round, otherwise SPY",
            decision="stock only if full estimate >=101% of market and beat>=60 and up>=55; else SPY",
            controls="apply same gate to anchors and blind; simple bias vs consensus >=1%; equal stock; SPY",
            secondary="post-reaction drift, freshness <=7 days, halves, issuer exclusions, doubled fees")


def midpoint(interval):
    lo,hi=interval
    if not 0<lo<=hi:
        raise ValueError("range")
    return (lo+hi)/2


def eligible(stamp,entry,release):
    return stamp<entry<release and age(release,stamp)<=POLICY["maxDays"]


def bars(tape,release,horizon):
    trading=[x[0] for x in tape]
    n=trading.index(release)
    if n<1 or n+horizon>=len(tape) or horizon<1:
        raise ValueError("session")
    return trading[n-1],trading[n+1],trading[n+horizon]


def records():
    raw=json.loads(EST.read_text())
    expected={(s,i) for s in ("NVDA","AMD","MRVL","ANET") for i in range(1,15)}
    if len(raw)!=len(expected) or {(x["symbol"],x["round"]) for x in raw}!=expected:
        raise ValueError("coverage")
    return sorted(raw,key=lambda x:(x["round"],x["symbol"]))


def extract():
    raw=records()
    ids={n for x in raw for n in [x["acc"],x["prior"]]}
    sources=json.loads((DOC/"v31-sources.json").read_text())
    paths=[]
    for name,_,h in sources:
        if name.startswith("part-") or name in ("stock_prices.parquet","stock_dividend_events.parquet"):
            if checksum(LOCAL/name)!=h:
                raise ValueError(name)
            if name.startswith("part-"):
                paths.append(str(LOCAL/name))
    with connect() as db:
        db.read_parquet(paths).create_view("events")
        observed=set(db.sql(f"""select distinct cik::bigint,accessionNumber,filingDate from events
             where accessionNumber in {tuple(sorted(ids))} and form='8-K'
             and list_contains(string_split(items,','),'2.02')""").fetchall())
        tape=market(db)
    out={}
    days=[x[0] for x in tape["SPY"]]
    for r in raw:
        s,d=r["symbol"],r["released"]
        for a,t in [(r["acc"],d),(r["prior"],r["guideDate"])]:
            if (FIRMS[s],a,t) not in observed:
                raise ValueError((s,t))
        pos=days.index(d)
        dates=days[pos-22:pos+POLICY["exit"]+1]
        series={}
        for k in (s,"SPY"):
            seq=[x for x in tape[k] if x[0] in dates]
            if [x[0] for x in seq]!=dates or len(seq)!=43:
                raise ValueError((s,d,"missing trading days"))
            series[k]=[x for i,x in enumerate(seq) if i in (0,20,21,22,23,42) or x[2]]
        out[s+"-"+d]=series
    return out


def percent(a,b):
    return round((a/b-1)*100,4)


def history(seen,s,day):
    return [[percent(x["actual"],x["market"]),percent(x["actual"],x["guide"])]
            for x in seen if x["symbol"]==s and max(x["released"],x.get("filed",""))<day]


def prepare():
    prices=load(TAPE)["payload"]
    old=load(OLD_DESIGN)["payload"]["rounds"]
    fs=read(ARCHIVE)["fs"]
    cases=[]
    seen=[]
    excluded=[]
    for r in records():
        i=r["round"]
        s=r["symbol"]
        day=r["released"]
        key=s+"-"+day
        tape=prices[key]
        # Last six stored reference marks include D-22, D-2, D-1, D, D+1, D+20.
        seq=tape["SPY"]
        entry,react,exitday=bars(seq,day,len([x for x in seq if x[0]>day]))
        c=r["consensus"]
        if not c:
            excluded.append(key)
            continue
        if (not eligible(c["date"],entry,day) or not r["guideDate"]<c["date"]
                or not c["value"]>0 or not all(u.startswith("https://") for u in (c["url"],r["guideSource"]))):
            raise ValueError(key)
        p=old[i-1]
        x=next(a for a in p["rows"] if a["symbol"]==s)
        if not x["filed"]<p["day"]<entry:
            raise ValueError("timing")
        quarters=fs[s]
        j=next(n for n,f in enumerate(quarters) if f["acc"]==x["acc"])
        y=quarters[j+1]
        start=quarters[j-3]
        if (not start["filed"]<entry or not x["end"]<y["end"]<day<=y["filed"]
            or age(day,y["end"])>85 or not 345<=age(y["end"],start["end"])<=385):
            raise ValueError("quarter "+key)
        prior=start["sales"]/1e6
        guide=midpoint(r["range"])
        width=round((r["range"][1]-guide)/guide*100,4)
        last=[x[0] for x in seq if x[0]<entry][-1]
        def momentum(k):
            return round(100*(gross(tape[k],seq[0][0],last)-1),4)
        past=history(seen,s,entry)
        bias=median(v[0] for v in past[-4:]) if past else 0
        fin=dict(vector=x["fin"],stock20=momentum(s),spy20=momentum("SPY"),
                 context=x["extra"],age=age(entry,p["day"]))
        cases.append(dict(key=key,symbol=s,round=i,entry=entry,mark=last,fin=fin,role=x["extra"]["role"],
                          surpriseHistory=past[-4:],consensusGrowth=percent(c["value"],prior),
                          guideGrowth=percent(guide,prior),rangeWidth=width,prior=prior,market=c["value"],
                          guide=guide,daysOld=age(day,c["date"]),calibrated=round(c["value"]*(1+bias/100),6)))
        def returns(a,b):
            return [gross(tape[k],a,b) for k in [s,"SPY"]]
        seen.append(dict(key=key,symbol=s,market=c["value"],guide=guide,actual=y["sales"]/1e6,
                         released=day,filed=y["filed"],acc=y["acc"],end=y["end"],reactionDay=react,
                         exit=exitday,window=returns(entry,react),drift=returns(react,exitday),
                         holding=returns(entry,exitday)))
    return cases,seen,excluded


if __name__=="__main__":
    freeze(TAPE,extract())
    samples,outcomes,missing=prepare()
    print(len(samples),missing)
