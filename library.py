"""Read-only strategy index over verified V4 evidence. No model calls or live data."""
import argparse
import csv
import io
import json
import re
import shutil
import tempfile
import zipfile
from functools import lru_cache
from pathlib import Path

import audit
import validation
import market
from market import BASE, sha

KEY = r"\d{8}-\d{6}-[a-f0-9]{8}"
SIGNALS = ("entry", "exit", "setup")
PARAMETERS = ("hold", "stop_pct", "size", "exit_bars", "rebound_pct", "trailing_pct")


def identity(rule, family=False):
    """Group on the standard test's executable logic, independent of paper and dates."""
    data = {k: rule[k] for k in ("symbol", "market", "interval", "side", "exit_mode", "before_funding")}
    # A single exit condition has identical meaning under ANY and ALL.
    if len(rule["exit"]) <= 1:
        data["exit_mode"]="all"
    if rule["market"]=="cn" and not family:
        data["capital"]=market.capital(rule)
    hours = sorted(set(rule["entry_hours"]))
    data["entry_hours"] = bool(hours) if family else hours
    for key in PARAMETERS:
        data[key] = bool(rule[key]) if family else float(rule[key])
    for key in SIGNALS:
        conditions = []
        for signal in rule[key]:
            values = {k: float(v) if type(v) in (int, float) else v for k, v in signal.items()
                      if not family or k not in ("period", "other", "value")}
            conditions.append(json.dumps(values, sort_keys=True))
        data[key] = sorted(conditions)
    return sha(json.dumps(data, sort_keys=True).encode())


def classify(checks, trades):
    if not trades or checks["points"] is None:
        return "unrated"
    if (trades >= 100 and checks["points"] == 5 and len(checks["items"]) == 5
            and all(i["points"] == 1 for i in checks["items"])):
        return "quality"
    return "watch"


def candidate(row, folder, number, meta):
    rule, test, checks = row["rule"], row["test"], row["robustness"]
    with (folder / f"equity-{number}.csv").open() as stream:
        curve = [[p["utc"], float(p["strategy"]), float(p["benchmark"])] for p in csv.DictReader(stream)]
    evidence = dict(run=folder.name, number=number, created=meta["created"], source=meta["source"],
                    start=test["start"], end=test["end"], difference=row["delta"])
    stress = next(r for r in row["results"]["base"] if r["split"] == "test" and r["bps"] == 20)
    extra = validation.study(folder, number, row)
    pool = classify(checks, test["trades"])
    if pool == "quality" and not extra["passed"]:
        pool = "watch"
    return dict(id=identity(rule), family=identity(rule, True), name=rule["name"], symbol=rule["symbol"],
                market=rule["market"], side=rule["side"], interval=rule["interval"], checks=checks,
                pool=pool, validation=extra, test=test, stress=stress["total"],
                train=row["results"]["base"][2]["total"], sensitivity=row["sensitivity"],
                original=row["results"]["base"][0], claimed=rule["claim_pct"],
                flags=row["flags"], evidence=evidence, curve=curve)


def rank(rows):
    """Use the latest window, then longest coverage, then newest run. Never cherry-pick."""
    unique = {}
    def recency(r):
        e = r["evidence"]
        return (e["end"], -int(e["start"][:10].replace("-", "")), e["created"], e["run"], -e["number"])

    for row in sorted(rows, key=recency, reverse=True):
        record = unique.setdefault(row["id"], dict(row, history=[]))
        record["history"].append(row["evidence"])

    def priority(r):
        n = r["checks"]["points"]
        t = r["test"]
        return ({"quality": 0, "watch": 1, "unrated": 2}[r["pool"]], -n if n is not None else 1, -t["trades"],
                -t["drawdown"], -t["total"], r["id"])

    ordered = sorted(unique.values(), key=priority)
    for i, item in enumerate(ordered, 1):
        item["rank"] = i if item["pool"] != "unrated" else None
    return ordered


def check_bundle(folder, meta):
    """Verify the downloadable package matches local inputs, code and snapshots."""
    members = {"run/" + k: folder / k for k in [*meta["files"], "manifest.json"]}
    members.update({k: BASE / k for k in audit.CODE})
    for symbol in meta["snapshots"]:
        for suffix in (".csv.gz", ".csv.sha256"):
            key = "snapshots/" + symbol + suffix
            members[key] = BASE / key
    with zipfile.ZipFile(folder / "review.zip") as archive:
        names = archive.namelist()
        if len(names) != len(members) + 1 or set(names) != set(members) | {"README.txt"}:
            raise ValueError("复核包目录不一致")
        for name, path in members.items():
            data = archive.read(name)
            if name in audit.CODE:
                if sha(data) != meta["code"][name]:
                    raise ValueError("复核包代码不一致")
            elif data != path.read_bytes():
                raise ValueError("复核包内容不一致")


@lru_cache(maxsize=128)
def verified(folder, stamps):
    meta = json.loads((folder / "manifest.json").read_text())
    if meta["id"] != folder.name or meta["version"] != 4:
        raise ValueError("研究编号或版本不一致")
    if meta["source"] == "离线自检" or meta["parser"] == "自检基准":
        return []
    article = (folder / "article.txt").read_text().strip()
    demo = (BASE / "examples/demo.txt").read_text().strip()
    if demo.splitlines()[0] in article:
        return []
    audit.verify(folder, compatible=True)
    check_bundle(folder, meta)
    results = json.loads((folder / "results.json").read_text())
    return [candidate(r, folder, i, meta) for i, r in enumerate(results, 1)
            if r.get("results") and r["status"] == "汇总接近" and r["replication"]["level"] == "summary"]


def records(folder):
    paths = [*folder.iterdir(), *(BASE / k for k in audit.CODE), BASE / "examples/demo.txt", BASE / "validation.py",
             *(BASE / "snapshots").glob("*.csv.*")]
    stamps = []
    for path in sorted(paths):
        if path.is_symlink() or not path.is_file():
            raise ValueError("仅支持本地普通文件")
        info = path.stat()
        stamps.append((str(path), info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino))
    return verified(folder, tuple(stamps))


def collect(root=None):
    rows, rejected = [], []
    for path in sorted((root or audit.RUNS).glob("*/manifest.json")):
        folder = path.parent
        if not re.fullmatch(KEY, folder.name) or folder.is_symlink():
            continue
        try:
            rows.extend(records(folder))
        except Exception as exc:
            # Isolate corrupt runs. Never substitute old metrics on a verification error.
            rejected.append(dict(run=folder.name, error=type(exc).__name__))
    return dict(items=rank(rows), rejected=rejected)


def complete_bundle(folder):
    """Append current diagnostics to a copy. Keep the original engine and evidence intact."""
    entries = records(folder)
    if not entries:
        raise ValueError("该记录没有可发布的检验")
    output = io.BytesIO((folder / "review.zip").read_bytes())
    details = {str(e["evidence"]["number"]): e["validation"] for e in entries}
    with zipfile.ZipFile(output, "a", zipfile.ZIP_DEFLATED) as bundle:
        bundle.write(BASE / "validation.py", "validation.py")
        for item in entries:
            peer = item["validation"].get("peer")
            if not peer:
                continue
            symbol = market.dataset(dict(item, symbol=peer["symbol"], start=item["original"]["start"][:10]))
            for suffix in (".csv.gz", ".csv.sha256"):
                path = "snapshots/" + symbol + suffix
                if path not in bundle.namelist():
                    bundle.write(BASE / path, path)
        bundle.writestr("validation.json", json.dumps(details, ensure_ascii=False, indent=2, allow_nan=False))
        bundle.writestr("V7.txt", "核查代码来源后，解压并在此目录执行 python3 validation.py run validation.json\n"
                        "先重算原报告，再对照分段、跨标的和原文差异。原报告与附加检验分别保留。\n")
    return output.getvalue()


def migrate(root):
    data = collect(root)
    audit.RUNS.mkdir(exist_ok=True)
    ids = {e["run"] for item in data["items"] for e in item["history"]}
    for key in sorted(ids):
        target = audit.RUNS / key
        if target.exists():
            continue
        with tempfile.TemporaryDirectory(dir=audit.RUNS) as tmp:
            stage = Path(tmp) / key
            shutil.copytree(root / key, stage)
            if records(stage):
                stage.rename(target)
                print("已导入", key)
    for failure in data["rejected"]:
        print("已排除", failure["run"], failure["error"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--import-runs", type=Path, help="导入可信的本地 V4 复核目录")
    args = parser.parse_args()
    if args.import_runs:
        if not args.import_runs.is_dir():
            parser.error("找不到导入目录")
        migrate(args.import_runs)
    data = collect()
    print("策略", len(data["items"]), "校验异常", len(data["rejected"]))
    for item in data["items"]:
        print(item["rank"] or "—", item["pool"], item["name"], item["checks"]["points"], item["test"]["trades"])
        print(json.dumps(item["validation"], ensure_ascii=False, allow_nan=False))
