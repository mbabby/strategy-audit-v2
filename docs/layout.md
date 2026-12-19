# 目录与迁移

仓库保留一个 Python 入口。根目录下运行 `python3 run.py -h` 查看命令，双击启动脚本也可打开研究台。

| 目录 | 内容 |
|---|---|
| [V27 换股实验](v27.md) | [选择](../core/decision27.py) · [结算](../core/decision_score.py) · [跨月诊断](../core/decision_offsets.py) · [缺报核对](../core/missing27.py) · [离线审计](../core/decision_report.py) |
| [cycle26](../cycle26/) | V26 财报口径、行业压力分类、四轮反馈和独立复验。[证据研究](../core/cycle_text.py) · [复算与展示](../core/cycle_report.py) · [独立重算](../tests/replay_cycle.py) |
| [progress25](../progress25/) | V25 主体隔离、财报分解、三条路径与独立复验。复算、压力测试和界面数据见 [progress_report.py](../core/progress_report.py) |
| [apprentice](../apprentice/) | V24 样本隔离、三代候选、反馈对照与留出评分。复核接口见 [learning_report.py](../core/learning_report.py) |
| [extras](../extras/) | RD-Agent、Vibe-Trading、Qlib 的移植片段、许可及可选 V19 同日截面校验 |
| [evaluation](../evaluation/) | V23 统一评价、盲测协议、回放、错误归因、失败记忆与经理仪表盘数据 |
| [cognition](../cognition/) | V22 经营指引、离线语言模型、双向盲评、下一财年预测和误差复算 |
| [reading](../reading/) | V21 财报正文、经营变化、竞争和技术替代、可证伪论点与 V19 长期对照 |
| [earning](../earning/) | V20 现金流预测、风险预警、失败样本与主动配置实验 |
| [value](../value/) | V19 估值引擎、投资者认知卡、等待与跨周期检验 |
| [intelligence](../intelligence/) | V18 机构行为库、年报与宏观政策、行业假设和六组逐年对照 |
| [recovery](../recovery/) | V17 每日风险检查、反弹复盘、机构申报研究与独立模拟账本 |
| [mandate](../mandate/) | V16 主动投资判断、随机时机检验、前瞻登记与模拟记账 |
| [frontier](../frontier/) | V15 多资产动态基准、风险匹配、四项决策归因和公开快照校验 |
| [portfolio](../portfolio/) | V14 日度账本、组合评价、模型搜索、滚动实验及事后诊断 |
| [evolution](../evolution/) | V13 历史成分与行情、申报对照、跨代学习和留出期审计 |
| [factors](../factors/) | V12 历史股票池、财报申报日期、异常扫描、AI 提案和冻结复算 |
| [foundation](../foundation/) | V11 全量行情、日更核验、宏观实验、失败检索和前瞻模拟 |
| [v10](../v10/) | feeds 获取快照，quality 核对重叠行情，study 编排实验，journal 查阅记忆，evaluate 执行评审，reports 汇总导出 |
| [core](../core/) | 文章、源码、论文、旧实验、回测引擎和本地服务器，保留历史引擎的相对文件关系 |
| [web](../web/) | 研究台 HTML、JS 和共用样式。归档报告依赖的 style.css 保留在 core |
| [tests](../tests/) | 各版本回归测试和独立持仓复核 |
| [docs](./) | 数据说明、实验设计与公开汇总 |
| [assets](../assets/) | GitHub 首页图表 |

## 已有本机研究记录

建议按版本分开保留本地目录，先备份，避免在有同名实验的目录直接合并。全新安装无需迁移。只使用自己信任的历史归档。

| 原路径 | 新路径 |
|---|---|
| runs/ | core/runs/ |
| data/ | core/data/ |
| snapshots/us_*、snapshots/cn_*、snapshots/equities.json | core/snapshots/ 下的同名文件 |
| python3 server.py --open | python3 run.py serve --open |
| python3 audit.py --demo | python3 run.py demo |
| python3 lab.py verify | python3 core/lab.py verify |
| python3 research_export.py | python3 core/research_export.py |
| python3 -m unittest -q | python3 run.py test |

其他旧版脚本从 core 目录执行。已有压缩复核包继续按包内说明独立运行。新目录中的 core/runs、core/data 和非公开证券快照由 Git 忽略。请勿强制上传这些目录。
