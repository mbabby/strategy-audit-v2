"""Standard library only. Rebuild ranks from the dated inputs and four raw ballots."""
from pathlib import Path
from statistics import fmean
from math import isclose
import gzip,hashlib,json

DOC=Path(__file__).resolve().parents[1]/"docs"
PIN="0ef8fd3155b35eec04889376938f67427d589480bc2ed101e436b9a69964f9b5"


def read(name,pin):
    data=(DOC/("v33-"+name)).read_bytes()
    obj=json.loads(gzip.decompress(data) if name.endswith("gz") else data)
    raw=json.dumps(obj["payload"],sort_keys=True,ensure_ascii=False,separators=(",",":")).encode()
    if hashlib.sha256(raw).hexdigest()!=pin or obj["sha"]!=pin:
        raise ValueError(name)
    return obj["payload"]


def pct(vals,i):
    v=vals[i]
    keep=[a for a in vals if a is not None]
    if v is None or len(keep)<2:
        return .5
    return (sum(a<v for a in keep)+(keep.count(v)-1)/2)/(len(keep)-1)


def main():
    z=read("report.json",PIN)
    plan,votes,tape=[read(k,p) for k,p in zip(["design.json.gz","votes.json","observed.json.gz"],z["inputs"])]
    arms=["plain","chain","placebo","bear","dual"]
    scores={k:[] for k in arms}
    cloud={}
    net={k:[] for k in ["base"]+arms}
    for p,t,r in zip(plan["rounds"],tape,z["years"]):
        for name,rows in p["sets"].items():
            fin=[[x["fin"][j] for x in rows] for j in [2,4,7,8]]
            ids=[x["cik"] for x in rows]
            count=range(len(ids))
            a={k:votes["answers"][f'{p["year"]}-{name}-{k}']["reply"] for k in arms[:-1]}
            for method in net:
                strength=[]
                for i in count:
                    score=fmean(pct(col,i) for col in fin)
                    if method!="base":
                        use=["chain","bear"] if method=="dual" else [method]
                        cols=[[fmean(a[m]["x"+str(j)][key] for m in use)*sign for j in count]
                              for key,sign in [("growth",1),("margin",1),("risk",-1)]]
                        obs=t["actual"][str(ids[i])]["future"]
                        if obs:
                            scores[method].append(abs(cols[0][i]-100*obs["growth"]))
                            if name=="compute":
                                cloud.setdefault((p["year"],rows[i]["s"]),{})[method]=scores[method][-1]
                        score=(score+fmean(pct(col,i) for col in cols))/2
                    strength.append((-score,ids[i]))
                pick=[i for _,i in sorted(strength)[:2]]
                if pick!=r["portfolios"][name][method]["ids"]:
                    raise ValueError((p["year"],name,method))
                gross=fmean(t["actual"][str(i)]["pay"]["gross"] for i in pick)
                net[method].append(gross*.999/1.001-1-.0228)
    for arm,values in net.items():
        if not isclose(fmean(values),z["returns"]["all"][arm]["mean"],abs_tol=1e-10):
            raise ValueError(arm)
        if arm in scores and not isclose(fmean(scores[arm]),z["quality"]["all"]["stats"][arm]["growth"]):
            raise ValueError("target error")
        print(arm, f"{fmean(values):.2%}",len(values))
    # Post-run sensitivity only. Exclusions never change the original rankings.
    for skip in [None,2025,"AAOI"]:
        subset=[v for key,v in cloud.items() if skip not in key]
        gain=[fmean(v[k]-v["chain"] for v in subset) for k in ("plain","placebo")]
        print("compute excluding",skip,len(subset),"MAE reduction vs plain / placebo (pp)",
              *(round(x,3) for x in gain))
    print("V33 independent replay OK")


if __name__=="__main__":
    main()
