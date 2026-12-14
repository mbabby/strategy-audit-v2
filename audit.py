"""One-shot audit and offline verification. Python 3.9+."""
import argparse
import csv
import json
import platform
import tempfile
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from engine import study, settings
from extract import MODEL, PROMPT, extract, read_article, validate
from market import BASE, ROOT, load, sha
from report import render

RUNS = BASE / "runs"
CODE = ["audit.py", "market.py", "engine.py", "extract.py", "report.py", "style.css",
        "webtext.py", "diagnostics.py", "reconcile.py"]


def dump(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")


def table(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def calculate(folder, plan, options=None):
    datasets = {}
    summaries = []
    columns = "variant split side entry exit entry_px exit_px gross cost funding size net equity reason".split()
    for number, rule in enumerate(plan["rules"], 1):
        symbol = rule["symbol"] + ("_spot" if settings(rule) == "spot" else "")
        if symbol not in datasets:
            datasets[symbol] = load(symbol)
        try:
            summary, trades, curve = study(rule, datasets[symbol][0], options)
        except ValueError as exc:
            summaries.append(dict(rule=rule, status="仅审阅", error=str(exc)))
            continue
        summaries.append(summary)
        table(folder / f"trades-{number}.csv", columns, trades)
        table(folder / f"equity-{number}.csv", ["utc", "strategy", "benchmark"],
              (dict(utc=t, strategy=s, benchmark=b) for t, s, b in curve))
    dump(folder / "results.json", summaries)
    return summaries, {key: value[1] for key, value in datasets.items()}


def digest(folder):
    return {file.name: sha(file.read_bytes()) for file in sorted(folder.iterdir())
            if file.suffix in (".csv", ".json", ".txt", ".html") and file.name != "manifest.json"}


def publish(article, source, plan, parser, options=None):
    options = options or {}
    if not isinstance(options, dict) or set(options) - {"start", "end", "warmup"}:
        raise ValueError("回测设置无效")
    for field in ("start", "end"):
        if field in options:
            datetime.strptime(options[field], "%Y-%m-%d")
    if options.get("warmup", "history") not in ("history", "cold"):
        raise ValueError("预热设置无效")
    if options.get("start", "") > options.get("end", "9999-12-31"):
        raise ValueError("结束日期早于起始日期")
    validate(plan, article)
    RUNS.mkdir(exist_ok=True)
    now = datetime.now(timezone.utc)
    key = now.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:8]
    with tempfile.TemporaryDirectory(dir=RUNS) as tmp:
        folder = Path(tmp)
        (folder / "article.txt").write_bytes(article.encode())
        dump(folder / "plan.json", plan)
        dump(folder / "options.json", options)
        summaries, datasets = calculate(folder, plan, options)
        title = " · ".join(r["name"] for r in plan["rules"][:2]) or article.strip().splitlines()[0][:100]
        meta = dict(title=title, options=options, version=3, id=key, created=now.isoformat(), source=source, parser=parser,
                    prompt_sha256=sha(PROMPT.encode()), python=platform.python_version(),
                    archive=ROOT, snapshots=datasets, code={f: sha((BASE/f).read_bytes()) for f in CODE})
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
            if (meta["version"] != 3 or meta["parser"] != MODEL or meta["source"] != source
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


def verify(folder):
    meta = json.loads((folder/"manifest.json").read_text())
    if digest(folder) != meta["files"]:
        raise ValueError("报告输入或输出文件发生变化")
    for name in CODE:
        if sha((BASE/name).read_bytes()) != meta["code"][name]:
            raise ValueError("代码版本不同，请用原复核包运行")
    plan = validate(json.loads((folder/"plan.json").read_text()), (folder/"article.txt").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp)
        results, hashes = calculate(target, plan, json.loads((folder/"options.json").read_text()))
        if hashes != meta["snapshots"]:
            raise ValueError("数据版本不一致")
        for name, value in digest(target).items():
            if meta["files"].get(name) != value:
                raise ValueError("重算结果不一致 " + name)
    if not any(r.get("results") for r in results):
        print("仅审阅 · 记录与规则一致，未执行回测。")
    elif not any(row["trades"] or row["marked"] for r in results
                 for row in r.get("results", {}).get("base", [])):
        print("无交易 · 重算一致。")
    else:
        print("计算复核通过 · 逐笔记录和净值文件一致。")


def demo(options=None):
    example = BASE / "examples"
    return publish((example/"article.txt").read_text(), "离线示例",
                   json.loads((example/"plan.json").read_text()), "冻结规则", options)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--article", help="本地 UTF-8 文本、公开文章或 X 链接")
    group.add_argument("--verify", type=Path, help="复核目录")
    group.add_argument("--demo", action="store_true", help="使用冻结的示例规则离线重算")
    cli.add_argument("--start", help="覆盖起始日 YYYY-MM-DD")
    cli.add_argument("--end", help="覆盖结束日 YYYY-MM-DD")
    cli.add_argument("--cold", action="store_true", help="从首日开始计算指标")
    cli.add_argument("--fresh", action="store_true", help="同一来源和正文也重新调用模型提取")
    cli.add_argument("--reference", type=Path, help="复核后逐笔对照外部成交 CSV")
    cli.add_argument("--rule-number", type=int, default=1, help="外部成交表对应的规则序号，从 1 起")
    args = cli.parse_args()
    if args.reference and not args.verify:
        cli.error("--reference 需要同时提供 --verify")
    options = {key: value for key,value in {"start": args.start, "end": args.end}.items() if value}
    if args.cold:
        options["warmup"] = "cold"
    if args.verify:
        verify(args.verify)
        if args.reference:
            from reconcile import compare
            print(json.dumps(compare(args.verify, args.reference, args.rule_number), ensure_ascii=False, indent=2))
    elif args.demo:
        print(demo(options)/"report.html")
    else:
        text = args.article if args.article.startswith(("https://", "http://")) else Path(args.article).read_text()
        print(run(text, options, fresh=args.fresh)/"report.html")
