"""Strict replication gates. These checks run before any exploratory scenarios."""
import calendar
import re
from datetime import date

import diagnostics
from market import DailyBar, capital


class Skip(ValueError):
    def __init__(self, phase, reason):
        self.phase = phase
        super().__init__(reason)


def require(condition, phase, reason):
    if not condition:
        raise Skip(phase, reason)


def cited_date(iso, quote):
    d = date.fromisoformat(iso)
    month = calendar.month_name[d.month]
    name = rf"(?:{month[:3]}(?:{month[3:]})?|{month})\.?"
    numeric = rf"{d.year}[-/.年]0?{d.month}[-/.月]0?{d.day}日?"
    english = rf"(?:0?{d.day}\s+{name}|{name}\s+0?{d.day}),?\s+{d.year}"
    return re.search(rf"(?<!\d)(?:{numeric}|{english})(?!\d)", quote, re.I)


def cited_cost(bps, quote):
    for value, unit in re.findall(r"(?<![\d.+-])(\d+(?:\.\d+)?)\s*(%|bps?\b|基点)", quote, re.I):
        if abs(float(value)*(100 if unit == "%" else 1) - bps) < 1e-8:
            return True
    return bps == 0 and re.search(r"\b(?:zero|no) fees?\b|免手续费|零手续费",quote,re.I)


def primary_claim(rule):
    checks = diagnostics.claim_checks(rule)
    quotes = "\n".join(rule["claim_evidence"]).lower().replace("−","-").replace("％","%")
    require(rule["claim_trades"] > 0 and rule["claim_pct"] != -999, "claims",
            "缺少同一策略的累计净收益或正数平仓笔数")
    require(all(checks.values()), "claims", "原文收益或平仓笔数与提取值不符")
    require(re.search(r"returns?|profit|made|earned|p&l|roi|回报|收益|盈亏|利润",quotes)
            and re.search(r"\b(?:trades?|closed|round trips?)\b|交易|平仓|笔",quotes),
            "claims", "对照引文未说明收益与交易笔数的含义")
    count = str(rule["claim_trades"])
    normal = re.sub(r"(?<=\d),(?=\d{3}\b)", "", quotes)
    table_match = False
    if "total trades" in normal and not re.search(r"closed trades|\d+\s+closed\b|round trips?", normal):
        # Plain 'Total Trades' can include open trades. Check W/L counts in the
        # same strategy column, never copy the neighboring benchmark's number.
        totals = re.search(r"total trades\s*[:|]?\s*(\d+(?:[ \t|]+\d+)*)", normal)
        profits = re.search(r"total return\s*[:|]?\s*((?:[+-]?\d+(?:\.\d+)?%[ \t|]*)+)", normal)
        pairs = re.findall(r"(\d+)\s*(?:won|wins?|w)\s*[/,]\s*(\d+)\s*(?:lost|losses|l)\b", normal)
        require(totals and profits and pairs, "claims", "总交易数缺少同列净收益与胜负笔数")
        for n, pct, (wins, losses) in zip(re.findall(r"\d+",totals[1]),
                re.findall(r"[+-]?\d+(?:\.\d+)?",profits[1]),pairs):
            if n == count and int(n) == int(wins)+int(losses) and float(pct) == rule["claim_pct"]:
                table_match = True
        require(table_match, "claims", "同列胜负笔数之和或收益与声称值不匹配")
    require(table_match or re.search(rf"(?<![\d.,+-]){count}\s*(?:笔|trades?\b|closed\b|round trips?\b)",normal)
            or re.search(rf"(?:trades?|closed|交易次数|交易数|平仓笔数|笔数)\s*[:：=]?\s*{count}(?![\d.]|\s*%)",normal),
            "claims","交易笔数缺少可对应的文字或列标题")
    # A matching number alone can also be a win rate, drawdown or annualized return.
    amounts = list(re.finditer(r"(?<![\d.+-])([+-]?\d+(?:\.\d+)?)\s*%", quotes))
    bad = r"win rate|drawdown|annualized|cagr|benchmark|buy and hold|胜率|回撤|年化|基准|买入并持有"
    matches = [m for m in amounts if float(m[1]) == rule["claim_pct"]]
    require(any(not re.search(rf"(?:{bad})[^%\n]{{0,16}}\s*$", quotes[:m.start()].rstrip())
                for m in matches), "claims", "收益可能来自胜率、回撤、基准或年化指标")
    # For a vertical multi-column report match the return and closed count in the same column.
    closed = re.findall(r"(?<!\d)(\d+)\s+closed\b",quotes)
    if len(closed)>1 and len(amounts)>=len(closed):
        require(any(float(amounts[i][1])==rule["claim_pct"] and int(t)==rule["claim_trades"]
                    for i,t in enumerate(closed)), "claims", "表格收益和笔数不属于同一列")


def eligibility(rule):
    proof = rule["proof"]
    require(not proof["blockers"],"rules","原文有未解决的关键缺口")
    require(not rule["inferred_dates"] and "-" not in (rule["start"],rule["end"])
            and rule["start"]<=rule["end"],"dates","起止日期缺失、依靠推断或顺序无效")
    require(rule["market"] in ("spot","perp","us","cn") and rule["fee_bps"]>=0, "market","市场或单边成本未明确")
    require(rule["market"]!="perp" or rule["funding"]!="unknown","market","永续资金费口径未说明")
    require(not rule["trailing_pct"] and not rule["rebound_pct"], "rules","小时跟踪假设无法核对原文成交路径")
    primary_claim(rule)
    text={k:"\n".join(v).lower().replace("％","%") for k,v in proof.items()}
    require(all(text[k].strip() for k in ("entry","exit","market","dates","costs")),
            "evidence","缺少入场、退出、市场、区间或费用的逐字引文")
    timing = text["entry"]+"\n"+text["exit"]
    require(not re.search(r"(?:market order|buy|sell|fill(?:ed)?|execute[ds]?) at (?:the |that |same )?close\b"
                          r"|收盘价(?:买入|卖出|成交)|收盘即成交",timing),
            "rules","原文明示按信号收盘价成交，与次期开盘口径不同")
    market=text["market"]
    period={"1h":r"\b1[- ]?h(?:our)?s?\b|\bhourly\b|1\s*小时",
            "4h":r"\b4[- ]?h(?:our)?s?\b|4\s*小时",
            "1d":r"\bdaily\b|\b1[- ]?d(?:ay)?\b|日线|每日|每天"}[rule["interval"]]
    segment=r"\bspot\b|现货" if rule["market"]=="spot" else r"\bperp(?:etual)?s?\b|永续"
    asset=rule["symbol"][:3].lower()
    if rule["market"] in ("cn","us"):
        cn = rule["market"]=="cn"
        code = re.escape(rule["symbol"].lower())
        adjusted = r"前复权|\bqfq\b" if cn else r"\badjusted\b|adj[ .]+close|auto_adjust\s*=\s*true|复权"
        require(rule["side"]=="long" and rule["interval"]=="1d" and re.search(period, market)
                and re.search(rf"(?<![a-z0-9])(?:sh|sz)?{code}(?![a-z0-9])", market)
                and re.search(adjusted, market) and not re.search(r"不复权|未复权|unadjusted|非复权", market),
                "evidence","股票代码、交易周期或复权口径未获证实")
        if cn:
            if rule["symbol"]=="000001":
                require(re.search(r"平安银行|sz[. ]?000001|000001\.sz",market),"market","000001 标的不明确")
            capital(rule)
    else:
        require(re.search(r"binance|币安",market) and re.search(segment,market)
                and re.search(asset+r"[\s/_-]*usdt",market) and re.search(period,market),
                "evidence","市场引文无法同时核对交易所、标的、市场类型和周期")
    require(all(cited_date(rule[k],text["dates"]) for k in ("start","end")),
            "dates","日期引文未覆盖两个完整日期")
    require(cited_cost(rule["fee_bps"],text["costs"]), "evidence","未找到与原文一致的单边成本")
    if rule["market"]=="perp":
        require(re.search(r"funding|资金费",text["costs"]), "evidence","未找到资金费口径引文")
        excluded = re.search(r"(?:leave out|without|exclud\w*|no|omit\w*|not includ\w*)\s+(?:\w+\s+)?funding"
                             r"|funding (?:is )?(?:not included|excluded)|neither pays nor receives funding"
                             r"|(?:不计入?|未计入?|不含|排除|扣除前|忽略)资金费",text["costs"])
        require(bool(excluded)==(rule["funding"]=="exclude"), "evidence","资金费处理与引文未能相互印证")
    for key in ("entry","exit"):
        conditions=rule[key]+(rule["setup"] if key=="entry" else [])
        for cond in conditions:
            for n in (cond["period"],cond["other"]):
                if n>1:
                    require(re.search(rf"(?<!\d){n}(?!\d)",text[key]),"evidence",
                            "入场或退出引文未覆盖指标周期")


def coverage(rule, bars):
    start, end = rule["start"],rule["end"]
    if bars and isinstance(bars[0], DailyBar):
        require(rule["interval"]=="1d" and rule["market"] in ("spot","us","cn"),
                "data","日线不能代替小时数据")
        earliest = bars[0].time[:10]
        if earliest=="2020-01-02" and rule["market"]=="cn":
            earliest="2020-01-01"
        require(earliest<=start<=end<=bars[-1].time[:10], "data","日线未覆盖整个研究区间")
        selected = [b for b in bars if start<=b.time[:10]<=end]
        require(len(selected)>=3,"data","交易日不足")
        if rule["market"]=="spot":
            require(len(selected)==(date.fromisoformat(end)-date.fromisoformat(start)).days+1,
                    "data","原生日线不连续")
        return
    hours = 24*((date.fromisoformat(end)-date.fromisoformat(start)).days+1)
    require(bars and bars[0].time[:10]<=start and bars[-1].time[:10]>=end,
            "data","快照不覆盖完整原文区间")
    require(sum(start<=b.time[:10]<=end for b in bars)==hours,
            "data","原文区间内小时行情有缺口，不补价或缩短区间")
    if rule["market"]=="spot" and rule["interval"]!="1d":
        require(start>"2023-03-24","data","缺少所需连续现货小时历史")


def compare(rule, stats):
    require(stats["trades"]>0,"comparison","重算未产生完整平仓")
    diff=stats["total"]*100-rule["claim_pct"]
    count=stats["trades"]-rule["claim_trades"]
    require(count==0 and abs(diff)<1-1e-10, "comparison",
            f"重算与原文相差 {count:+d} 笔、{diff:+.4f} 个百分点")
