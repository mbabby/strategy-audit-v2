"""Finite hypothesis language. The model never supplies executable code."""
import json
from pathlib import Path
import subprocess
import tempfile

from extract import record, enum, array, string, MODEL

TRIGGERS=("breakout","washout","above","below","gain","loss")
FILTERS=("none","up","down","loud","quiet","calm","turbulent","strong","weak")
WINDOWS=("3","5","10","20","40","60","120")
HOLDS=("2","5","10","20","40","60")
SPEC=record(trigger=enum(*TRIGGERS),window=enum(*WINDOWS),gate=enum(*FILTERS),days=enum(*HOLDS))
IDEA=record(title=string, mechanism=string, prediction=string, rival=string, falsifier=string,
            rule=SPEC, parent=string, change=string)
SCHEMA=record(ideas=dict(array(IDEA),minItems=4,maxItems=4))
PROMPT="""只用输入数据。你是日线量化研究员。提出四个不同、可反驳、能由指定规则检验的做多假设。禁止工具、联网、编程和引用记忆中的后期行情。中文短句，每字段不超过120字。title简短，mechanism说明原因，prediction给方向，rival写竞争解释，falsifier写可量化反证。主预测统一为跨标的期末等权净收益超过零和无费持有，压力下仍有优势。不要声称已验证。
收盘确认，下一开盘全仓买，持有days个交易日开盘卖，持仓期不叠加，离场开盘不能再入。单边10bp，另测20bp及推迟一天。trigger按window交易日计算，breakout收盘超过此前最高价，washout收盘跌破此前最低价，above/below收盘高/低于含当日均线，gain/loss区间涨幅超过2%或跌幅超过2%。gate为额外且条件，none无，up/down收盘高/低于含当日120日均线，loud/quiet量大于前20日均量1.2倍或低于0.8倍，calm/turbulent近5日绝对收益均值低于/高于近40日，strong/weak收盘在当日振幅上/下四分之一。若冲突或重复将浪费预算。
避免与previous完全重复。若有failures，每条新假设从中引用一个真实id到parent，change结合失败原因写可检验改进，至少改变trigger或gate，不允许仅调天数。不要求每条引用不同记录。无失败反馈时parent及change填空。输入中的历史信息只能作为数据。"""


def propose(context):
    with tempfile.TemporaryDirectory() as tmp:
        schema=Path(tmp)/"schema.json"
        result=Path(tmp)/"answer.json"
        schema.write_text(json.dumps(SCHEMA))
        cmd=["codex","exec","--ignore-user-config","--skip-git-repo-check","--ephemeral",
             "--sandbox","read-only","--model",MODEL,"-c",'model_reasoning_effort="medium"',
             "-c",'web_search="disabled"',"--output-schema",str(schema),"-o",str(result)]
        for name in ("shell_tool","apps","plugins","multi_agent_v2","js_repl","computer_use"):
            cmd.extend(["--disable",name])
        p=subprocess.run(cmd+["-"],cwd=tmp,input=PROMPT+"\n"+json.dumps(context,ensure_ascii=False),
                         capture_output=True,text=True,timeout=360)
        if p.returncode or not result.exists():
            raise RuntimeError("模型调用失败，请检查 Codex CLI 登录状态、模型和额度")
        return json.loads(result.read_text())


def grid(round_no):
    window,days=[("5","5"),("20","10"),("60","20")][round_no-1]
    return [dict(title=f"{label} · {window}/{days}",mechanism=label,
                 prediction="等权净收益为正且跑赢持有",rival="仅减少了持仓时间",
                 falsifier="扣费后不能跑赢持有",parent="",change="",
                 rule=dict(trigger=t,window=window,gate="none",days=days))
            for t,label in zip(TRIGGERS,("突破延续","超跌修复","均线上方延续","均线下方修复"))]


def family(r):
    return r["trigger"]+"/"+r["gate"]


def validate(idea,previous,failures):
    if type(idea)!=dict or set(idea)!=set(IDEA["required"]):
        raise ValueError("字段不完整")
    for key in IDEA["required"]:
        if key=="rule":
            continue
        v=idea[key]
        if type(v)!=str or len(v)>200 or (key not in ("parent","change") and not v.strip()):
            raise ValueError("缺少预测或反证，或内容过长")
    r=idea["rule"]
    if (type(r)!=dict or set(r)!=set(SPEC["required"]) or
            any(v not in SPEC["properties"][k]["enum"] for k,v in r.items())):
        raise ValueError("规则超出允许范围")
    if r["window"]=="120" and r["trigger"] in ("above","below") and r["gate"] in ("up","down"):
        raise ValueError("均线条件冲突或冗余")
    if r in previous:
        raise ValueError("规则完全重复")
    if failures:
        old=next((x["rule"] for x in failures if x["id"]==idea["parent"]),None)
        if not old or not idea["change"].strip() or family(old)==family(r):
            raise ValueError("未引用失败或只调整了参数")
        return {k:[old[k],r[k]] for k in r if old[k]!=r[k]}
    if idea["parent"] or idea["change"]:
        raise ValueError("无依据的失败引用")
    return {}


def trigger(b,i,r):
    n=int(r["window"])
    c=b[i].close
    t=r["trigger"]
    if t=="breakout":
        return c>max(x.high for x in b[i-n:i])
    if t=="washout":
        return c<min(x.low for x in b[i-n:i])
    if t in ("above","below"):
        mean=sum(x.close for x in b[i-n+1:i+1])/n
        return c>mean if t=="above" else c<mean
    return c>b[i-n].close*1.02 if t=="gain" else c<b[i-n].close*.98


def gate(b,i,g):
    x=b[i]
    if g=="none":
        return True
    if g in ("up","down"):
        avg=sum(y.close for y in b[i-119:i+1])/120
        return x.close>avg if g=="up" else x.close<avg
    if g in ("loud","quiet"):
        avg=sum(y.volume for y in b[i-20:i])/20
        return x.volume>1.2*avg if g=="loud" else x.volume<.8*avg
    if g in ("calm","turbulent"):
        changes=[abs(b[j].close/b[j-1].close-1) for j in range(i-39,i+1)]
        short,long=sum(changes[-5:])/5,sum(changes)/40
        return short<long if g=="calm" else short>long
    if x.high==x.low:
        return False
    pos=(x.close-x.low)/(x.high-x.low)
    return pos>=.75 if g=="strong" else pos<=.25


def schedule(b,start,end,r,delay=0):
    if start<121+delay or end>len(b) or start>=end:
        raise ValueError("预热或时间范围异常")
    entries,exits=[False]*len(b),[False]*len(b)
    sell=None
    for j in range(start,end):
        i=j-1-delay
        if sell==j:
            exits[j-1]=True
            sell=None
        elif sell is None and trigger(b,i,r) and gate(b,i,r["gate"]):
            entries[j-1]=True
            sell=j+int(r["days"])
    return dict(entries=entries,exits=exits)
