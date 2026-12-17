"""Deterministic single-factor probes. Never select parameters from these results."""
import copy
import re


def claim_checks(rule):
    """Text anchors, not semantic validation. Never infer a claim from a nearby number."""
    quotes = "\n".join(rule["claim_evidence"]).replace("−","-").replace("％","%")
    quotes = re.sub(r"(?<=\d),(?=\d{3}\b)", "", quotes)
    amounts = re.findall(r"(?<![\d.])([+-]?\d+(?:\.\d+)?)\s*%", quotes)
    counts = re.findall(r"(?<![\d.,+-])(\d+)(?![\d.]|\s*%)", quotes)
    return dict(percent=rule["claim_pct"] != -999 and any(float(x) == rule["claim_pct"] for x in amounts),
                trades=rule["claim_trades"] >= 0 and any(int(x) == rule["claim_trades"] for x in counts))


def conditions(rule):
    return rule["entry"] + rule["setup"] + rule["exit"]


def alternate_rsi(rule):
    other = {"wilder":"rsi", "rsi":"wilder"}
    alt = copy.deepcopy(rule)
    for cond in conditions(alt):
        if cond["indicator"] in other:
            cond["indicator"] = other[cond["indicator"]]
    return alt if rule != alt else None


def perturbations(rule):
    """Change the first eligible lookback, keeping linked exits consistent."""
    for c in conditions(rule):
        kind = c["indicator"]
        if kind in ("funding", "utc_hour", "vwap_gap"):
            continue
        key = "other" if kind in ("sma_gap","ema_gap") and c["period"] == 1 else "period"
        n = c[key]
        if n <= 1:
            continue
        for direction in (-1, 1):
            v = n + direction*max(1, round(n*.2))
            if v > (730 if kind == "funding_p95" else 8760):
                continue
            if kind in ("sma_gap","ema_gap"):
                fixed = c["period" if key == "other" else "other"]
                if (n-fixed)*(v-fixed) <= 0:
                    continue
            alt = copy.deepcopy(rule)
            for cond in conditions(alt):
                if cond["indicator"] == kind and cond[key] == n:
                    cond[key] = v
            yield f"{kind} {key} {n} → {v}", alt
        return


def difference(original, alternative):
    fields = ("entry","exit","side","reason","entry_px","exit_px","net")
    for i in range(max(len(original),len(alternative))):
        a = original[i] if i < len(original) else {}
        b = alternative[i] if i < len(alternative) else {}
        for field in fields:
            if a.get(field) != b.get(field):
                return dict(number=i+1, field=field, original=a.get(field), alternative=b.get(field))
    return None


def probe(label, rule, base, base_trades, alt, trades):
    return dict(label=label, total=alt["total"], trades=alt["trades"], marked=alt["marked"],
                effect_pp=100*(alt["total"]-base["total"]),
                gap_pp=None if rule["claim_pct"] == -999 else 100*alt["total"]-rule["claim_pct"],
                count_gap=None if rule["claim_trades"] < 0 else alt["trades"]-rule["claim_trades"],
                first_change=difference(base_trades, trades))


def robustness(results, sensitivity):
    """Independent of direction and magnitude of the author's claims."""
    base = results["base"]
    train = base[2]
    costs = {x["bps"]:x for x in base if x["split"]=="test"}
    test = costs[10]
    n = test["trades"]
    if not n:
        return dict(points=None,items=[],reason="留后期没有闭合交易")
    positive = test["total"] > 0
    stable = len(sensitivity)==2 and all(t.get("trades") and t["total"]>0 for t in sensitivity)
    checks = [
        ("留后样本", n>=100, f"至少 100 笔，实测 {n} 笔"),
        ("跨期表现", positive and train["total"]>0, "前段和留后期都盈利"),
        ("费用压力", positive and costs[20]["total"]>0, "留后单边 10 和 20 bp 均盈利"),
        ("收益集中度", positive and n>1 and test["ex_best"]>0, "剔除最佳一笔后仍盈利"),
        ("参数扰动", positive and stable, "主参数与相邻两组均盈利，无法测试时不计分")]
    items = [dict(label=label,points=int(passed),maximum=1,reason=reason) for label,passed,reason in checks]
    return dict(points=sum(i["points"] for i in items),items=items,reason="小样本" if n<100 else "")


def score(status, rule, results, sensitivity):
    """An explicit checklist. It is not a probability or estimate of future returns."""
    article, _, train = results["base"][:3]
    costs = {x["bps"]:x for x in results["base"] if x["split"] == "test"}
    test = costs[10]
    n = test["trades"]
    checks = claim_checks(rule)
    if not article["trades"] or not n:
        return dict(points=None, items=[], checks=checks, cap=None, reason="全期或留后期没有闭合交易")
    items = []
    def item(label, points, maximum, reason):
        items.append(dict(label=label,points=points,maximum=maximum,reason=reason))
    anchored = all(checks.values())
    matched = status == "汇总接近" and anchored
    item("原文证据", 10*sum(checks.values()), 20, "累计收益与平仓笔数各需数字引文")
    item("口径与对照", 20 if matched else 0, 20, "两项引文齐全且主结果汇总接近")
    item("留后样本", min(n,100)//5, 20, f"{n} 笔，每 5 笔计 1 分，最多 20 分")
    positive = test["total"] > 0
    item("跨期表现", 10 if positive and train["total"] > 0 else 0, 10, "前段和留后段均为正")
    item("成本压力", 10 if positive and costs[20]["total"] > 0 else 0, 10, "单边 10 与 20 bp 均为正")
    item("交易集中度", 10 if positive and n > 1 and test["ex_best"] > 0 else 0, 10, "移除最佳一笔仍为正")
    stable = len(sensitivity)==2 and all(t.get("trades") and t["total"]>0 for t in sensitivity)
    item("参数扰动", 10 if positive and stable else 0, 10, "原参数与两侧相邻参数均为正，未测不计分")
    cap = 39 if n<30 else 59 if n<100 or not matched else 100
    reason = "留后不足 30 笔" if n<30 else "留后不足 100 笔" if n<100 else "缺少完整引文或汇总未对齐" if not matched else ""
    return dict(points=min(cap,sum(i["points"] for i in items)), items=items, cap=cap, reason=reason, checks=checks)
