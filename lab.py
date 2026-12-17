"""One protocol, one reveal. Replay uses archived model replies, never a new sample."""
import argparse
import fcntl
import json
import time
from statistics import median

import lab_data as data
import lab_eval as audit
import lab_rules as rules
import market
from transport import digest

ROOT=market.BASE/"runs"/"lab"
PLAN=audit.PLAN
FILES=("lab.py","lab_data.py","lab_eval.py","lab_rules.py","engine.py","market.py","transport.py","extract.py")


def read(name):
    return json.loads((ROOT/name).read_bytes())


def save(name,value):
    market.atomic_save(ROOT/name,json.dumps(value,sort_keys=True,ensure_ascii=False,
                                            allow_nan=False,indent=2).encode())


def freeze(name,value,verify):
    if verify or (ROOT/name).exists():
        if read(name)!=value:
            raise ValueError("冻结记录有变动 "+name)
    else:
        save(name,value)


def context(rows,arm,step):
    prior=[x for x in rows if x["arm"]==arm and x["valid"]]
    obj=dict(markets=PLAN["dev"],start=PLAN["start"],end="2024-12-31",round=step,
             previous=[x["idea"]["rule"] for x in prior])
    if arm=="C" and step>1:
        obj["failures"]=[failure(x) for x in prior if x["dev"]["fail"]]
    return obj


def failure(x):
    return dict(id=x["id"],rule=x["idea"]["rule"],prediction=x["idea"]["prediction"],
                fail=x["dev"]["fail"],metrics=x["dev"]["metrics"])


def proposals(arm,step,ctx,verify):
    if arm=="A":
        return rules.grid(step)
    name=("paired" if step==1 else arm)+str(step)+".json"
    request=dict(context=ctx,model=rules.MODEL,prompt=digest(rules.PROMPT),schema=digest(rules.SCHEMA))
    if not verify and not (ROOT/name).exists():
        start=time.monotonic()
        answer=rules.propose(ctx)
        save(name,dict(request=request,answer=answer,seconds=round(time.monotonic()-start,2)))
    item=read(name)
    if request!=item["request"]:
        raise ValueError("模型输入与记录不符")
    ideas=item["answer"]["ideas"]
    if type(ideas)!=list or len(ideas)!=PLAN["slots"]:
        raise ValueError("模型返回数量不合规，批次中止")
    return ideas


def experiment(panel,verify):
    rows=[]
    for step in range(1,PLAN["rounds"]+1):
        for arm in PLAN["arms"]:
            ctx=context(rows,arm,step)
            prior=list(ctx["previous"])
            past={rules.family(x["idea"]["rule"]) for x in rows
                  if x["arm"]==arm and x["valid"] and x["dev"]["fail"]}
            batch=proposals(arm,step,ctx,verify)
            for j,idea in enumerate(batch,1):
                x=dict(id=arm+str(step)+str(j),arm=arm,step=step,idea=idea,hash=digest(idea),
                       valid=False,retry=False,delta={})
                rows.append(x)
                try:
                    delta=rules.validate(idea,prior,ctx.get("failures",[]))
                except ValueError as exc:
                    x["dev"]=dict(metrics=None,fail=[str(exc)],details={})
                    continue
                rule=idea["rule"]
                prior.append(rule)
                x.update(valid=True,delta=delta,retry=rules.family(rule) in past,
                         dev=audit.evaluate(rule,panel,False))
            print(arm,step,len(rows),"slots",flush=True)
        freeze(f"round{step}.json",rows[-12:],verify)
        freeze(f"memory{step}.json",[failure(x) for x in rows if x["arm"]=="C" and
                                     x["valid"] and x["dev"]["fail"]],verify)
    return rows


def summarize(rows):
    out={}
    for arm in PLAN["arms"]:
        group=[x for x in rows if x["arm"]==arm]
        ok=[x for x in group if x["valid"]]
        tested=[x for x in group if x["test"]["metrics"]]
        stats=[x["test"]["metrics"] for x in tested]
        out[arm]=dict(slots=len(group),tested=len(tested),families=len({rules.family(x["idea"]["rule"]) for x in ok}),
                      retries=sum(x["retry"] for x in ok),changes=sum(bool(x["delta"]) for x in ok),
                      dev_pass=sum(not x["dev"]["fail"] for x in group),
                      positive=sum(m["net"]>0 for m in stats),beat=sum(m["edge"]>0 for m in stats),
                      robust=sum(not audit.reasons(m) for m in stats),
                      median=median(m["net"] for m in stats) if stats else None,
                      passed=sum(x["passed"] for x in group))
    return out


def execute(verify,recover=False):
    if not verify and not recover and (ROOT/"opened.json").exists():
        raise ValueError("此窗口已揭晓，禁止再生成，请使用 verify")
    dev={s:data.load(s) for s in data.DEV}
    panel={s:[x for x in b if x.time[:10]<PLAN["split"]] for s,(b,_) in dev.items()}
    manifest=dict(plan=PLAN,code={f:market.sha((market.BASE/f).read_bytes()) for f in FILES},
                  dev={s:h for s,(_,h) in dev.items()},test=json.loads((data.BASE/"panel.json").read_text()))
    freeze("protocol.json",manifest,verify)
    rows=experiment(panel,verify or recover)
    calls={n:read(n+".json") for n in ("paired1","B2","C2","B3","C3")}
    sealed=digest([manifest,rows,calls])
    freeze("opened.json",dict(seal=sealed),verify)
    print("Sealed",sealed,flush=True)
    test={}
    for s in data.BLIND:
        bars,h=data.load(s)
        if h!=manifest["test"][s]:
            raise ValueError("行情与登记不符")
        test[s]=bars
    for x in rows:
        if x["valid"]:
            x["test"]=audit.evaluate(x["idea"]["rule"],test,True)
        else:
            x["test"]=dict(metrics=None,fail=["无效提案，占用名额"],details={})
        x["passed"]=not x["dev"]["fail"] and not x["test"]["fail"]
    h01=audit.h01({s:b for s,(b,_) in dev.items()})
    result=dict(seal=sealed,plan=PLAN,summary=summarize(rows),rows=rows,h01=h01,
                seconds={n:v["seconds"] for n,v in calls.items()})
    freeze("result.json",result,verify)
    freeze("checksum.json",dict(sha256=digest(result)),verify)
    print(json.dumps(result["summary"],ensure_ascii=False,indent=2),flush=True)
    print("H01",h01["verdict"],h01["edge_log"],"verified" if verify else "finished",digest(result))


def view():
    if not (ROOT/"checksum.json").exists():
        return dict(ready=False,opened=(ROOT/"opened.json").exists(),
                    rounds=sum((ROOT/f"round{i}.json").exists() for i in range(1,4)))
    result=read("result.json")
    if digest(result)!=read("checksum.json")["sha256"]:
        raise ValueError("结果哈希不符，请复核")
    for x in result["rows"]:
        for stage in ("dev","test"):
            for r in x[stage]["details"].values():
                r.pop("ledger")
    return dict(ready=True,**result)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["run","verify","recover"])
    args=parser.parse_args()
    ROOT.mkdir(parents=True,exist_ok=True)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if args.action=="recover":
            if not (ROOT/"opened.json").exists() or (ROOT/"checksum.json").exists():
                raise ValueError("没有待恢复的揭晓")
            # Require a complete sealed batch before allowing recovery, with zero model calls.
            for name in ("paired1","B2","C2","B3","C3","protocol","round1","round2","round3",
                         "memory1","memory2","memory3"):
                read(name+".json")
            execute(False,recover=True)
        else:
            execute(args.action=="verify")


if __name__=="__main__":
    main()
