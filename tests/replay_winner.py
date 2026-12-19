"""Independent standard-library replay of the published selection and sale effects."""
from pathlib import Path
import json,gzip,hashlib
from statistics import fmean

DOC=Path(__file__).resolve().parents[1]/"docs"


def read(name,pin):
    raw=(DOC/("v30-"+name)).read_bytes()
    obj=json.loads(gzip.decompress(raw) if name.endswith("gz") else raw)
    canonical=json.dumps(obj["payload"],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    assert hashlib.sha256(canonical).hexdigest()==pin==obj["sha"]
    return obj["payload"]


def pick(pool):
    factors={}
    for k in ("quality","conversion","growth","margin","momentum","sales","industry_mom","capex",
              "research","rd_change","adoption","technology"):
        v=sorted(r[k] for r in pool if r[k] is not None)
        ranks={n:(i+(v.count(n)-1)/2)/(len(v)-1) for i,n in enumerate(v)
               if len(v)>1 and (i==0 or n!=v[i-1])}
        factors[k]=[ranks.get(x[k],.5) for x in pool]
    def score(j):
        base=fmean(factors[k][j] for k in ("growth","margin","quality","conversion","momentum"))
        industry=fmean(factors[k][j] for k in ("sales","industry_mom","capex"))
        innovation=fmean(factors[k][j] for k in ("research","rd_change","adoption","technology"))
        return round(fmean([base]*5+[industry,innovation]),10)
    return sorted(range(len(pool)),key=lambda j:(-score(j),pool[j]["cik"]))[:20]


def orders(marks,h):
    answer=dict(joint=None,double=None,trail=None)
    top=1.
    broken=[]
    for v in marks:
        j=v["q"]
        if j>=h:
            break
        if v["price"] is None:
            continue
        top=max(top,v["price"])
        if v["price"]>=2 and answer["double"] is None:
            answer["double"]=j
        if v["price"]<=.70*top and answer["trail"] is None:
            answer["trail"]=j
        if v["weak"] and v["bad"] and v["price"]<=.75*top:
            if (j-3) in broken and answer["joint"] is None:
                answer["joint"]=j
            broken.append(j)
    return answer


def replay():
    if not __debug__:
        raise RuntimeError("run without -O")
    plan=read("design.json.gz","0b88f15413579acf972785eb8db2324efc296c0f6776f89276d2a632c98c5e31")
    tape=read("outcomes.json.gz","e266a66a053b85e2d803329ec016568902ae18c15f73648e6ca58f6ef723bad8")
    result=read("report.json","925d8b83a1054b9376834f9c4cf44d6ce01b79bb46ef334d2658e5907e2cfa4d")
    assert len(plan["cohorts"])==len(tape["rows"])==40
    chosen=[pick(m["pool"]) for m in plan["cohorts"]]
    for h in (36,60):
        counts=known=0
        nets={k:[] for k in ("full","double","trail","joint")}
        for m,r,ids in zip(plan["cohorts"],tape["rows"],chosen):
            if str(h) not in r["periods"]:
                continue
            t=r["periods"][str(h)]
            assert m["chosen"]["full"]==ids
            for j in ids:
                x=m["pool"][j]
                s=x["symbol"]
                assert x["filed"]<m["signal"]<m["entry"]
                hold=t["legs"][s]
                if hold["state"] in ("traded","merger"):
                    known+=1
                    counts+=hold["net"]>=h//12-1
                nets["full"].append(hold["net"])
                for k,q in orders(m["reviews"][s],h).items():
                    y=t["exits"][s][k]
                    assert q==y["quarter"]
                    v=(1+y["at_sale"])*(1+y["spy_leg"])-1 if y["executed"] else hold["net"]
                    assert abs(v-y["net"])<1e-10
                    nets[k].append(v)
        expected=result["periods"][str(h)]["portfolio"]
        assert known==expected["full"]["known"] and counts==expected["full"]["wins"]
        for k,v in nets.items():
            assert abs(fmean(v)-h*.0228/12-expected[k]["net"])<1e-10
        print(h,counts,known,expected["full"]["net"])
    print("V30 independent replay OK")


if __name__=="__main__":
    replay()
