"""A persistent, development-only journal. All three experiments seal before one reveal."""
from concurrent.futures import ThreadPoolExecutor
import fcntl
import json
from pathlib import Path
import time

import lab
import lab_rules as rules
import market
from transport import digest
from . import feeds
from .evaluate import PLAN, evaluate, panel

ROOT=market.BASE/"runs"/"v10"
MEMORY=market.BASE/"runs"/"learning"
CORE=("market.py","engine.py","lab_rules.py","extract.py","transport.py")
MODULES=("study.py","evaluate.py","feeds.py")
GOAL=("除净收益和持有外，要求在相同年份、120日均线上下、20日年化波动率5个百分点分箱内，"
      "按12%风险预算缩放后战胜等资金日的无费对照，延迟一天及双倍费用下仍有优势。每处至少5笔平仓。"
      "只使用本次输入的探索证据。若有跨批记录，前两项尽量引用早期批次，后两项引用本批。"
      "只能从failures中选parent。净收益、edge、lag_edge、stress_edge以小数表示，edge为年化匹配差。")


def read(path):
    return json.loads(path.read_bytes())


def pin(path,value,locked):
    if path.exists() or locked:
        if read(path)!=value:
            raise ValueError("档案与复算不一致 "+path.name)
    else:
        feeds.write(path,value)


def legacy():
    if not (lab.ROOT/"checksum.json").exists():
        return []
    # Reconstruct records from development rounds. Never include holdout fields.
    records=[]
    for step in range(1,4):
        for x in lab.read(f"round{step}.json"):
            if x["arm"]=="C" and x["valid"] and x["dev"]["fail"]:
                records.append(lab.failure(x))
    if records!=lab.read("memory3.json"):
        raise ValueError("V9 记忆与原始轮次不一致")
    return [dict(id="V9-"+x["id"],batch="V9",rule=x["rule"],fail=x["fail"],
                 net=round(x["metrics"]["net"],5) if x["metrics"] else None) for x in records]


def memory(rows):
    items=[]
    for x in rows:
        if x["arm"]!="C" or not x["valid"] or not x["dev"]["fail"]:
            continue
        m=x["dev"]["metrics"]
        metrics={k:round(m[k],5) for k in ("net","edge","lag_edge","stress_edge","exposure","min_closed")} if m else {}
        items.append(dict(id=x["id"],batch=x["batch"],rule=x["idea"]["rule"],
                          fail=x["dev"]["fail"],**metrics))
    return items


def context(v,arm,step,rows,journal):
    prev=[x["idea"]["rule"] for x in rows if x["valid"] and x["arm"]==arm]
    result=dict(batch=v,markets=PLAN["dev"][v],start=PLAN["start"],end="2024-12-31",
                round=step,previous=prev,objective=GOAL)
    if arm=="C" and step>1:
        # Four records per earlier batch, prefer distinct combinations and recent failures.
        selected=[]
        for batch in dict.fromkeys(item["batch"] for item in journal):
            seen=set()
            for old in reversed(journal):
                kind=rules.family(old["rule"])
                if old["batch"]==batch and kind not in seen:
                    selected.append(old)
                    seen.add(kind)
                    if len(seen)==4:
                        break
        result["failures"]=selected+memory(rows)
    return result


def request(name,ctx,locked):
    path=ROOT/(name+".json")
    if not locked and not path.exists():
        t=time.monotonic()
        answer=rules.propose(ctx)
        feeds.write(path,dict(context=ctx,answer=answer,seconds=round(time.monotonic()-t,2)))
    saved=read(path)
    if saved["context"]!=ctx:
        raise ValueError("模型输入漂移")
    batch=saved["answer"]["ideas"]
    if not isinstance(batch,list) or len(batch)!=PLAN["slots"]:
        raise ValueError("提案数量异常，停止本批")
    return saved


def prepare(v,journal,locked):
    dev=panel(PLAN["dev"][v],False)
    rows=[]
    calls={}
    for step in range(1,4):
        inputs={a:context(v,a,step,rows,journal) for a in "BC"}
        if step==1 and inputs["B"]!=inputs["C"]:
            raise ValueError("起点不同")
        with ThreadPoolExecutor(2) as pool:
            tasks={a:pool.submit(request,f"{v}-{step}-{a}",inputs[a],locked)
                   for a in ("B" if step==1 else "BC")}
            results={a:t.result() for a,t in tasks.items()}
        calls.update({f"{v}-{step}-{a}":x for a,x in results.items()})
        if step==1:
            results["C"]=results["B"]
        for arm in PLAN["arms"]:
            batch=rules.grid(step) if arm=="A" else results[arm]["answer"]["ideas"]
            prev=[x["idea"]["rule"] for x in rows if x["arm"]==arm and x["valid"]]
            feedback=inputs.get(arm,{}).get("failures",[])
            for j,idea in enumerate(batch,1):
                row=dict(id=f"{v}-{arm}{step}{j}",arm=arm,batch=v,step=step,idea=idea,
                         valid=False,external=False,delta={})
                rows.append(row)
                try:
                    delta=rules.validate(idea,prev,feedback)
                except ValueError as exc:
                    row["dev"]=dict(metrics=None,fail=[str(exc)],assets={})
                    continue
                prev.append(idea["rule"])
                external=any(f["id"]==idea["parent"] and f["batch"]!=v for f in feedback)
                row.update(valid=True,delta=delta,external=external,dev=evaluate(idea["rule"],dev,False))
        pin(ROOT/f"{v}-{step}.json",rows[-12:],locked)
        print(v,step,len(rows),"slots",sum(x["external"] for x in rows),"cross-batch",flush=True)
    return rows,calls


def execute(mode):
    verify=mode=="verify"
    locked=mode in ("verify","recover")
    opened=ROOT/"opened.json"
    if mode=="run" and opened.exists():
        raise ValueError("窗口已打开，只允许离线复核")
    if mode=="recover" and (not opened.exists() or (ROOT/"checksum.json").exists()):
        raise ValueError("无待恢复的验证")
    code={f:market.sha((market.BASE/f).read_bytes()) for f in CORE}
    code.update({f:market.sha(Path(__file__).with_name(f).read_bytes()) for f in MODULES})
    protocol=dict(plan=PLAN,code=code,panel=digest(feeds.manifest()),seed=digest(legacy()))
    pin(ROOT/"protocol.json",protocol,locked)
    pin(MEMORY/"v9.json",legacy(),locked)
    journal=read(MEMORY/"v9.json")
    rows=[]
    calls={}
    for v in PLAN["batches"]:
        batch,saved=prepare(v,journal,locked)
        rows.extend(batch)
        calls.update(saved)
        path=MEMORY/(v+".json")
        pin(path,dict(previous=digest(journal),failures=memory(batch)),locked)
        record=read(path)
        journal=journal+record["failures"]
    if len(rows)!=PLAN["attempts"]:
        raise ValueError("预算不匹配")
    seal=digest([protocol,journal,rows,calls])
    pin(opened,dict(seal=seal),locked)
    print("sealed",seal,flush=True)
    test=panel([s for group in PLAN["test"].values() for s in group],True)
    cache={}
    for x in rows:
        if x["valid"]:
            r=x["idea"]["rule"]
            key=digest(r)
            if key not in cache:
                cache[key]=evaluate(r,test,True)
            x["test"]=cache[key]
        else:
            x["test"]=dict(metrics=None,fail=["提案无效，名额已使用"],assets={})
        x["passed"]=not x["dev"]["fail"] and not x["test"]["fail"]
    value=dict(rows=rows,seal=seal,seconds={k:v["seconds"] for k,v in calls.items()},
               unique=len(cache),memory=len(journal),plan=PLAN)
    pin(ROOT/"result.json",value,verify)
    pin(ROOT/"checksum.json",dict(sha=digest(value)),verify)
    print(mode,len(cache),"unique",len(journal),"memories",sum(x["passed"] for x in rows),
          "passed",digest(value),flush=True)


def main(mode):
    if mode not in ("run","verify","recover"):
        raise ValueError("未知操作")
    ROOT.mkdir(parents=True,exist_ok=True)
    with (ROOT/"lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        execute(mode)
