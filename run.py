"""Single entry point. No network or model access on import."""
import argparse
from pathlib import Path
import runpy
import sys
import unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT/"core"))


def main():
    parser=argparse.ArgumentParser(description="Strategy Audit · 只做研究")
    sub=parser.add_subparsers(dest="action",required=True)
    for key,help_text in (("demo","离线示例"),("test","运行测试"),("study","三批实验，会调用模型"),
                          ("recover","恢复已冻结验证"),("verify","离线复算 V10 并导出"),
                          ("report","从本地结果导出表格"),("h01","离线均线对照")):
        sub.add_parser(key,help=help_text)
    sub.add_parser("memory",help="按批次、编号或规则查询长期记忆").add_argument("key",nargs="?")
    for key in ("refresh","status","quality"):
        sub.add_parser(key,help="按共同交易日下载或核验快照").add_argument("date",nargs="?")
    from foundation.commands import ACTIONS,HISTORY
    hub=sub.add_parser("hub",help="V11 数据与研究中心")
    hub.add_argument("task",choices=ACTIONS)
    hub.add_argument("--date",default=HISTORY,help="build 和 verify 的快照截止日")
    gap=sub.add_parser("gap",help="V35 历史预期、公告反应与决策验证")
    gap.add_argument("task",choices=("audit","verify","dashboard","database","lookup"))
    gap.add_argument("--symbol",help="发行人代码")
    gap.add_argument("--as-of",help="只返回严格早于该日的公开记录")
    cloud=sub.add_parser("cloud",help="V34 算力产业季度研究与验证")
    cloud.add_argument("task",choices=("audit","verify","dashboard","roll","forecast"))
    cloud.add_argument("--input",type=Path,help="新增季报、证据和行情 JSON")
    cloud.add_argument("--as-of",help="仅验证该日之前的数据，YYYY-MM-DD")
    chain=sub.add_parser("chain",help="V33 产业传导、反方研究与经营预测")
    chain.add_argument("task",choices=("audit","verify","dashboard"))
    expect=sub.add_parser("expect",help="V32 现金流预测、隐含预期与极端赢家压力测试")
    expect.add_argument("task",choices=("audit","verify","dashboard"))
    compound=sub.add_parser("compound",help="V31 创新转化、再投资、长期复利与 GPT 配对盲测")
    compound.add_argument("task",choices=("audit","verify","dashboard"))
    winner=sub.add_parser("winner",help="V30 长期赢家、产业趋势与卖出时点")
    winner.add_argument("task",choices=("audit","verify","dashboard"))
    change=sub.add_parser("change",help="V29 财报变化、隐含增长与七组对照")
    change.add_argument("task",choices=("audit","verify","export","dashboard"))
    rank=sub.add_parser("rank",help="V28 多因子选股、财报风险与收益归因")
    rank.add_argument("task",choices=("audit","verify","export"))
    decision=sub.add_parser("decision",help="V27 价值陷阱与净收益对照")
    decision.add_argument("task",choices=("audit","verify","export","round","inspect"))
    decision.add_argument("--cik",type=int)
    decision.add_argument("--round",type=int,choices=range(1,11),default=1)
    cycle=sub.add_parser("cycle",help="V26 行业压力与持续掉队研究")
    cycle.add_argument("task",choices=("audit","verify","inspect","trace","export"))
    cycle.add_argument("--acc",help="10-K accession")
    cycle.add_argument("--path",choices=[a+i for a in "DEF" for i in "123"],default="D1")
    cycle.add_argument("--round",type=int,choices=range(1,5),default=4)
    progress=sub.add_parser("progress",help="V25 进化验证、经营归因和随机性检验")
    progress.add_argument("task",choices=("audit","verify","stress","quality","inspect","trace","export","infer"))
    progress.add_argument("--acc",help="10-K accession")
    progress.add_argument("--path",choices=[a+i for a in "CDE" for i in "123"],default="D1")
    progress.add_argument("--round",type=int,choices=range(1,5),default=4)
    learn=sub.add_parser("learn",help="V24 三代学习与五组对照")
    learn.add_argument("task",choices=("prepare","infer","audit","verify","inspect","trace","memory","export"))
    learn.add_argument("--acc",help="10-K accession")
    learn.add_argument("--generation",type=int,choices=(1,2,3),default=3)
    learn.add_argument("--arm",choices=("C","D","E"),default="D")
    manager=sub.add_parser("manager",help="V23 基金经理能力、错误归因与模型对照")
    manager.add_argument("task",choices=("prepare","infer","export","audit","index","inspect","memory"))
    manager.add_argument("--as-of",help="只读此日之前已披露的错误")
    manager.add_argument("--acc",help="10-K accession")
    cognition=sub.add_parser("cognition",help="V22 企业认知、盲评与预测检验")
    cognition.add_argument("task",choices=("weights","prepare","infer","memo","history","run","verify","export","audit","inspect"))
    cognition.add_argument("--cik",type=int,help="SEC issuer identifier")
    cognition.add_argument("--acc",help="10-K accession")
    read=sub.add_parser("reading",help="V21 企业深度研究与论点反证")
    read.add_argument("task",choices=("download","build","rebuild","run","verify","audit","export","inspect"))
    read.add_argument("--ticker",default="AAPL")
    read.add_argument("--as-of",default="2022-12-30")
    earn=sub.add_parser("earning",help="V20 企业盈利预测、风险预警与投资机会成本")
    earn.add_argument("task",choices=("download","build","rebuild","run","verify","audit","export","inspect"))
    earn.add_argument("--ticker",default="AAPL")
    earn.add_argument("--as-of",default="2023-10-31")
    val=sub.add_parser("value",help="V19 企业估值、认知库与跨周期实验")
    val.add_argument("task",choices=("download","build","rebuild","inspect","library","run","verify","audit","export","diagnose"))
    val.add_argument("--ticker",default="AAPL")
    val.add_argument("--as-of",default="2020-08-31")
    iq=sub.add_parser("intelligence",help="V18 机构行为、行业假设和六组对照")
    iq.add_argument("task",choices=("download","build","rebuild","inspect","run","verify","audit","export"))
    iq.add_argument("--cik",type=int,default=1067983)
    iq.add_argument("--as-of",default="2025-12-31")
    sub.add_parser("recovery",help="V17 风险恢复与公开披露研究").add_argument(
        "task",choices=("run","verify","audit","download","learn","recheck","release","export"))
    sub.add_parser("challenger",help="V17 独立模拟基金").add_argument(
        "task",choices=("register","tick","status","feeds","audit","race"))
    mandate=sub.add_parser("mandate",help="V16 主动投资判断与七组对照")
    mandate.add_argument("task",choices=("run","verify","audit","sensitivity","stocks"))
    paper=sub.add_parser("paper",help="V16 独立前瞻模拟基金")
    paper.add_argument("task",choices=("register","tick","status","feeds","audit"))
    frontier=sub.add_parser("frontier",help="V15 动态基准与基金经理能力拆分")
    frontier.add_argument("task",choices=("build","run","report","verify","audit"))
    fund=sub.add_parser("fund",help="V14 组合前沿与五组逐年实验")
    fund.add_argument("task",choices=("build","run","report","verify"))
    evolve=sub.add_parser("evolve",help="V13 历史成分与失败反馈对照")
    evolve.add_argument("task",choices=("build","run","verify"))
    factors=sub.add_parser("factors",help="V12 历史成分、财报与 AI 因子")
    factors.add_argument("task",choices=("build","run","verify"))
    serve=sub.add_parser("serve",help="本地研究台")
    serve.add_argument("--open",action="store_true")
    serve.add_argument("--offline",action="store_true",help="不启动后台行情监控")
    args=parser.parse_args()
    action=args.action
    if action=="gap":
        from gap35.cli import run
        run(args)
        return
    if action=="cloud":
        from cloud34.cli import run
        run(args)
        return
    if action=="chain":
        from chain33.cli import run
        run(args.task)
        return
    if action=="expect":
        from expect32.cli import run
        run(args.task)
        return
    if action=="compound":
        from compound31.cli import run
        run(args.task)
        return
    if action=="winner":
        from winner30.cli import run
        run(args.task)
        return
    if action=="change":
        if args.task=="dashboard":
            from change29.dashboard import build
            build()
            return
        from change29.cli import run
        run(args.task)
        return
    if action=="rank":
        from rank28.cli import run
        run(args.task)
        return
    if action=="decision":
        from decision_report import command
        return command(args)
    if action=="cycle":
        from cycle_report import command
        return command(args)
    if action=="progress":
        from progress_report import command
        return command(args)
    if action=="learn":
        from learning_report import command
        return command(args)
    if action=="manager":
        from evaluation.report import command
        return command(args)
    if action=="cognition":
        from cognition import analyst,archive,panel,study,report
        if args.task=="weights":
            analyst.weights(True)
        elif args.task=="prepare":
            archive.build()
            panel.prepare()
            study.protocol()
        elif args.task=="history":
            import json
            if not args.cik:
                parser.error("history requires --cik")
            print(json.dumps(report.history(args.cik),indent=2))
        elif args.task=="memo":
            from cognition import memo
            memo.prepare(args.acc)
        elif args.task=="infer":
            import subprocess
            study.protocol(True)
            python=archive.HOME/"env/bin/python"
            subprocess.run([str(python) if python.is_file() else sys.executable,str(analyst.HERE/"analyst.py")],check=True)
        elif args.task in ("run","verify"):
            if args.task=="verify":
                panel.prepare(True)
            study.run(args.task=="verify")
        elif args.task=="inspect":
            import json
            print(json.dumps(report.inspect(args.acc),ensure_ascii=False,indent=2))
        else:
            getattr(report,args.task)()
        return
    if action=="reading":
        import json
        from reading import sources,mirror,index,study
        if args.task=="download":
            from evolution.sources import archive
            from foundation import ingest
            from portfolio.data import FRED
            from value.panel import RATES
            archive(True)
            if not RATES.exists():
                RATES.parent.mkdir(parents=True,exist_ok=True)
                ingest.market.atomic_save(RATES,ingest.get(FRED))
            sources.annual(True)
            mirror.archive()
        elif args.task in ("build","rebuild"):
            from earning import accounts,panel
            from value import accounts as prev,panel as archive
            verify=args.task=="rebuild"
            if not (prev.HOME/"panel.json").exists():
                prev.build(verify)
                archive.build(verify)
            if not (accounts.HOME/"predictions.json").exists():
                accounts.build(verify)
                panel.build(verify)
            index.build(verify)
        elif args.task in ("run","verify"):
            study.run(args.task=="verify")
        else:
            from reading import report
            if args.task=="inspect":
                print(json.dumps(report.inspect(args.ticker.upper(),args.as_of),ensure_ascii=False,indent=2))
            else:
                getattr(report,args.task)()
        return
    if action=="earning" and args.task!="download":
        from earning import accounts,panel,study
        if args.task in ("build","rebuild"):
            from value import accounts as prev,panel as archive
            verify=args.task=="rebuild"
            if not (prev.HOME/"panel.json").exists():
                prev.build(verify)
                archive.build(verify)
            accounts.build(verify)
            panel.build(verify)
        elif args.task in ("run","verify"):
            study.run(args.task=="verify")
        else:
            from earning import report
            if args.task=="inspect":
                import json
                print(json.dumps(report.inspect(args.ticker.upper(),args.as_of),ensure_ascii=False,indent=2))
            else:
                getattr(report,args.task)()
        return
    if action in ("value","earning"):
        import json
        from value import accounts,panel,library,study
        if args.task=="download":
            from evolution.sources import archive
            from foundation import ingest
            from portfolio.data import FRED
            archive(True)
            if not panel.RATES.exists():
                panel.RATES.parent.mkdir(parents=True,exist_ok=True)
                ingest.market.atomic_save(panel.RATES,ingest.get(FRED))
        elif args.task in ("build","rebuild"):
            accounts.build(args.task=="rebuild")
            panel.build(args.task=="rebuild")
        elif args.task in ("inspect","library"):
            result=library.CARDS if args.task=="library" else library.inspect(args.ticker.upper(),args.as_of)
            print(json.dumps(result,ensure_ascii=False,indent=2))
        elif args.task in ("run","verify"):
            study.run(args.task=="verify")
        else:
            from value import report
            getattr(report,args.task)()
        return
    if action=="intelligence":
        import json
        from intelligence import sources,accounts,holdings,panel,database,study,public
        if args.task=="download":
            from evolution.sources import download
            from recovery.study import macro
            panel.policy_data(True)
            macro(True)
            download()
            sources.archive(True)
        elif args.task in ("build","rebuild"):
            check=args.task=="rebuild"
            accounts.build(check)
            holdings.build(check)
            if not check:
                database.build()
        elif args.task=="inspect":
            print(json.dumps(database.inspect(args.cik,args.as_of),ensure_ascii=False))
        elif args.task in ("audit","export"):
            (public.audit if args.task=="audit" else public.export)()
        else:
            study.run(args.task=="verify")
        return
    if action=="recovery":
        from recovery import study
        if args.task=="audit":
            from recovery.contest import audit
            audit()
        elif args.task=="release":
            from recovery.release import run
            run()
        elif args.task=="export":
            from recovery.export import publish
            publish()
        elif args.task=="download":
            from recovery.disclosure_data import manifest
            print(manifest(True))
        elif args.task in ("learn","recheck"):
            from recovery.mentors import run
            run(args.task=="recheck")
        else:
            study.run(args.task=="verify")
        return
    if action=="challenger":
        if args.task=="race":
            import json
            from recovery.contest import race
            print(json.dumps(race()))
        else:
            from recovery import paper
            from mandate import resilient
            resilient.run(paper,args.task)
        return
    if action=="mandate":
        if args.task=="stocks":
            from mandate.stocks import run
            run()
            return
        if args.task=="sensitivity":
            from mandate.sensitivity import run
            run()
            return
        from mandate import study
        if args.task=="audit":
            study.audit()
        else:
            study.run(args.task=="verify")
        return
    if action=="paper":
        from mandate import paper
        from mandate import resilient
        resilient.run(paper,args.task)
        return
    if action=="frontier":
        if args.task=="audit":
            from frontier.public import audit
            audit()
            return
        from frontier.report import run
        run(args.task)
        return
    if action=="fund":
        from portfolio import report, diagnostics
        report.run(args.task)
        if args.task!="build":
            diagnostics.compare()
        return
    if action=="evolve":
        from evolution.study import run
        run(args.task)
        return
    if action=="factors":
        from factors.study import run
        run(args.task)
        return
    if action=="hub":
        from foundation.commands import run
        run(args.task,args.date)
        return
    if action=="memory":
        from v10 import journal
        journal.main(args.key)
        return
    if action=="test":
        suite=unittest.defaultTestLoader.discover(str(ROOT/"tests"))
        if not suite.countTestCases():
            raise RuntimeError("未找到测试")
        raise SystemExit(not unittest.TextTestRunner().run(suite).wasSuccessful())
    if action in ("refresh","status","quality"):
        from v10 import feeds
        if action=="refresh":
            feeds.refresh(args.date or feeds.CUTOFF)
        else:
            panels=sorted(p.parent.name for p in feeds.BASE.glob("*/manifest.json"))
            end=args.date or (panels[-1] if panels else feeds.CUTOFF)
            if action=="quality":
                from v10 import quality
                quality.export(end)
            else:
                feeds.status(end)
        return
    if action in ("study","verify","recover","report"):
        from v10 import study, reports
        if action!="report":
            study.main("run" if action=="study" else action)
        reports.export()
        return
    script,argv={"serve":("server",["--open"] if getattr(args,"open",False) else []),
                 "demo":("audit",["--demo"]),"h01":("lab_report",["--h01"])}[action]
    if action=="serve" and args.offline:
        argv.append("--offline")
    sys.argv=[script+".py",*argv]
    runpy.run_path(str(ROOT/"core"/sys.argv[0]),run_name="__main__")


if __name__=="__main__":
    main()
