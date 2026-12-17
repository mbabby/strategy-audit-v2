"""One-shot audit and offline verification. Python 3.9+."""
import argparse
import csv
import json
import platform
import tempfile
import uuid
import zipfile
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import screening
from engine import study
from extract import MODEL, PROMPT, extract, read_article, validate, validated_candidates
from market import BASE, ROOT, load, sha, dataset
from report import render

RUNS = BASE / "runs"
CODE = ["audit.py", "market.py", "engine.py", "extract.py", "report.py", "style.css",
        "webtext.py", "diagnostics.py", "reconcile.py", "screening.py"]


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def table(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def calculate(folder, plan):
    datasets = {}
    summaries = []
    columns = "variant split side entry exit entry_px exit_px gross cost funding size net equity reason".split()
    for number, rule in enumerate(plan["rules"], 1):
        try:
            screening.eligibility(rule)
            symbol = dataset(rule)
            if symbol not in datasets:
                try:
                    datasets[symbol] = load(symbol)
                except (ValueError, OSError, EOFError, KeyError, csv.Error) as exc:
                    raise screening.Skip("data","行情快照缺失或完整性校验失败") from exc
            summary, trades, curve = study(rule, datasets[symbol][0], strict=True)
            screening.require(summary["status"]=="汇总接近","comparison","原文数据无法按统一口径核对")
        except ValueError as exc:
            summaries.append(dict(rule={"name": rule["name"]},status="已跳过",
                                  phase=getattr(exc,"phase","execution"),error=str(exc)))
            continue
        summary["replication"] = dict(level="summary",return_difference_pp=summary["delta"],
                                      closed_difference=summary["count_delta"],fills_verified=False)
        summary["robustness"] = summary.pop("score")
        summaries.append(summary)
        table(folder / f"trades-{number}.csv", columns, trades)
        table(folder / f"equity-{number}.csv", ["utc", "strategy", "benchmark"],
              (dict(utc=t, strategy=s, benchmark=b) for t, s, b in curve))
    if any("results" in r for r in summaries):
        dump(folder / "results.json", summaries)
    return summaries, {key: value[1] for key, value in datasets.items()}


def digest(folder):
    return {file.name: sha(file.read_bytes()) for file in sorted(folder.iterdir())
            if file.suffix in (".csv", ".json", ".txt", ".html") and file.name != "manifest.json"}


def outcome(folder):
    if (folder/"skip.json").exists():
        return json.loads((folder/"skip.json").read_text())
    info = json.loads((folder/"manifest.json").read_text())
    results = json.loads((folder/"results.json").read_text())
    kept = sum("results" in r for r in results)
    return dict(id=folder.name, status="汇总接近", parser=info["parser"], kept=kept,
                skipped=len(results)-kept, report=str(folder/"report.html"))


def publish(article, source, plan, parser, options=None):
    if options:
        raise ValueError("严格复核仅接受原文区间和统一预热方式")
    plan = validated_candidates(plan, article)
    RUNS.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    key = now.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    with tempfile.TemporaryDirectory(dir=RUNS) as tmp:
        folder = Path(tmp)
        summaries, datasets = calculate(folder, plan)
        if not any("results" in r for r in summaries):
            reasons = [dict(phase=r["phase"],reason=r["error"]) for r in summaries]
            if not reasons:
                first = next(iter(plan["issues"]), "缺少完整且可核验的策略")
                reasons = [dict(phase="extraction",reason=first[:140])]
            # Only a small decision log survives. No input, simulated yields or bundle.
            dump(folder/"skip.json",dict(status="已跳过",id=key,created=now.isoformat(),
                 fingerprint=sha(article.encode()),kept=0,skipped=len(summaries),reasons=reasons))
            folder.rename(RUNS/key)
            return RUNS/key
        (folder / "article.txt").write_bytes(article.encode())
        dump(folder / "plan.json", plan)
        dump(folder / "options.json", {})
        title = " · ".join([r["rule"]["name"] for r in summaries if "results" in r][:2])
        meta = dict(title=title, options={}, version=4, id=key, created=now.isoformat(), source=source, parser=parser,
                    prompt_sha256=sha(PROMPT.encode()), python=platform.python_version(),
                    archive=" / ".join(sorted({"腾讯行情" if key.startswith("cn_") else
                            "Yahoo Finance" if key.startswith("us_") else ROOT for key in datasets})),
                    snapshots=datasets, code={f: sha((BASE/f).read_bytes()) for f in CODE})
        report = render(meta, plan, summaries, folder)
        (folder / "report.html").write_text(report, encoding="utf-8")
        meta["files"] = digest(folder)
        dump(folder / "manifest.json", meta)
        files = list(folder.iterdir())
        with zipfile.ZipFile(folder / "review.zip", "w", zipfile.ZIP_DEFLATED) as bundle:
            for file in files:
                bundle.write(file, "run/" + file.name)
            for name in CODE:
                bundle.write(BASE/name, name)
            for symbol in datasets:
                for suffix in (".csv.gz", ".csv.sha256"):
                    name = "snapshots/" + symbol + suffix
                    bundle.write(BASE/name, name)
            bundle.writestr("README.txt", "解压后在本目录执行 python3 audit.py --verify run\n"
                            "Python 3.9+，无需联网。打开 run/report.html 查看报告。\n")
        folder.rename(RUNS/key)
    return RUNS/key


def prior_plan(article, source):
    """Reuse an original extraction only, never a demo or a chain of reused runs."""
    fingerprint = sha(article.encode())
    parser_hash = sha((BASE/"extract.py").read_bytes())
    prompt_hash = sha(PROMPT.encode())
    candidates = []
    for file in RUNS.glob("*/manifest.json"):
        try:
            meta = json.loads(file.read_text())
            if (meta["version"] != 4 or meta["parser"] != MODEL or meta["source"] != source
                    or meta["prompt_sha256"] != prompt_hash or meta["code"]["extract.py"] != parser_hash
                    or meta["files"]["article.txt"] != fingerprint or meta["id"] != file.parent.name):
                continue
            created = datetime.fromisoformat(meta["created"]).timestamp()
            candidates.append((created, file.parent, meta["files"]["plan.json"]))
        except (KeyError, OSError, ValueError, TypeError):
            continue
    for _, folder, expected in sorted(candidates, reverse=True):
        try:
            raw = (folder/"plan.json").read_bytes()
            if sha(raw) != expected or (folder/"article.txt").read_bytes() != article.encode():
                continue
            return validate(json.loads(raw), article), folder.name
        except (KeyError, OSError, ValueError, TypeError):
            continue
    return None


def run(text, options=None, *, fresh=False):
    source, article = read_article(text)
    previous = None if fresh else prior_plan(article, source)
    if previous:
        plan, key = previous
        return publish(article, source, plan, f"{MODEL} · 复用规则 {key}", options)
    return publish(article, source, extract(article), MODEL, options)


def verify(folder, *, compatible=False):
    if (folder/"skip.json").exists():
        raise ValueError("此输入已跳过，没有可复核的研究报告")
    meta = json.loads((folder/"manifest.json").read_text())
    if meta.get("version")!=4 or meta.get("options")!={} or json.loads((folder/"options.json").read_text())!={}:
        raise ValueError("复核版本或参数不匹配，请使用原复核包")
    if digest(folder) != meta["files"]:
        raise ValueError("报告输入或输出文件发生变化")
    # The library can re-evaluate the exact V5 release with the extended engine.
    # The standalone --verify command still requires a byte-identical code set.
    legacy = "4ce1a6901088961c368eaf7c1769c49102a63df9359b1b5f2f9382e7cfdf4b74"
    legacy6 = "7fcef5b08eb30a44df3a84f1ac0b5a9d07dbeef1351d2acf0cc6f9a7845786f6"
    if not compatible or sha(json.dumps(meta["code"], sort_keys=True).encode()) not in (legacy, legacy6):
        if {name: sha((BASE/name).read_bytes()) for name in CODE} != meta["code"]:
            raise ValueError("代码版本不同，请用原复核包运行")
    plan = validate(json.loads((folder/"plan.json").read_text()), (folder/"article.txt").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        results, hashes = calculate(target, plan)
        if hashes != meta["snapshots"]:
            raise ValueError("数据版本不一致")
        for name, value in digest(target).items():
            if meta["files"].get(name) != value:
                raise ValueError("重算结果不一致 " + name)
    if not any(r.get("results") for r in results):
        raise ValueError("没有符合要求的复核结果")
    print("计算复核通过 · 本机逐笔记录和净值重算一致。")


def demo(options=None):
    example = BASE / "examples"
    return publish((example/"demo.txt").read_text(), "离线自检",
                   json.loads((example/"demo.json").read_text()), "自检基准", options)


def batch(items, fresh=False):
    for i, text in enumerate(items, 1):
        try:
            if not isinstance(text, str):
                raise ValueError("需要网址或正文")
            yield dict(number=i, **outcome(run(text,fresh=fresh)))
        except (ValueError, RuntimeError, TypeError, KeyError, OSError, subprocess.SubprocessError) as exc:
            yield dict(number=i,status="运行失败",error=type(exc).__name__)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--article", help="本地 UTF-8 文本、公开文章或 X 链接")
    group.add_argument("--verify", type=Path, help="复核目录")
    group.add_argument("--demo", action="store_true", help="使用冻结的示例规则离线重算")
    group.add_argument("--batch",type=Path,help="含网址或文章正文的 JSON 数组，每项单独输出结果")
    cli.add_argument("--fresh", action="store_true", help="同一来源和正文也重新调用模型提取")
    cli.add_argument("--reference", type=Path, help="复核后逐笔对照外部成交 CSV")
    cli.add_argument("--rule-number", type=int, default=1, help="外部成交表对应的规则序号，从 1 起")
    args = cli.parse_args()
    if args.reference and not args.verify:
        cli.error("--reference 需要同时提供 --verify")
    if args.batch:
        items=json.loads(args.batch.read_text(encoding="utf-8-sig"))
        if not isinstance(items,list):
            cli.error("批量输入必须是 JSON 数组")
        failed=False
        for row in batch(items,args.fresh):
            print(json.dumps(row,ensure_ascii=False),flush=True)
            failed |= row["status"]=="运行失败"
        raise SystemExit(1 if failed else 0)
    elif args.verify:
        verify(args.verify)
        if args.reference:
            from reconcile import compare
            print(json.dumps(compare(args.verify, args.reference, args.rule_number), ensure_ascii=False, indent=2))
    elif args.demo:
        print(demo()/"report.html")
    else:
        text = args.article if args.article.startswith(("https://", "http://")) else Path(args.article).read_text()
        decision=outcome(run(text, fresh=args.fresh))
        print(decision.get("report") or json.dumps(decision,ensure_ascii=False))
