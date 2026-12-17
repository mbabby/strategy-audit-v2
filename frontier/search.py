"""Each round gets an isolated structured model call and a seeded control batch."""
import json
from pathlib import Path
from random import Random
import subprocess
import tempfile
from extract import MODEL, enum, array, record, string
from .policy import SPACE

SIZE=10
ITEM=record(**{k:enum(*v) for k,v in SPACE.items()},reason=string)
SCHEMA=record(ideas=dict(array(ITEM),minItems=SIZE,maxItems=SIZE))
PROMPT="""提出10条不同的跨资产组合规则，争取扣费后超过动态被动前沿。仅依据输入的往轮记忆，禁止工具和未来知识。
月初开盘用上月末信号调仓，单边10bp。四类依次是美国9个行业、海外发达及新兴、美国中长期和通胀保值国债、黄金白银及商品。
按过去4年收益最高选择，须年波动≤12%、最大回撤≤20%、最差5%日均亏损≤1.8%。没有达标者持币。兼顾风险约束和进攻性。
allocation用类别内平均涨幅除波动的分数，equal等类、tilt按排名4:3:2:1、rotate前两类、inverse按类内平均波动倒数、balanced按40/20/30/10。
selection在类内按动量、低波动、反转、接近前高或涨幅除波动排序。breadth选择第一、上半或全部。days为信号窗口。
timing保持、大盘跌破均线减半、按站上均线标的比例缩放或只留均线上标的。sizing为百分比或按63日组合波动率向下缩仓至目标。
不要重复等价规则。每项reason只写一句中文解释。反馈数值为百分比。"""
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
        raise ValueError("budget")
    rules=[]
    for v in items:
        if (type(v)!=dict or set(v)!=set(ITEM["required"]) or
                any(v[k] not in choices for k,choices in SPACE.items()) or
                not isinstance(v["reason"],str) or not 0<len(v["reason"].strip())<=300):
            raise ValueError("proposal")
        rules.append({k:v[k] for k in SPACE})
    return rules


def random_batch(year):
    rng=Random(15000+year)
    return [{k:rng.choice(values) for k,values in SPACE.items()} for _ in range(SIZE)]
