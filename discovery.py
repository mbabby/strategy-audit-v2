"""Bounded automatic discovery. External projects are treated strictly as text."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
import fcntl
import json
import uuid

import audit
import library
import sources
from market import sha


def now():
    return datetime.now(timezone.utc).isoformat()


def directory():
    return audit.RUNS / "discovery"


def history():
    for path in sorted(directory().glob("batch-*.json"), reverse=True):
        try:
            result = json.loads(path.read_text())
            if isinstance(result, dict) and isinstance(result.get("rows"), list):
                yield result
        except (OSError, ValueError):
            continue


def latest():
    return next(history(), {})


def overview(batches):
    """Most recent disposition per address. A deferred article is counted just once."""
    current = {}
    for batch in batches:
        for row in batch["rows"]:
            current.setdefault(row["url"].rstrip("/"), row)
    rows = list(current.values())
    return dict(rows=rows, summary=summary(rows), selected=len(rows), id="all",
                stage="done", issues=[], total=len(batches))


def previous(universe="crypto"):
    excluded, fingerprints, retry, deferred = set(), set(), [], []
    prior = directory() / "prior.json"
    if prior.exists():
        excluded.update(url.rstrip("/") for url in json.loads(prior.read_text()))
    for path in audit.RUNS.glob("*/*.json"):
        if path.name not in ("manifest.json", "skip.json"):
            continue
        try:
            meta = json.loads(path.read_text())
            if path.name == "manifest.json":
                excluded.add(meta["source"].rstrip("/"))
                fingerprints.add(meta["files"]["article.txt"])
            else:
                fingerprints.add(meta["fingerprint"])
        except (ValueError, KeyError, TypeError, OSError):
            continue
    for batch in history():
        for row in batch["rows"]:
            url = row["url"]
            if row["status"] in ("skip", "accepted", "duplicate"):
                excluded.add(url.rstrip("/"))
                if row["status"] != "duplicate" and row.get("fingerprint"):
                    fingerprints.add(row["fingerprint"])
            elif batch.get("universe","crypto") != universe:
                continue
            elif row["status"] in ("queued", "extracting", "deferred"):
                deferred.append(url)
            else:
                retry.append(url)
    return excluded, fingerprints, deferred, retry


def shortlist(links, limit, excluded, deferred, retry):
    attempted = {s.rstrip("/") for s in retry}
    fresh = [u for u in links if u.rstrip("/") not in attempted]
    selected = []
    seen = set(excluded)
    for url in deferred + fresh + retry:
        if url.rstrip("/") not in seen:
            selected.append(url)
            seen.add(url.rstrip("/"))
            if len(selected) == limit:
                break
    return selected


def fetch(url, universe="crypto"):
    try:
        source, article = audit.read_article(url)
        missing, priority = sources.evidence(article, universe)
        gap = None if missing else sources.coverage_gap(article)
        if gap:
            return dict(url=url, source=source, fingerprint=sha(article.encode()), status="skip",
                        phase="data", reason=gap), None
        return dict(url=url, source=source, fingerprint=sha(article.encode()), missing=missing,
                    priority=priority, status="queued"), article
    except Exception as exc:
        return dict(url=url, status="error", phase="fetch",
                    reason=str(exc)[:120] if isinstance(exc, ValueError) else type(exc).__name__), None


def rule_digest(rule):
    # Keep the executable specification and author targets identifiable without storing quotes.
    fields = {k:v for k,v in rule.items() if k not in ("name","evidence","proof","claim_evidence","assumptions")}
    return sha(json.dumps(fields,sort_keys=True,separators=(",",":")).encode())


def process(row, article, universe="crypto"):
    try:
        plan = audit.extract(article)
        row["rules"] = len(plan["rules"])
        venues = {"us":{"us"}, "cn":{"cn"}}.get(universe, {"spot","perp"})
        if plan["rules"]:
            plan["rules"] = [r for r in plan["rules"] if r.get("market") in venues
                             and (universe!="daily" or r.get("interval")=="1d")]
            if not plan["rules"]:
                row.update(status="skip",phase="market",reason="规则与选定市场或周期不一致")
                return
        folder = audit.publish(article, row["source"], plan, audit.MODEL)
        outcome = audit.outcome(folder)
        row["run"] = folder.name
        row["kept"] = outcome["kept"]
        results = (json.loads((folder/"results.json").read_text()) if outcome["kept"]
                   else outcome["reasons"])
        row["data_skips"] = [rule_digest(rule) for rule,res in zip(plan["rules"],results)
                             if res.get("phase")=="data"]
        if not outcome["kept"]:
            issue = outcome["reasons"][0]
            row.update(status="skip", phase=issue["phase"], reason=issue["reason"][:200])
        else:
            entries = library.records(folder)
            if not entries:
                raise ValueError("未通过入库复核")
            row.update(status="accepted", ids=[e["id"] for e in entries],
                       quality=[e["id"] for e in entries if e["pool"] == "quality"])
    except Exception as exc:
        row.update(status="error", phase="research", reason=type(exc).__name__)


def summary(rows):
    counts = Counter(r["status"] for r in rows)
    accepted = [r for r in rows if r["status"] == "accepted"]
    return dict(counts=dict(counts), fetched=sum("fingerprint" in r for r in rows),
                extracted=sum("rules" in r for r in rows), rules=sum(r.get("rules", 0) for r in rows),
                accepted=len({key for r in accepted for key in r["ids"]}),
                quality=len({key for r in accepted for key in r["quality"]}),
                phases=dict(Counter(r["phase"] for r in rows if r["status"] == "skip")))


def active():
    try:
        with (directory() / "discovery.lock").open("r") as lock:
            fcntl.flock(lock, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except FileNotFoundError:
        return False
    except BlockingIOError:
        return True
    return False


def validate_limits(limit, models, page, universe="crypto"):
    if universe not in sources.UNIVERSES:
        raise ValueError("市场无效")
    for value, low, high in [(limit, 1, 200), (models, 0, 30), (page, 1, 20)]:
        if type(value) is not int or not low <= value <= high:
            raise ValueError("批次参数越界")


def run(limit=30, models=5, page=1, universe="crypto", *, on_update=None):
    validate_limits(limit, models, page, universe)
    base = directory()
    base.mkdir(exist_ok=True, parents=True)
    with (base / "discovery.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError("已有自动发现任务运行中") from exc
        return _scan(base, limit, models, page, universe, on_update)


def _scan(base, limit, models, page, universe, on_update):
    started = now()
    key = "batch-" + started.replace(":", "-") + "-" + uuid.uuid4().hex[:8]
    rows = []
    batch = dict(id=key, started=started, universe=universe, requested=limit, models=models, page=page,
                 rows=rows, issues=[], found=0, selected=0)

    def save(stage):
        batch.update(stage=stage, updated=now(), summary=summary(rows))
        tmp = base / (key + ".tmp")
        audit.dump(tmp, batch)
        tmp.replace(base / (key + ".json"))
        if on_update:
            on_update(batch)

    save("index")
    try:
        excluded, fingerprints, deferred, retry = previous(universe)
        links, batch["issues"] = sources.catalog(page, universe)
        targets = shortlist(links, limit, excluded, deferred, retry)
        batch.update(found=len(links), selected=len(targets),
                     known=sum(u.rstrip("/") in excluded for u in links))
        save("reading")
        queue = []
        with ThreadPoolExecutor(max_workers=4) as pool:
            for row, article in pool.map(lambda url: fetch(url, universe), targets):
                rows.append(row)
                if article is not None:
                    fingerprint = row["fingerprint"]
                    if fingerprint in fingerprints:
                        row.update(status="duplicate", reason="正文指纹重复")
                    elif row["missing"]:
                        row.update(status="skip", phase="prefilter", reason="缺少 " + "、".join(row["missing"]))
                    else:
                        queue.append((row, article))
                    fingerprints.add(fingerprint)
                save("reading")
        queue.sort(key=lambda pair: -pair[0]["priority"])
        for row, _ in queue[models:]:
            row.update(status="deferred", reason="已达本批模型调用上限")
        save("research")
        # Only the coordinator writes shared state. Workers get private rows.
        with ThreadPoolExecutor(max_workers=2) as pool:
            for offset in range(0, min(models, len(queue)), 2):
                pending = {}
                for row, article in queue[offset:min(offset+2,models)]:
                    row.update(status="extracting")
                    copy = dict(row)
                    pending[pool.submit(process, copy, article, universe)] = (row, copy)
                save("research")
                for task in as_completed(pending):
                    task.result()
                    row, copy = pending[task]
                    row.update(copy)
                    save("research")
        save("done" if targets or links else "failed")
    except Exception:
        save("failed")
        raise
    return batch


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="自动发现并复核公开策略")
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument("--models", type=int, default=5)
    parser.add_argument("--page", type=int, default=1)
    parser.add_argument("--universe", choices=sources.UNIVERSES, default="crypto")
    args = parser.parse_args()
    def progress(b):
        if b["stage"] != "reading" or len(b["rows"]) % 10 == 0:
            print(b["stage"], len(b["rows"]), "/", b["selected"], b["summary"]["counts"], flush=True)
    result = run(args.limit, args.models, args.page, args.universe, on_update=progress)
    print(json.dumps(result["summary"], ensure_ascii=False))
    print(directory() / (result["id"] + ".json"))
    if result["stage"] == "failed" or result["summary"]["counts"].get("error"):
        raise SystemExit(1)
