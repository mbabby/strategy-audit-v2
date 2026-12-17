"""Only observations public strictly before the order date can enter features."""
import csv,re,subprocess
from statistics import fmean,median
from collections import defaultdict
from datetime import date,timedelta
from foundation.ingest import read
from frontier.data import ETF
from recovery import study
from .sources import ROOT
from . import accounts

SECTORS=ETF[1:10]
POLICY={
    "XLB":r"steel|aluminum|minerals?|mining|timber",
    "XLE":r"energy|oil|natural gas|petroleum|coal",
    "XLF":r"bank(s|ing)?|financial|credit|lending",
    "XLV":r"health|medical|drug(s)?|pharmaceutical|vaccine(s)?",
    "XLI":r"transportation|defense|infrastructure|manufacturing|aviation|shipbuilding",
    "XLP":r"agricultur(e|al)|food|farm(ers)?",
    "XLY":r"automobile(s)?|vehicle(s)?|housing|consumer(s)?",
    "XLU":r"electricity|electric|power|grid|water",
    "XLK":r"cyber\w*|artificial intelligence|semiconductors?|digital|technology|telecommunications?"
}
ORDER_URL=("https://www.federalregister.gov/api/v1/documents.json?per_page=1000&order=oldest"
    "&conditions%5Bpresidential_document_type%5D%5B%5D=executive_order"
    "&conditions%5Bpublication_date%5D%5Bgte%5D=2012-01-01&conditions%5Bpublication_date%5D%5Blte%5D=2025-12-31"
    "&fields%5B%5D=document_number&fields%5B%5D=title&fields%5B%5D=publication_date&fields%5B%5D=executive_order_number")
RATE_URL="https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFEDTARU&cosd=2012-01-01&coed=2025-12-31"


def policy_data(online=False):
    ROOT.mkdir(parents=True,exist_ok=True)
    for filename,url in (("orders.json",ORDER_URL),("targets.csv",RATE_URL)):
        path=ROOT/filename
        if online and not path.exists():
            tmp=path.with_suffix(".download")
            subprocess.run(["curl","-qfsSL","--proto","=https","--proto-redir","=https",
                            "--max-time","80","--retry","2","--max-filesize","5000000",url,"-o",str(tmp)],check=True)
            tmp.replace(path)
    raw=read(ROOT/"orders.json")
    if raw["total_pages"]!=1 or raw["count"]!=len(raw["results"]):
        raise ValueError("truncated policy archive")
    orders={}
    for x in sorted(raw["results"],key=lambda x:x["publication_date"]):
        key=x["executive_order_number"]
        if not key or key in orders:
            continue
        sectors=[s for s,p in POLICY.items() if re.search(r"\b(?:"+p+r")\b",x["title"],re.I)]
        orders[key]=dict(day=x["publication_date"],doc=x["document_number"],sectors=sectors)
    with (ROOT/"targets.csv").open(encoding="utf-8-sig") as f:
        rates={r["observation_date"]:float(r["DFEDTARU"]) for r in csv.DictReader(f)
               if "2012-01-01"<=r["observation_date"]<="2025-12-31" and r["DFEDTARU"] not in ("",".")}
    if len(orders)!=775 or len(rates)<5100:
        raise ValueError("unexpected policy coverage")
    return list(orders.values()),rates


def rank(values):
    if len(values)<2:
        return [0.]*9
    return [(sum((values[s]>v)-(values[s]<v) for v in values.values())/(len(values)-1)
            if s in values else 0.) for s in SECTORS]


def annual_features(current,cutoff):
    grouped=defaultdict(list)
    for r in current:
        if r["day"]<cutoff:
            continue
        for k,v in r["x"].items():
            grouped[k,r["sector"]].append(v)
    vectors={}
    for k in ("income","flow","equity","research","capex"):
        vectors[k]=rank({s:median(grouped[k,s]) for s in SECTORS if len(grouped[k,s])>=8})
    return vectors


def mentor_features(reports):
    signals={}
    for k in ("sectors","core","increase","votes","concentrated"):
        def weigh(r,s):
            v=r["sectors"].get(s,0.)
            if k=="votes":
                return float(v>=.05)
            if k=="concentrated":
                return v*r["top5"]
            return r[k].get(s,0.)
        signals[k]=rank({s:sum(weigh(r,s) for r in reports) for s in SECTORS})
    return signals


def age(day,n):
    return str(date.fromisoformat(day)-timedelta(days=n))


def latest(state,row):
    old=state.get(row["id"])
    if not old or old["period"]<row["period"]:
        state[row["id"]]=row


def build(p,annual,managers,policy,macro):
    dates=p["dates"]
    orders,rates=policy
    book,people={},{}
    i=j=0
    result=[]
    for t,day in enumerate(dates):
        if not "2014-01"<=day[:7]<="2025-12" or dates[t-1][:7]==day[:7]:
            continue
        cutoff=dates[t-1]
        while i<len(annual) and annual[i]["day"]<cutoff:
            latest(book,annual[i])
            i+=1
        while j<len(managers) and managers[j]["day"]<cutoff:
            latest(people,managers[j])
            j+=1
        active=[r for r in people.values() if r["eligible"] and r["day"]>=age(day,125)
                and r["period"]>=age(day,185)]
        events=[e for e in orders if age(day,90)<=e["day"]<cutoff and e["sectors"]]
        x=annual_features(book.values(),age(day,460))
        x.update(mentor_features(active))
        x["policy"]=rank({s:sum(s in e["sectors"] for e in events) for s in SECTORS})
        x["trend"]=rank({s:c[t-1]/c[t-64]-1 for s,c in zip(SECTORS,p["close"][1:10])})
        vix=study.last(macro[0],dates,t-2)[0]
        two,ten=study.last(macro[1],dates,t-2)
        target=rates[dates[t-2]]
        change=target-rates[dates[t-65]]
        env=dict(tight=change>0,inverted=two>ten,fear=vix>=25)
        meta=dict(date=day,cutoff=cutoff,annual=annual[i-1]["day"],last_filing=managers[j-1]["day"] if j else None,
                  disclosures=[r["acc"] for r in active],events=[e["doc"] for e in events],
                  policy_rate=target,change=change,vix=vix,slope=ten-two,macro_day=dates[t-2])
        result.append(dict(index=t,meta=meta,env=env,x=x))
    if len(result)!=144:
        raise ValueError("expect 144 months")
    return result
