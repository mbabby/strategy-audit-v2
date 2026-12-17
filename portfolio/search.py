"""One constrained batch per arm and vintage. The model never handles the scorecard."""
import json
import subprocess
import tempfile
from pathlib import Path
from extract import MODEL, enum, array, record, string

ARMS=("C","D","E")
YEARS=tuple(range(2016,2026))
SIZE=10
SPACE=dict(signal=("momentum","strength","calm","reversal","breakout","trend"),
           days=("21","63","126","189"),count=("1","2","3","5","7","9"),
           weight=("equal","rank","inverse"),cadence=("month","quarter"),
           fraction=("25","50","75","100"),exposure=("full","trend","vol","breadth"))
ITEM=record(**{k:enum(*v) for k,v in SPACE.items()},reason=string)
SCHEMA=record(ideas=dict(array(ITEM),minItems=SIZE,maxItems=SIZE))
PROMPT="""你负责美国九个行业ETF的只做多组合研究。仅凭给定信息提出10个彼此不同的组合规则。不要调用工具、检索或回忆未来行情。
目标是拓宽扣费后的复合收益、最大回撤、最差5%日均损失的帕累托前沿。覆盖低中高风险，不能只追涨或只持现金。
signal 以 days 为窗口，momentum涨幅、strength涨幅除波动、calm低波动、reversal反转、breakout接近最高点、trend高于均线幅度。从高到低选count只。
weight 为 equal等权、rank按排序、inverse波动率倒数。每月或每季度首个开盘调仓，只用前一收盘及更早数据，单边10bp按差额计费。
同时为每项设计可选仓位。fraction为基础百分比，exposure为full保持、trend大盘跌破126日均线空仓、vol大盘21日波动率超过12%时按比例降低、breadth按站上各自均线的行业占比缩放。
每项reason只写一句简短中文机制，勿编造业绩或重复同一选择规则。若有memory，利用过去失败与成功，允许保留、组合及探索新方向。
"""


def request(info):
    with tempfile.TemporaryDirectory() as tmp:
        spec=Path(tmp)/"schema.json"
        dest=Path(tmp)/"answer.json"
        spec.write_text(json.dumps(SCHEMA))
        cmd=["codex","exec","--ignore-user-config","--skip-git-repo-check","--ephemeral",
             "--sandbox","read-only","--model",MODEL,"-c",'model_reasoning_effort="low"',
             "-c",'web_search="disabled"',"--output-schema",str(spec),"-o",str(dest)]
        for key in ("shell_tool","apps","plugins","multi_agent_v2","js_repl","computer_use"):
            cmd+=["--disable",key]
        proc=subprocess.run(cmd+["-"],cwd=tmp,text=True,capture_output=True,
              input=PROMPT+json.dumps(info,ensure_ascii=False),timeout=360)
        if proc.returncode or not dest.exists():
            raise RuntimeError("模型调用中断，检查 Codex CLI 并使用原命令续跑")
        return json.loads(dest.read_text())


def validate(answer):
    items=answer["ideas"]
    if type(items)!=list or len(items)!=SIZE:
        raise ValueError("budget mismatch")
    rules=[]
    for item in items:
        if (type(item)!=dict or set(item)!=set(ITEM["required"]) or
            any(item[k] not in options for k,options in SPACE.items()) or
            type(item["reason"])!=str or not 0<len(item["reason"].strip())<=240):
            raise ValueError("invalid proposal")
        rules.append({k:item[k] for k in SPACE})
    return rules


def context(arm, year, memory):
    if arm not in ARMS or year not in YEARS or any(m["year"]>=year for m in memory):
        raise ValueError("look-ahead violation")
    info={"allocation":"同时评审固定满仓和可选仓位。兼顾两种配置。",
          "batch":year-YEARS[0]+1}
    if arm!="C":
        info["memory"]=memory
    return info
