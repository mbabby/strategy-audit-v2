"""Post-hoc diagnostics only. No changes to the sealed decisions or model memory."""
from random import Random
from statistics import median, fmean

import lab
import lab_data as data
from lab_eval import bounds, mask_return, shuffle_mask, h01
from transport import digest
from research_export import table


def positions(bars,trades):
    dates={x.time:i for i,x in enumerate(bars)}
    mask=[False]*len(bars)
    for t in trades:
        start=dates[t["entry"]]
        end=dates[t["exit"]]+int(t["reason"]=="mark")
        if not start<end or any(mask[start:end]):
            raise ValueError("重叠或无效成交")
        mask[start:end]=[True]*(end-start)
    return mask


def matched(row,panel,draws=999):
    results=[]
    for s,r in row["test"]["details"].items():
        b=panel[s]
        prices=[x.open for x in b]+[b[-1].close]
        mask=positions(b,r["ledger"])
        ret=mask_return(prices,mask,10)[0]
        if abs(ret-r["total"])>1e-9:
            raise ValueError("与持仓路径复算不符")
        rng=Random(digest([s,row["idea"]["rule"],"diagnostic"]))
        samples=[shuffle_mask(mask,rng) for _ in range(draws)]
        results.append((fmean(mask),len(set(bytes(x) for x in samples)),
                        [mask_return(prices,x,10)[0] for x in samples]))
    random_net=median(fmean(v) for v in zip(*(item[2] for item in results)))
    return dict(exposure=fmean(item[0] for item in results),
                min_permutations=min(item[1] for item in results),random_net=random_net,
                edge_random=row["test"]["metrics"]["net"]-random_net)


def diagnostics(result):
    panel={}
    for s in data.BLIND:
        b,sha=data.load(s)
        if sha!=lab.read("protocol.json")["test"][s]:
            raise ValueError("快照有变化")
        l,u=bounds(b,True)
        panel[s]=b[l:u]
    cache={}
    out=[]
    ledgers=[]
    for x in result["rows"]:
        i=x["idea"] if isinstance(x["idea"],dict) else {}
        r=i.get("rule",{})
        item=dict(id=x["id"],arm=x["arm"],step=x["step"],title=i.get("title"),parent=i.get("parent"),
                  change=i.get("change"),rule=r,delta=x["delta"],valid=x["valid"],passed=x["passed"],
                  dev_fail=x["dev"]["fail"],test_fail=x["test"]["fail"],prediction=i.get("prediction"),
                  rival=i.get("rival"),falsifier=i.get("falsifier"))
        for stage in ("dev","test"):
            for k,v in (x[stage]["metrics"] or {}).items():
                item[stage+"_"+k]=v
            for s,d in x[stage]["details"].items():
                ledgers.extend(dict(id=x["id"],stage=stage,symbol=s,**t) for t in d["ledger"])
        if x["test"]["metrics"]:
            key=digest(r)
            if key not in cache:
                cache[key]=matched(x,panel)
            item.update(cache[key])
        out.append(item)
    table(lab.ROOT/"trials.csv",out)
    table(lab.ROOT/"ledger.csv",ledgers)
    agg=[]
    for a in "ABC":
        for name,steps in (("all",(1,2,3)),("1",(1,)),("2",(2,)),("3",(3,)),("2+3",(2,3))):
            rows=[x for x in out if x["arm"]==a and x["step"] in steps and "test_net" in x]
            eligible=[x for x in rows if x["min_permutations"]>=100]
            def mid(k,group):
                return round(median(x[k] for x in group),8) if group else None
            agg.append(dict(arm=a,rounds=name,count=len(rows),positive=sum(x["test_net"]>0 for x in rows),
                            beat=sum(x["test_edge"]>0 for x in rows),passed=sum(x["passed"] for x in rows),
                            median_net=mid("test_net",rows),benchmark=mid("test_benchmark",rows),
                            median_exposure=mid("exposure",rows),matched_n=len(eligible),
                            median_edge_random=mid("edge_random",eligible)))
    table(lab.ROOT/"groups.csv",agg)
    for item in agg:
        print(*item.values())


if __name__=="__main__":
    import argparse
    import json
    parser=argparse.ArgumentParser()
    parser.add_argument("--h01",action="store_true",help="offline crypto control only")
    if parser.parse_args().h01:
        report=h01({s:data.load(s)[0] for s in ("BTCUSDT","ETHUSDT")})
        print(json.dumps(report,ensure_ascii=False,indent=2))
    else:
        lab.execute(True)
        diagnostics(lab.read("result.json"))
