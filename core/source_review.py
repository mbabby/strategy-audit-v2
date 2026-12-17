"""Two disjoint checks: author's claims in the original engine and evidence for signal transfer."""
import json
import re

import audit
import library
import market
import sources
import research_sources as origin
import signal_evidence as signal


def fingerprint(doc):
    return market.sha(json.dumps(doc,ensure_ascii=False,sort_keys=True).encode())


def primary(doc):
    return "\n".join(b["text"] for b in doc["blocks"] if b["category"] in ("page","code"))


def priority(doc):
    marks=origin.evidence(doc)
    body=primary(doc)
    # Prefer a tested baseline over mere mentions, parameter lists or marketing.
    test=re.search(r"rolling\(|\.ewm\(|golden cross|buy signal|trading rules|cross(?:over|es)|金叉|上穿|双均线",body,re.I)
    trades=any(b["category"]=="table" and re.search("entry|exit|买入|卖出|open_time",b["text"][:300],re.I) for b in doc["blocks"])
    return 3*trades+len(marks)+3*bool(test)+2*bool(re.search(r"shift\(1\)|t\+1|next open|next day|次日",body,re.I))


def strict(doc):
    body=origin.article(doc)
    venues=[v for v in ("us","cn","crypto") if not sources.evidence(body,v)[0]]
    if not venues:
        return dict(status="skip",reason="原市场、区间、收益与笔数未同时满足核对条件",called=False)
    plan=audit.extract(body)
    # The operative entry and exit must be anchored to source code or paper text.
    anchors=[b["text"] for b in doc["blocks"] if b["category"] in ("code","page")]
    valid=[]
    for r in plan["rules"]:
        if all(any(q in text for text in anchors for q in r["proof"][side]) for side in ("entry","exit")):
            valid.append(r)
    if not valid:
        return dict(status="skip",reason=next(iter(plan["issues"]),"无代码或论文正文支持的进出规则")[:180],called=True)
    plan["rules"]=valid
    folder=audit.publish(body,doc["url"],plan,audit.MODEL)
    result=audit.outcome(folder)
    if not result["kept"]:
        return dict(status="skip",reason=result["reasons"][0]["reason"],run=folder.name,called=True)
    items=library.records(folder)
    if not items:
        raise ValueError("报告校验失败")
    return dict(status="accepted",ids=[i["id"] for i in items],run=folder.name,called=True,
                quality=[i["id"] for i in items if i["pool"]=="quality"])


def review(doc):
    row=dict(fingerprint=fingerprint(doc))
    if signal.SECRET.search(origin.article(doc)):
        row.update(status="skip",reason="疑似敏感信息，未调用模型",strict=dict(status="skip",called=False))
        return row
    try:
        row["strict"]=strict(doc)
    except Exception as exc:
        row["strict"]=dict(status="error",reason=type(exc).__name__,called=True)
    try:
        decision=signal.read_model(doc)
        row["decision"]=decision
        row["spec"]=signal.verify(doc,decision)
        row.update(status="verified",reason=decision["scope"][:220])
    except ValueError as exc:
        row.update(status="skip",reason=str(exc)[:200])
    except Exception as exc:
        row.update(status="error",reason=str(exc)[:80] if isinstance(exc,RuntimeError) else type(exc).__name__)
    return row


def eligible(doc):
    return {"信号","买卖","参数"}<=set(origin.evidence(doc))


def shortlist(base,rows,limit):
    candidates=[]
    seen=set()
    for row in rows:
        if "doc" not in row:
            continue
        doc=load_doc(base,row)
        row.update(priority=priority(doc),url=doc["url"],revision=doc["revision"])
        if not eligible(doc):
            row.update(status="skip",reason="正文未同时识别信号、参数和买卖证据")
            continue
        key=market.sha(primary(doc).encode())
        if key in seen:
            row.update(status="duplicate",reason="正文或源码重复")
            continue
        seen.add(key)
        candidates.append(row)
    candidates.sort(key=lambda r:-r["priority"])
    for row in candidates[limit:]:
        row.update(status="deferred",reason="超出本批审阅预算")
    return candidates[:limit]


def load_doc(base,row):
    digest=row["doc"]
    if not re.fullmatch("[a-f0-9]{64}",digest):
        raise ValueError("无效文档指纹")
    doc=json.loads((base/(digest+".json")).read_text())
    if doc["sha256"]!=digest or doc["key"]!=row["key"]:
        raise ValueError("来源不一致")
    return doc


def inspect(base,row):
    doc=load_doc(base,row)
    path=base/(row["doc"]+".review.json")
    if path.exists():
        result=json.loads(path.read_text())
        if fingerprint(doc)!=result["fingerprint"]:
            raise ValueError("来源发生变化，停止复用")
        if result["status"]!="error" and result["strict"]["status"]!="error":
            return result
    result=review(doc)
    audit.dump(path,result)
    return result
