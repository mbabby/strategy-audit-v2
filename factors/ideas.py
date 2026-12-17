"""Discover development-only anomalies. Model replies describe arithmetic, never Python."""
from collections import defaultdict
import json
from pathlib import Path
from statistics import fmean
import subprocess
import tempfile

from extract import MODEL, record, enum, array, string
from .panel import PRICE, ACCOUNT, groups

OPS = ("mean", "product", "weakest")
SIDES = ("high", "low")
BUDGET = 4
PROMPT = """提出4个不同、可证伪的月度多头选股因子，只用提供的训练期统计，禁止工具、上网和回忆后续行情。
每个因子组合两个不同的当月横截面分位值，high取原值，low取1减原值。mean算术平均、product相乘、weakest取较小值。
按月取组合最高的20%，收盘确定，下月首日开盘入场，再下一月首日开盘退出。每边10bp，压力为20bp或延迟一日。
选择对应训练异常的id填入evidence，字段及次序须与该条一致。spread_bp为左字段高减低五分位的月均收益差，
low_bp和high_bp为右字段低、高两半内的同一差，positive为全组差为正的月份比例。不要仅凭极端差值做选择。
title、mechanism、rival、falsifier用中文各1至100字，解释观察、经济机制、竞争解释及量化反证。主预测为压力下仍跑赢同期等权且常规净收益超过任一单腿。不得声称已通过检验。
"""


def select(scores, descending=True):
    return sorted(scores, key=lambda s: (-scores[s] if descending else scores[s], s))[:len(scores)//5]


def spread(names, rank, stocks):
    scores = {s: rank[s] for s in names}
    return (fmean(stocks[s]["now"][0] for s in select(scores))
            - fmean(stocks[s]["now"][0] for s in select(scores, False)))


def discover(months, financial):
    if not months or any(m["period"] != "train" or m["delayed_exit"] >= "2020" for m in months):
        raise ValueError("development observations only")
    series = defaultdict(list)
    for _, stocks, ranks in groups(months, financial):
        for a in ACCOUNT if financial else PRICE:
            main = spread(stocks, ranks[a], stocks)
            for b in PRICE:
                if a == b:
                    continue
                order = sorted(stocks, key=lambda s: (ranks[b][s], s))
                mid = len(order)//2
                series[a, b].append([main, spread(order[:mid], ranks[a], stocks),
                                     spread(order[mid:], ranks[a], stocks)])
    evidence = []
    for (a, b), vals in series.items():
        x, y, z = zip(*vals)
        evidence.append(dict(id=a+"_"+b, left=a, right=b, spread_bp=round(fmean(x)*1e4, 2),
                             positive=round(fmean(v > 0 for v in x), 3),
                             low_bp=round(fmean(y)*1e4, 2), high_bp=round(fmean(z)*1e4, 2)))
    return dict(months=len(months), fields={**PRICE, **(ACCOUNT if financial else {})}, evidence=evidence)


def schema(context):
    return record(ideas=dict(array(record(title=string, mechanism=string, rival=string, falsifier=string,
        evidence=enum(*(e["id"] for e in context["evidence"])), left_side=enum(*SIDES),
        right_side=enum(*SIDES), operation=enum(*OPS))), minItems=BUDGET, maxItems=BUDGET))


def propose(context):
    with tempfile.TemporaryDirectory() as tmp:
        spec, result = Path(tmp)/"schema.json", Path(tmp)/"ideas.json"
        spec.write_text(json.dumps(schema(context)))
        cmd = ["codex", "exec", "--ignore-user-config", "--skip-git-repo-check", "--ephemeral",
               "--sandbox", "read-only", "--model", MODEL, "-c", 'model_reasoning_effort="medium"',
               "-c", 'web_search="disabled"', "--output-schema", str(spec), "-o", str(result)]
        for name in ("shell_tool", "apps", "plugins", "multi_agent_v2", "js_repl", "computer_use"):
            cmd.extend(["--disable", name])
        proc = subprocess.run(cmd+["-"], cwd=tmp, input=PROMPT+json.dumps(context, ensure_ascii=False),
                              capture_output=True, text=True, timeout=360)
        if proc.returncode or not result.exists():
            raise RuntimeError("模型调用失败，请检查本机 Codex CLI 登录、网络或额度")
        return json.loads(result.read_text())


def validated(reply, context):
    if not isinstance(reply, dict) or not isinstance(reply.get("ideas"), list) or len(reply["ideas"]) != BUDGET:
        raise ValueError("invalid proposal budget")
    required = schema(context)["properties"]["ideas"]["items"]["properties"]
    pairs = {r["id"]: (r["left"], r["right"]) for r in context["evidence"]}
    seen = set()
    for idea in reply["ideas"]:
        if (not isinstance(idea, dict) or set(idea) != set(required) or any(
                type(v) != str or not v.strip() or len(v) > 180 or
                ("enum" in required[k] and v not in required[k]["enum"]) for k, v in idea.items())):
            yield None
            continue
        a, b = pairs[idea["evidence"]]
        legs = [(a, idea["left_side"]), (b, idea["right_side"])]
        key = (idea["operation"], *sorted(legs))
        yield None if key in seen else dict(idea, legs=legs)
        seen.add(key)


def scores(idea, ranks):
    x, y = [{s: r if side == "high" else 1-r for s, r in ranks[field].items()}
            for field, side in idea["legs"]]
    op = {"mean": lambda a,b: (a+b)/2, "product": lambda a,b: a*b, "weakest": min}[idea["operation"]]
    return {s: op(x[s], y[s]) for s in x}, x, y
