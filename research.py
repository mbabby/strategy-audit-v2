"""Versioned public evidence, strict source audit and separately frozen signal experiments."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
import fcntl
import json
import re
import time
import uuid
from datetime import datetime, timezone

import audit
import discovery
import fill_audit
import market
import research_sources as origin
import signal_evidence as signal
import source_review as review
import transport

ROOT=audit.RUNS/"research"
KEY=re.compile(r"(?:pilot|\d{8}-\d{6}-[a-f0-9]{8})")
CODE=["research.py","research_sources.py","signal_evidence.py","source_review.py",
      "transport.py","fill_audit.py","sources.py","engine.py","market.py","screening.py"]


def folder(key):
    if not KEY.fullmatch(key):
        raise ValueError("批次编号无效")
    return ROOT/key


def save(path,data):
    market.atomic_save(path,json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False).encode())


def read(path):
    return json.loads(path.read_text())


@contextmanager
def lock():
    ROOT.mkdir(parents=True,exist_ok=True)
    # Share the existing discovery budget lock with both CLI and web runs.
    discovery.directory().mkdir(parents=True,exist_ok=True)
    with (discovery.directory()/"discovery.lock").open("a") as f:
        try:
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("已有自动研究任务运行中") from exc
        yield


def prior():
    seen=set()
    path=discovery.directory()/"prior.json"
    if path.exists():
        for url in read(path):
            if url.startswith("https://raw.githubusercontent.com/"):
                seen.add("/".join(url.split("/")[3:5]).lower())
    for p in discovery.history():
        for row in p["rows"]:
            if row["url"].startswith("https://raw.githubusercontent.com/"):
                seen.add("/".join(row["url"].split("/")[3:5]).lower())
    for p in ROOT.glob("*/result.json"):
        for row in read(p)["rows"]:
            if row["status"]!="error":
                seen.add(row["key"].lower())
    return seen


def download(base,kind,page,limit):
    rows,issues=origin.catalog(kind,page,limit,prior())
    save(base/(kind+"-index.json"),rows)
    save(base/(kind+"-issues.json"),issues)
    if not rows:
        raise ValueError("没有新来源或索引不可用")
    def one(item):
        try:
            if kind=="paper":
                time.sleep(3.2)
            doc=origin.acquire(item)
            if signal.SECRET.search(origin.article(doc)):
                return dict(item,status="skip",reason="疑似敏感内容，未保存材料或调用模型")
            save(base/(doc["sha256"]+".json"),doc)
            return dict(item,doc=doc["sha256"],marks=origin.evidence(doc))
        except Exception as exc:
            return dict(item,error=str(exc)[:120] if isinstance(exc,(ValueError,RuntimeError)) else type(exc).__name__)
    rows_out=[]
    with ThreadPoolExecutor(1 if kind=="paper" else 3) as workers:
        for item in workers.map(one,rows):
            rows_out.append(item)
            save(base/(kind+".json"),rows_out)


def freeze(base,limits):
    rows=[]
    for kind,limit in limits.items():
        inputs=read(base/(kind+".json"))
        selected=review.shortlist(base,inputs,limit)
        for row in inputs:
            if "doc" in row:
                row["fingerprint"]=review.fingerprint(review.load_doc(base,row))
            if "error" in row:
                row.update(status="error",reason=row["error"])
            if row in selected:
                row["status"]="selected"
        rows.extend(inputs)
    save(base/"design.json",dict(rows=rows,protocol=transport.PROTOCOL,limits=limits,
         frozen=datetime.now(timezone.utc).isoformat(),model=audit.MODEL,
         prompt=market.sha(signal.PROMPT.encode())))


def prepare(base):
    design=read(base/"design.json")
    rows=design["rows"]
    cases=[]
    specs={}
    if design["protocol"]!=transport.PROTOCOL:
        raise ValueError("实验协议已变化")
    for row in rows:
        if "doc" not in row:
            continue
        doc=review.load_doc(base,row)
        if review.fingerprint(doc)!=row["fingerprint"]:
            raise ValueError("证据已变化")
        if row["status"]!="selected":
            continue
        report=read(base/(row["doc"]+".review.json"))
        if report["fingerprint"]!=row["fingerprint"]:
            raise ValueError("模型输入不一致")
        row.update(strict=report["strict"],status=report["status"],reason=report["reason"])
        if "decision" not in report:
            continue
        decision=report["decision"]
        try:
            spec=signal.verify(doc,decision)
        except ValueError as exc:
            row.update(status="skip",reason=str(exc)[:200])
            continue
        key=transport.digest(spec)
        specs[key]=spec
        row.update(status="verified",signal=key,label=transport.label(spec),reason=decision["scope"][:220],
                   locators=sorted({r["locator"] for r in decision["references"]}))
        if (base/"sh000300.json").is_file():
            cases.extend(fill_audit.case(doc,base))
    rows.sort(key=lambda r:(-int(r.get("strict",{}).get("status")=="accepted"),
                            -int(r.get("status")=="verified"),-r.get("priority",0)))
    return dict(batch=base.name,rows=rows,specs=specs,protocol=design["protocol"],
                frozen=design["frozen"],cases=cases,experiments=transport.experiments(specs))


def files(base):
    files={p.name:market.sha(p.read_bytes()) for p in sorted(base.glob("*.json"))
           if p.name not in ("seal.json","progress.json")}
    files.update({"code/"+k:market.sha((market.BASE/k).read_bytes()) for k in CODE})
    return files


def seal(base):
    data=prepare(base)
    save(base/"result.json",data)
    save(base/"seal.json",files(base))
    return data


def verify(base):
    if read(base/"seal.json")!=files(base):
        raise ValueError("来源、代码或输出文件指纹不符")
    result=read(base/"result.json")
    if result!=prepare(base):
        raise ValueError("信号或净值重算不一致")
    for row in result["rows"]:
        if row.get("strict",{}).get("status")=="accepted":
            audit.verify(audit.RUNS/row["strict"]["run"])
    return result


def validate(kind,limit,reviews,page):
    if kind not in ("github","paper") or any(type(i)!=int for i in (limit,reviews,page)):
        raise ValueError("来源或参数格式无效")
    if not (1<=limit<=50 and 0<=reviews<=min(20,limit) and 1<=page<=20):
        raise ValueError("批次参数越界")


def run(kind,limit=12,reviews=5,page=1):
    validate(kind,limit,reviews,page)
    with lock():
        key=datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-")+uuid.uuid4().hex[:8]
        base=folder(key)
        base.mkdir()
        def stage(name,**fields):
            save(base/"progress.json",dict(id=key,stage=name,**fields))
        stage("下载原始材料")
        try:
            download(base,kind,page,limit)
            freeze(base,{kind:reviews})
            queue=[r for r in read(base/"design.json")["rows"] if r["status"]=="selected"]
            stage("核对证据",done=0,total=len(queue))
            with ThreadPoolExecutor(2) as pool:
                tasks=[pool.submit(review.inspect,base,r) for r in queue]
                for n,task in enumerate(as_completed(tasks),1):
                    task.result()
                    stage("核对证据",done=n,total=len(queue))
            for r in queue:
                if r["key"]=="xingyang2001/dual-ma-strategy":
                    fill_audit.case(review.load_doc(base,r),base,online=True)
            stage("核算历史表现")
            seal(base)
            result=verify(base)
            stage("完成")
            return result
        except Exception as exc:
            stage("中断",error=str(exc)[:160] if isinstance(exc,ValueError) else type(exc).__name__)
            raise


def summary(data):
    rows=data["rows"]
    trials=data["experiments"]
    return dict(batch=data["batch"],links=len(rows),read=sum("doc" in r for r in rows),
                reviewed=sum("strict" in r for r in rows),signals=sum(r["status"]=="verified" for r in rows),
                unique=len(data["specs"]),strict=sum(r.get("strict",{}).get("status")=="accepted" for r in rows),
                errors=sum(r["status"]=="error" or r.get("strict",{}).get("status")=="error" for r in rows),
                experiments=len(trials),complete=sum("error" not in t for t in trials),
                beat=sum(t.get("edge",0)>0 for t in trials),
                significant=sum(t.get("adjusted",1)<.05 for t in trials))


def dashboard():
    batches=[]
    for p in sorted(ROOT.glob("*/result.json"),key=lambda x:x.stat().st_mtime_ns,reverse=True)[:20]:
        if read(p.parent/"seal.json")!=files(p.parent):
            batches.append(dict(batch=p.parent.name,error="文件或代码已变化，需重新核验"))
            continue
        data=read(p)
        data["summary"]=summary(data)
        for row in data["experiments"]:
            row.pop("trades",None)
        for item in data["cases"]:
            item.pop("recomputed_fills",None)
        batches.append(data)
    latest=max(ROOT.glob("*/progress.json"),key=lambda x:x.stat().st_mtime_ns,default=None)
    return dict(batches=batches,progress=read(latest) if latest else None,active=discovery.active())


if __name__=="__main__":
    p=argparse.ArgumentParser()
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--kind",choices=["github","paper"])
    mode.add_argument("--verify")
    p.add_argument("--limit",type=int,default=12)
    p.add_argument("--reviews",type=int,default=5)
    p.add_argument("--page",type=int,default=1)
    args=p.parse_args()
    data=verify(folder(args.verify)) if args.verify else run(args.kind,args.limit,args.reviews,args.page)
    print(json.dumps(summary(data),ensure_ascii=False))
