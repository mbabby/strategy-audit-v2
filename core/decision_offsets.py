"""Post-hoc month sensitivity of the mechanical screen, no extra GPT trials."""
from math import sqrt
from statistics import fmean,stdev
from decision27 import (DOC,PANEL,TEXT,PRICES,DATA,COSTS,CAPITAL,SIC,panel,index,checksum,
                        choose,check,portfolio,connect,need,cards,load,PLAN)
from decision_score import load_protocol,benchmark,trap


def build():
    p,h=panel.load()
    docs,dh=index.load()
    need(h==PANEL and dh==TEXT and checksum(DATA/"prices.parquet")==PRICES,"offset input")
    p["rights"]=load_protocol()["events"]
    scorer=portfolio.Scorer(p)
    ref=benchmark()
    plan=load(PLAN)["payload"]["months"]
    out=[]
    with connect() as db:
        db.read_parquet(str(DATA/"prices.parquet")).create_view("q")
        for i,m in enumerate(p["months"][:120]):
            names=portfolio.rank_month(m)["good"]
            day=m["signal"]
            bars=dict(db.execute("""select ticker,list(adj_close order by date desc) from q
                where ticker in (select unnest(?)) and date::date<=?::date
                and date::date>?::date-interval 140 day and adj_close>0 and volume>0 and high>low
                group by ticker""",[names,day,day]).fetchall())
            pool=[]
            for s in names:
                v=bars.get(s,[])[:64]
                vol=round(sqrt(252)*stdev(a/b-1 for a,b in zip(v,v[1:])),6) if len(v)==64 else None
                x=m["stocks"][s]
                sic=int(x["sic"][:2])
                sector=SIC.get(sic,"transport" if 40<=sic<48 else "SIC"+str(sic))
                pool.append(dict(x,symbol=s,ids=sorted(cards(x,docs)),sector=sector,vol=vol))
            pairs=choose(pool)
            check(dict(m,pool=pool,pairs=pairs))
            if i%12==0:
                need(pairs==plan[i//12]["pairs"],"original trades")
            group=names[:20]
            for j,k in pairs:
                group[j]=names[k]
            spy=float(ref[i,"spy"]["net"])
            def settle(group):
                legs=[scorer.settle(i,12,[(i,s,1.)]) for s in group]
                traps=[trap(t,spy) for t in legs]
                return dict(net=fmean(t["net"] for t in legs),loss=fmean(t["loss"] for t in legs),
                            traps=traps.count(True),unknown=traps.count(None))
            out.append(dict(i=i,entry=m["entry"],A=settle(names[:20]),B=settle(group),
                            pairs=[[names[j],names[k]] for j,k in pairs]))
    return out


def summary(rows):
    ref=benchmark()
    need([x["i"] for x in rows]==list(range(120)),"offset coverage")
    for x in rows:
        old=ref[x["i"],"quality"]
        need(x["entry"]==old["entry"] and abs(x["A"]["net"]-float(old["net"]))<1e-10,"offset baseline")
    out=[]
    for j in range(12):
        sample=rows[j::12]
        def gap(x,key="net"):
            return x["B"][key]-x["A"][key]-(COSTS["B"]-COSTS["A"])/CAPITAL
        out.append(dict(start=sample[0]["entry"],gap=fmean(map(gap,sample)),
            loss=fmean(gap(x,"loss") for x in sample),wins=sum(gap(x)>0 for x in sample),
            additional_traps=sum(x["B"]["traps"]-x["A"]["traps"] for x in sample),
            unknown=sum(x[a]["unknown"] for x in sample for a in "AB")))
    return out
