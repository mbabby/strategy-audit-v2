"""As-filed accounting and matched industry cohorts. Windows refer to disclosure years."""
from collections import Counter,defaultdict
from datetime import date
from statistics import median
from functools import lru_cache
from math import isfinite
from apprentice.design import pool, DOC, HOME, digest, read
from earning import accounts
from progress25.data import SOURCE
from apprentice.engine import lock,load

RUN=HOME.parent/"cycle26"
SAMPLE=DOC/"v26-sample.json"
PLAN=DOC/"v26-plan.json"
OUT=DOC/"v26-archive.json"
GROUPS={"resources":[10,12,13,14],"machinery":[33,34,35,37,39],
        "electronics":[36,38],"commerce":list(range(50,60)),"services":[73],
        "health":[28,80,87],"networks":[48,49],
        "consumer":list(range(20,28))+[29,30,31,32]}
NDEV=60
NTEST=50
SIC={s:k for k,v in GROUPS.items() for s in v}
REFERENCE="https://www.sec.gov/Archives/edgar/data/1084991/000108499124000017/ngs-20231231.htm"
OVERRIDE={("0001084991-24-000017",0):(15008000,121167000),
          ("0001084991-24-000017",1):(10360000,84825000)}
TAGS=("contracts","sales","revenue")


def need(ok,msg):
    if not ok:
        raise ValueError("V26 "+msg)


def tags(y):
    return {k:y[k] for k in TAGS if k in y}


def revenue(y,acc,lag):
    v=tags(y)
    if (acc,lag) in OVERRIDE:
        contracts,total=OVERRIDE[acc,lag]
        if v==dict(contracts=contracts,revenue=total):
            return total
    if len(set(v.values()))==1 and all(isfinite(x) and x>0 for x in v.values()):
        return next(iter(v.values()))
    return None


def statement(f,lag):
    y=f["years"][lag]
    s=revenue(y,f["acc"],lag)
    if s and "operating" in y:
        return [s,y["operating"]]


def change(anchor,later):
    return [round((b-a)*10000/anchor[0]) for a,b in zip(anchor,later)]


def label(outcomes):
    if len(outcomes)!=2 or not all(outcomes):
        return None
    if all(g>=-1000 and p>=-200 for g,p,peer in outcomes):
        return "R"
    if all(p<=-300 and p-peer<=-200 for g,p,peer in outcomes):
        return "P"
    return "M"


def signal(f):
    before,now=statement(f,1),statement(f,0)
    y=f["years"][0]
    if not before or not now or min(now[0],before[0])<1e7 or y.get("assets",0)<1e8:
        return
    if max(abs(z[1]/z[0]) for z in (now,before))>1:
        return
    g,d=change(before,now)
    def ratio(field):
        return round(10000*y[field]/before[0]) if field in y else None
    features=dict(g=g,d=d,prior=round(before[1]*10000/before[0]),ocf=ratio("ocf"),
                  capex=ratio("capex"),rd=ratio("rd"),gross=ratio("gross"))
    return dict(before=before,now=now,features=features)


def legacy():
    prior=load(DOC/"v25-plan.json")
    need(prior["sha"]=="55e70f2a864fa7980ef28d9622baefeff667790570833024f54f2ba94aa5748c","old cohort")
    return {x["cik"] for x in pool()}|{x["cik"] for x in prior["payload"]["rows"]}


def check(rows):
    ids={x["cik"] for x in rows}
    need(len(rows)==len(ids)==len(GROUPS)*(NDEV+NTEST) and not ids & legacy(),"overlap")
    for x in rows:
        y=int(x["filed"][:4])
        need((2013<=y<=2016 if x["role"]!="test" else 2020<=y<=2022),"calendar")
        f=x["features"]
        need([f["g"],f["d"]]==change(x["before"],x["now"]) and (f["g"]<=-500 or f["d"]<=-200),"stress")
        need(x["peers"]>=8 and x["group"]==SIC[int(x["sic"][:2])],"peer group")
        need(set(f)==set("g d prior ocf capex rd gross peer_g peer_d".split()),"forecast fields")
        need(x["label"]==label(x["outcomes"]),"incorrect label")
        for j,(o,t) in enumerate(zip(x["outcomes"],x["follow"]),2):
            if o:
                need(t and x["filed"]<t["filed"]<str(y+4) and t["n"]>=5 and
                     o==change(x["before"],t["values"])+[t["median"]],"future date or value")
                need(abs((date.fromisoformat(t["end"])-date.fromisoformat(x["end"])).days-365*j)<=38,"period")
    for group in GROUPS:
        need(Counter(x["role"] for x in rows if x["group"]==group)==
             dict(learn=NDEV//2,confirm=NDEV//2,test=NTEST),"unbalanced")


def build():
    annual,meta=accounts.load("annual")
    need(meta["sha"]==SOURCE,"changed SEC archive")
    idx={x["acc"]:x for x in annual}
    years=defaultdict(list)
    signals={}
    sets=defaultdict(list)
    counts=Counter()
    for f in annual:
        years[f["cik"]].append(f)
        for j,y in enumerate(f["years"]):
            if len(set(tags(y).values()))>1:
                counts["confirmed" if revenue(y,f["acc"],j) else "conflict"]+=1
        sic=int(f["sic"][:2])
        yr=int(f["filed"][:4])
        if sic not in SIC or yr not in (2013,2014,2015,2016,2020,2021,2022):
            continue
        s=signal(f)
        if not s:
            continue
        x=dict(**{k:f[k] for k in ("cik","name","sic","acc","filed","end")},**s,group=SIC[sic],
               sales_tags=[tags(y) for y in f["years"][:2]])
        signals[f["acc"]]=x
        for key in (sic,SIC[sic]):
            sets[yr,key].append(x)

    @lru_cache(None)
    def follow(acc,k):
        f=idx[acc]
        later=[g for g in years[f["cik"]] if f["filed"]<g["filed"]<str(int(f["filed"][:4])+4)
               and abs((date.fromisoformat(g["end"])-date.fromisoformat(f["end"])).days-365*k)<=38]
        if not later:
            return
        g=min(later,key=lambda x:(x["filed"],x["acc"]))
        return dict(acc=g["acc"],filed=g["filed"],end=g["end"],values=statement(g,0),tags=tags(g["years"][0]))

    used=legacy()
    chosen=[]
    # Complete issuer assignment using only signal-period records, before fetching any outcomes.
    for role,start,end,n in [("dev",2013,2016,NDEV),("test",2020,2022,NTEST)]:
        for group in GROUPS:
            possible=[x for x in signals.values() if x["group"]==group and start<=int(x["filed"][:4])<=end
                      and (x["features"]["g"]<=-500 or x["features"]["d"]<=-200)]
            total=0
            for x in sorted(possible,key=lambda x:digest(["sector-v26",x["acc"]])):
                if x["cik"] in used:
                    continue
                year=int(x["filed"][:4])
                for key in (int(x["sic"][:2]),group):
                    peers=list({p["cik"]:p for p in sets[year,key] if p["cik"]!=x["cik"]}.values())
                    if len(peers)>=8:
                        break
                if len(peers)<8:
                    continue
                used.add(x["cik"])
                cohort=role if role=="test" else ("learn" if total<n//2 else "confirm")
                ft=dict(x["features"])
                for k in ("g","d"):
                    ft["peer_"+k]=median(p["features"][k] for p in peers)
                base={k:v for k,v in x.items() if k!="features"}
                record=dict(**base,features=ft,role=cohort,slot=total,peers=len(peers),peer_key=key,
                            peer_hash=digest([p["acc"] for p in peers]))
                chosen.append((record,peers))
                total+=1
                if total==n:
                    break
            need(total==n,f"{group} {role} {total}/{n}")
    rows=[]
    missing=Counter()
    for x,peers in chosen:
        outcomes=[]
        details=[]
        for k in (2,3):
            t=follow(x["acc"],k)
            marks=[]
            for peer in peers:
                z=follow(peer["acc"],k)
                if z and z["values"]:
                    marks.append(change(peer["before"],z["values"])[1])
            issue=("no_report" if not t else "fields" if not t["values"] else
                   "thin_peers" if len(marks)<5 else None)
            if issue:
                missing[issue]+=1
            details.append(dict(t or {},n=len(marks),median=median(marks) if marks else None,reason=issue))
            outcomes.append(None if issue else change(x["before"],t["values"])+[median(marks)])
        rows.append(dict(**x,outcomes=outcomes,label=label(outcomes),follow=details))
    check(rows)
    return dict(rows=rows,missing=dict(missing),quality=dict(counts),source=SOURCE,evidence=REFERENCE)


def read_plan():
    return load(SAMPLE)["payload"]["rows"]


if __name__=="__main__":
    print(lock(SAMPLE,build()))
