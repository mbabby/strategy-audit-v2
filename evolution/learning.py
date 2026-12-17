"""Two independent model histories with matched budgets and one edit per lineage."""
import json
from pathlib import Path
import subprocess
import tempfile

from extract import MODEL, record, enum, string
from factors import ideas, panel
from factors.data import RUN as OLD, read, digest

FIELDS = {**panel.PRICE, **panel.ACCOUNT}
DIRECTIONS = tuple(side+"_"+field for field in FIELDS for side in ideas.SIDES)
SLOTS = ("P1","P2","F1","F2")
ROUNDS = 3
ARMS = ("control","learning")
RULE = record(first=enum(*DIRECTIONS), second=enum(*DIRECTIONS), op=enum(*ideas.OPS))
CHILD = record(rule=RULE, title=string, change=string, falsifier=string)
SCHEMA = record(**{s:CHILD for s in SLOTS})
PROMPT = """你在研究月度多头选股。只读本次提供的结构化信息，禁止工具、检索和回忆后续行情。
逐一改进四个父因子。每个位置只交一个子因子。每项只许改 first、second、op 之一，另两项逐字保留。
first、second 不能是同一指标的不同方向。禁止与历史中任意规则等价，两个输入交换位置也算重复。本轮四个也不能重复。
横截面百分位 high 取原值，low 取1减原值。mean 平均，product 相乘，weakest 取较小值。可自由组合财报与价量。
每月收盘选前20%，次月开盘买入，再下月开盘卖出。每边10基点。目标是净收益超过同池等权、两条单因子和行业与市场敏感度匹配对照，并耐受双倍成本与延迟。
若提供 feedback，针对对应位置失败最严重的原因修改，change 写出依据，保留反例。若无反馈只根据公式和经济机制推断，禁止编造表现。
中文 title、change、falsifier 各1到120字，写明修改逻辑与可量化反证。不能声称已验证。"""


def seeds():
    # Deliberately exclude titles, rationales, outcomes, and selection by return.
    path = OLD/"frozen.json"
    if path.exists():
        old = read(path)
        if digest(old["payload"]) != old["sha"]:
            raise ValueError("V12 proposal hash mismatch")
        rules = {}
        for arm in ("price","financial"):
            data = old["payload"][arm]
            initial = list(ideas.validated(data["answer"],data["context"]))
            for i,v in enumerate(initial[:2],1):
                if not v:
                    raise ValueError("invalid parent")
                a,b = [d+"_"+f for f,d in v["legs"]]
                rules[arm[0].upper()+str(i)] = dict(first=a,second=b,op=v["operation"])
        return rules
    # New installations can start a separate experiment without private V12 replies.
    return {slot:dict(first=a,second=b,op="mean") for slot,(a,b) in zip(SLOTS,[
        ("high_momentum","low_noise"), ("low_gap","high_volume"),
        ("high_cash","high_high"), ("high_equity","low_bounce")])}


def formula(rule):
    return (rule["op"], *sorted((rule["first"], rule["second"])))


def validate(reply, parents, history):
    if type(reply) != dict or set(reply) != set(SLOTS):
        raise ValueError("invalid reply structure")
    seen = {formula(r) for rules in history for r in rules.values()}
    out = {}
    for s in SLOTS:
        item = reply[s]
        if (type(item) != dict or set(item) != set(CHILD["required"]) or
            any(type(item[k]) != str or not 0 < len(item[k].strip()) <= 180
                for k in ("title","change","falsifier"))):
            raise ValueError("invalid proposal")
        r = item["rule"]
        if (type(r) != dict or set(r) != set(RULE["required"]) or
            any(v not in RULE["properties"][k]["enum"] for k,v in r.items())):
            raise ValueError("unrecognized expression")
        duplicate = formula(r) in seen
        same = r["first"].split("_",1)[1] == r["second"].split("_",1)[1]
        changed = sum(r[k] != parents[s][k] for k in r)
        # An invalid mutation consumes its slot and inherits the parent's return.
        ok = not (duplicate or same) and changed == 1
        out[s] = dict(valid=ok, rule=r if ok else parents[s], proposal=item)
        seen.add(formula(r))
    return out


def context(arm, history, memory):
    if arm not in ARMS or len(history) != len(memory):
        raise ValueError("invalid round history")
    info = dict(fields=FIELDS, parents=history[-1], history=history)
    if arm == "learning":
        info["feedback"] = memory
    return info


def propose(info):
    with tempfile.TemporaryDirectory() as d:
        spec, answer = Path(d)/"schema.json", Path(d)/"answer.json"
        spec.write_text(json.dumps(SCHEMA))
        cmd = ["codex","exec","--ignore-user-config","--skip-git-repo-check","--ephemeral",
               "--sandbox","read-only","--model",MODEL,"-c",'model_reasoning_effort="medium"',
               "-c",'web_search="disabled"',"--output-schema",str(spec),"-o",str(answer)]
        for name in ("shell_tool","apps","plugins","multi_agent_v2","js_repl","computer_use"):
            cmd.extend(["--disable",name])
        p = subprocess.run(cmd+["-"],cwd=d,input=PROMPT+json.dumps(info,ensure_ascii=False),
                           text=True,capture_output=True,timeout=360)
        if p.returncode or not answer.exists():
            raise RuntimeError("Codex CLI 调用失败，请检查登录、网络与额度")
        return json.loads(answer.read_text())
