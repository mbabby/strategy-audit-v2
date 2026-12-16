"""Replay local data rejections. Only exact article matches can enter this cohort."""
import argparse
import json
import re
from pathlib import Path
import audit
import discovery
import library
import market

INPUTS = audit.RUNS/"inputs"


def recover(root):
    """Recover old discovery-only rejections. Never assign mixed failures by guesswork."""
    INPUTS.mkdir(parents=True,exist_ok=True)
    for log in sorted((root/"discovery").glob("batch-*.json")):
        for row in json.loads(log.read_text())["rows"]:
            key = row.get("run","")
            hashes = row.get("data_skips")
            if (not hashes and row.get("phase")!="data") or not re.fullmatch(library.KEY,key):
                continue
            path = INPUTS/(key+".json")
            if path.exists():
                continue
            if hashes:
                old = dict(fingerprint=row["fingerprint"])
            else:
                old = json.loads((root/key/"skip.json").read_text())
            if not hashes and (not old["reasons"] or any(i["phase"]!="data" for i in old["reasons"])):
                print(key,"混合跳过原因，需原始规则")
                continue
            try:
                url,text = audit.read_article(row["url"])
                if market.sha(text.encode())!=row["fingerprint"] or old["fingerprint"]!=row["fingerprint"]:
                    raise ValueError("原文指纹变化")
                plan = audit.extract(text)
                if hashes:
                    plan["rules"] = [r for r in plan["rules"] if discovery.rule_digest(r) in hashes]
                    if sorted(map(discovery.rule_digest,plan["rules"]))!=sorted(hashes):
                        raise ValueError("重提规则与原指纹不符")
                    row = dict(row,rules=len(hashes),version="V7")
                audit.dump(path,dict(source=url,article=text,original=row,plan=plan,version=row.get("version","V6")))
            except Exception as exc:
                print(key,"未恢复",type(exc).__name__,str(exc)[:80])


def replay(data):
    old, article = data["original"],data["article"]
    if market.sha(article.encode())!=old["fingerprint"]:
        raise ValueError("原文指纹变化")
    plan = audit.validated_candidates(data["plan"],article)
    if not plan["rules"] or len(plan["rules"])!=old["rules"]:
        raise ValueError("无法核对候选总数")
    version = data.get("version","V6")
    if old.get("data_skips") and sorted(map(discovery.rule_digest,plan["rules"]))!=sorted(old["data_skips"]):
        raise ValueError("规则指纹变化")
    parser = {"V4":"原规则归档","V7":"同文同规则指纹"}.get(version,"同文重新提取")
    folder = audit.publish(article,data["source"],plan,version+" · "+parser)
    outcome = audit.outcome(folder)
    passed = {}
    if outcome["kept"]:
        passed = {v["evidence"]["number"]:v for v in library.records(folder)}
        results = json.loads((folder/"results.json").read_text())
    else:
        results = [dict(phase=e["phase"],error=e["reason"]) for e in outcome["reasons"]]
    rows = []
    for n, (rule, res) in enumerate(zip(plan["rules"],results),1):
        row = dict(version=version,old=old["run"],run=folder.name,source=data["source"],
                   fingerprint=old["fingerprint"],parser=parser,name=rule["name"],symbol=rule["symbol"],
                   claim=rule["claim_pct"],closed=rule["claim_trades"],phase=res.get("phase","accepted"),
                   reason=res.get("error",""),report=bool(passed))
        if n in passed:
            item=passed[n]
            row.update(identity=item["id"],total=item["original"]["total"],trades=item["original"]["trades"],
                       test=item["test"]["total"],test_trades=item["test"]["trades"],pool=item["pool"])
        elif "results" in res:
            raise ValueError("入库复核未通过")
        rows.append(row)
    return rows


def run():
    rows = []
    path = audit.RUNS/"replay.json"
    existing = json.loads(path.read_text()) if path.exists() else []
    for file in sorted(INPUTS.glob("*.json")):
        if not re.fullmatch(library.KEY,file.stem):
            continue
        try:
            data = json.loads(file.read_text())
            if data["original"]["run"]!=file.stem:
                raise ValueError("归档编号不符")
            digest = market.sha(file.read_bytes()+b"".join((market.BASE/f).read_bytes() for f in audit.CODE+["validation.py","library.py","replay.py"]))
            cached = [r for r in existing if r.get("cache")==digest]
            if cached and all((audit.RUNS/r["run"]).is_dir() for r in cached):
                # Successful records must still verify. Retry unresolved data after a rebuild.
                if cached[0]["report"]:
                    library.records(audit.RUNS/cached[0]["run"])
                if not any(r["phase"]=="data" for r in cached):
                    rows.extend(cached)
                    continue
            new = replay(data)
            rows.extend(dict(r,cache=digest) for r in new)
            print(file.stem,[(r["phase"],r.get("pool"),r.get("reason")) for r in new])
        except Exception as exc:
            rows.append(dict(old=file.stem,phase="error",reason=str(exc)[:120]))
    if not rows:
        raise ValueError("未找到可回放的归档")
    market.atomic_save(path,json.dumps(rows,ensure_ascii=False,indent=2,allow_nan=False).encode())
    return rows


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--from-runs",type=Path)
    args = parser.parse_args()
    if args.from_runs:
        recover(args.from_runs)
    results = run()
    print(len(results),"条记录", len({r["identity"] for r in results if "identity" in r}),"条不同规则通过")
    if any(r["phase"]=="error" for r in results):
        raise SystemExit(1)
