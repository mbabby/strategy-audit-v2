<p><img src="assets/v35.svg" width="100%" alt="V35 预期差与财报反应"></p>

<p align="center"><a href="https://github.com/mbabby/strategy-audit-v2/tree/v35.0.0"><b>V35.0.0</b></a>　·　<a href="#start">快速开始</a>　·　<a href="docs/v35.md">预期差</a>　·　<a href="docs/v34.md">算力季报</a>　·　<a href="docs/v33.md">产业传导</a>　·　<a href="docs/v32.md">企业与价格</a>　·　<a href="docs/v31.md">复利与配对</a>　·　<a href="docs/v30.md">长期赢家</a>　·　<a href="docs/v30-papers.md">11 篇研究</a>　·　<a href="docs/v29.md">财报变化</a>　·　<a href="docs/v28.md">收益归因</a>　·　<a href="docs/v27.md">净收益实验</a>　·　<a href="docs/v27-comparison.md">同类平台</a>　·　<a href="docs/v26.md">行业认知</a>　·　<a href="docs/v26-assessment.md">项目评估</a>　·　<a href="docs/v25.md">进化验证</a>　·　<a href="docs/v24.md">失败学习</a>　·　<a href="docs/v23.md">经理能力</a>　·　<a href="docs/v22.md">预测验证</a>　·　<a href="docs/v21.md">财报深读</a>　·　<a href="docs/v20.md">盈利预测</a>　·　<a href="docs/v19.md">企业估值</a>　·　<a href="docs/v18.md">机构研究</a>　·　<a href="docs/v17.md">风险恢复</a>　·　<a href="docs/v16.md">主动决策</a>　·　<a href="docs/v15.md">动态基准</a>　·　<a href="docs/v14.md">组合研究</a>　·　<a href="docs/v13.md">因子进化</a>　·　<a href="docs/v12.md">因子研究</a>　·　<a href="docs/foundation.md">数据中心</a>　·　<a href="docs/v11.md">逐年研究</a>　·　<a href="docs/layout.md">目录与迁移</a>　·　<a href="docs/guide-v8.md">文章复核</a></p>

**Strategy Audit** 从交易文章、论文、公开代码和 AI 假设出发，核对数据、复算交易、记录失败，并将新登记的观察与历史探索分开保存。只做研究，无交易账户接入。

## V35 · 看对营收，能买对股票吗？

**财报营收超过一致预期的 51 场中，只有 22 场在公告前一日至后一日跑赢 SPY。** GPT‑6.3 综合组只触发两笔买入，两次都预判对了营收方向，持有至公告后第 20 个交易日均跑输 SPY。

四家企业、14 轮、53 场可比财报。营收平均绝对百分比误差从分析师公开预期的 3.416% 降至综合组的 1.808%，用过去最多四场的偏差做简单修正也能降至 1.845%。综合组扣费后事件窗口平均收益 0.72%，同期 SPY 为 1.65%。继续研究，暂停将综合评分用于主动选股。

[实验报告](docs/v35.md) · [历史预期与复算](docs/v35-method.md) · [独立复算](tests/replay_gap.py) · 运行 `python3 run.py gap dashboard` 查看逐场预测及价格反应。

## V34 · 更准的营收预测能换来超额收益吗？

**算力产业深研组在 14 季中有 13 季预测营收更准，选股却只有 6 季跑赢同池等权。** 在固定的 8 家企业中，深研组合每季平均落后等权 2.15 个百分点。维持研究用途。

GPT‑6.3 的营收增速预测误差从 14.56 降到 9.23 个百分点。只加入产品角色就降到 10.48 点。已单独登记 2026 年 12 月的前瞻预测，等待新财报与公司指引对照。

[实验报告](docs/v34.md) · [数据和滚动核验](docs/v34-method.md) · [独立复算](tests/replay_cloud.py) · 运行 `python3 run.py cloud dashboard` 查看季度研究台。

## V33 · 下游扩产，能提前选出受益企业吗？

**十期回测里，GPT 正反合并组合 6 次跑赢 SPY，3 次跑赢同产业候选等权。** 扣除交易成本和假设研究预算后，合并组几何年化 26.21%，同池等权 26.97%。尚未证实产业研究带来持续超额收益。

四个产业、63 家企业、160 批独立作答。227 条可核验预测中，加入产业数据后，营收增速平均绝对误差从 11.99 变为 12.01 个百分点。算力与数据中心单独改善 0.83 个百分点，值得继续验证。

[对照实验](docs/v33.md) · [四条传导假说及反例](docs/v33-evidence.md) · [独立复算](tests/replay_chain.py) · 运行 `python3 run.py chain dashboard` 查看每年预测、反方检验条件与持仓。

## V32 · 企业很好，价格合适吗？

**预先排除英伟达后，GPT 直接选股五年领先 SPY 10.60 个百分点，7 个起点只赢了 1 个。** 仅将 STRL 仓位换成同期 SPY，结果变为落后 50.69 个百分点。主检验的三年组合落后指数 17.16 个百分点。

288 家企业各参加一个建仓年份。GPT‑6.3 Astra 完成 54 批匿名预测。244 家有完整的后三期年报，模型预测误差略有下降，尚无证据支持持续超额收益。继续离线研究。

[研究报告](docs/v32.md) · [产业与技术案例](docs/v32-industry.md) · [退出复核](docs/v32-exits.md) · [独立复算](tests/replay_expect.py) · 运行 `python3 run.py expect dashboard` 逐公司核对预测与结果。

## V31 · 能提前发现值得持有五年的企业吗？

**GPT 五年组合平均领先 SPY 13.06 个百分点，7 个建仓年份中赢了 3 个。** 将 NVDA 仓位替换成同期 SPY 后，平均落后 13.35 个百分点。三年组合平均落后 5.32 个百分点。维持离线研究。

在按结局配对的盲测中，GPT 从 56 对赢家与后来申报破产或接管的企业中选对 41 对，简单财务规则选对 43 对。面对三年三倍与腰斩的股票，GPT 选对 30 / 58。组合另用 180 次二选一，候选只按当时可得的财务和价格指标生成。

[研究方法与结果](docs/v31.md) · [仓位与压力测试](docs/v31-report.json) · [独立复算](tests/replay_compound.py) · 运行 `python3 run.py compound dashboard` 生成离线复核页。

## V30 · 找到赢家之后，什么时候卖？

**五年组合中，翻倍后卖出有 182 / 324 次改善收益，整段平均却少赚 6.85 个百分点。** 少数错卖造成的损失超过多数成功卖出的收益。经营与价格同时恶化再卖，三年相对持有少赚 0.18 个百分点，五年多赚 0.58 个百分点。

覆盖 459 家历史成分企业。完整模型三年达标 31 个仓位，来自 11 家公司。产业和技术信号未持续提高命中率。五年只有两个互不重叠的完整窗口，另有 42 个仓位退出价值未核实。研究结果不触发自动交易。

[选股、持有与退出实验](docs/v30.md) · [11 篇研究笔记](docs/v30-papers.md) · [独立复算](tests/replay_winner.py) · 运行 `python3 run.py winner dashboard` 生成离线复核页。

## V29 · 读懂财报变化，能改善选股吗？

**建议保留经营预警研究，暂停 GPT 自动换股。** 七组对照覆盖 144 个起始月，另设纯估值对照。每期持有 12 个月并扣除买卖费用和研究预算。传统量化平均净收益 14.27%，GPT 加反向估值 14.18%。两者差值的区块重采样范围跨零。

GPT‑6.3 Astra 对比了 520 组连续年报。独立留出企业里有 192 家可检验，现金流下滑预测的排序 AUC 为 0.592。避开旧持有期的 13 个起点中，组合落后传统量化 2.33 个百分点，期间只有两个非重叠年度。

[结果与投入判断](docs/v29.md) · [方法与数据](docs/v29-method.md) · [独立复算](tests/replay_change.py) · 运行 `python3 run.py change dashboard` 生成离线换股复核页。

## V28 · 换股收益集中在哪里？

**在 120 个滚动起点上，V27 纯量化相对 V19 平均多赚 1.48 个百分点。** 若取消贡献前五家企业的换入、保留原股，优势缩至 0.20 个百分点。六因子组在同一压力测试下从领先 0.87 变成落后 0.50 个百分点。起始月重叠，每次持有 12 个月。

十个非重叠年度中，GPT‑6.3 Astra 只标记财报风险，六因子组扣费后平均净收益从 10.48% 升到 11.93%，仍略低于 V27 纯量化的 12.03%。随机重排风险标签 10,000 次，743 次达到或超过实际增益。后移样本尚未验证 GPT，维持研究状态。

[归因、消融与后移检验](docs/v28.md) · [逐项研究台账](docs/v28-summary.json) · [独立复算](tests/replay_rank.py)

## V27 · 让 GPT 决定是否换股，值得吗？

**本轮不值得。** 在 10 个不重叠的 12 个月中，GPT‑6.3 Astra 两次独立评审只放行 40 对候选中的 5 对。相对纯量化，少遇到一次大额相对亏损，平均每期少赚 1.52 个百分点。即使研究免费，仍少 1.40 个百分点。

| 2013 年 12 月至 2023 年 12 月 | 仅扣交易摩擦 | 再扣研究预算 | 陷阱次数 / 200 |
|---|---:|---:|---:|
| A　V19 质量估值 | 12.68% | 10.52% | 22 |
| B　加传统量化筛查 | 14.31% | 12.03% | 23 |
| C　加量化与 GPT 审核 | 12.91% | 10.51% | 22 |

每年固定本金 100 万元、研究支出 2.16 / 2.28 / 2.40 万元的情景均值，非实盘收益。B 相对 A 的差值区间跨零。116 家缺报企业另行追踪，12 家补齐可比结果，3 家仅作估算，101 家仍缺可比结果。没有把并购或退市直接算成亏损。

[十轮结果与限制](docs/v27.md) · [116 家证据索引](docs/v27-events.json) · [外部平台比较](docs/v27-comparison.md) · [独立复算](tests/replay_decision.py) · [本机换股验证](http://127.0.0.1:18791/decision)

## V26 · 经营承压之后，谁会恢复？

**有一定区分能力，四轮学习没有带来增益。** GPT‑6.3 Astra 覆盖八个行业组。400 家留出企业中，103 家连续恢复，83 家持续落后，98 家结果混合，116 家无法判定。观察第 2、3 年的经营表现，尚不能识别竞争优势是否永久丧失。

| 方法 | 三类概率误差 ↓ | 恢复与掉队的排序 AUC ↑ |
|---|---:|---:|
| 行业历史频率 | 0.6954 | 0.5993 |
| GPT 只用公司财务 | 0.6235 | 0.7437 |
| GPT 加行业信息 | **0.6159** | 0.7709 |
| 真实反馈、错配反馈、隐藏反馈各组 | 0.6159 | 0.7709 |
| 补充线性对照 | 0.6393 | **0.8452** |

三种反馈均未产生通过独立复验的规则，正式预测全部回退到行业组原预测。行业信息只在 4 个行业组降低误差。两端排序不含混合结果。所有结论限于历史样本，未改变 V16、V17、V19。

[实验与实例](docs/v26.md) · [方法与复核](docs/v26-methods.md) · [项目价值与成本](docs/v26-assessment.md) · [独立重算](tests/replay_cycle.py) · [本机查看 400 家](http://127.0.0.1:18791/cycle)

## V25 · AI 越学越准，还是碰巧猜对？

**没有观察到稳定加速或准确度提升。** GPT‑6.3 Astra 对比误差学习、经济归因和打乱归因。每种学习方式三条路径，每条四轮。240 家开发公司与 240 家留出公司完全隔离，220 家留出公司有可比结果。72 条提案中有 25 种不同操作。36 次选优，13 次通过初筛，9 次在复验中方向一致，0 次通过统计门槛。

真实经济归因有两条路径后期表现改善，但四轮候选的平均误差都高于直接预测。22 次复验因受影响公司太少，即使全部改善也无法过关。另发现 6 家留出企业有多种收入口径，原成绩与单独的敏感性检查一起保留。只做企业研究，V16、V17 和 V19 不变。

[结果与失败案例](docs/v25.md) · [协议与复核](docs/v25-methods.md) · [传统量化框架 Top 10](docs/v25-github.md) · [独立计算](tests/replay_progress.py) · [本机进化验证](http://127.0.0.1:18791/progress)

## V24 · 真实反馈能让 AI 预测得更准吗？

**本轮没有观察到改善。** GPT‑6.3 Astra 在三代开发中提出 18 条候选指令，程序保留 5 条。留出 40 家不同公司，39 家有完整结果。四年等权，直接预测误差最低，比纯财务基线低 12.48%。真实反馈组比同预算的屏蔽反馈组高 0.83%，比直接预测高 2.07%，四年只赢屏蔽组一年。

开发期留下的两条真实反馈规则均未进入前瞻研究。V16、V17 和 V19 原样保留。本次检验企业预测，未衡量交易收益。

[完整实验与失败案例](docs/v24.md) · [三个项目如何复用](docs/v24-methods.md) · [独立复算](tests/replay_apprentice.py) · [本机学习实验](http://127.0.0.1:18791/learn)

## V23 · 换模型，还是改研究方法？

**先改研究方法。** GPT‑6.3 Astra 和 GPT‑6.2 Astra 各跑直接预测、强制反证两组。100 家公司中，92 家有完整结果。按十年等权，6.3 相对 6.2 的综合误差平均低 0.0076，强制反证相对直接预测平均高 0.0385。这里只改变一段研究指令，两个方法都能看到正反证据。

表现最好的是 6.3 直接预测，比纯财务基线少 7.81% 误差。预先指定的 6.3 反证组赢了九轮，结果覆盖未达到 95%。保留 V16、V17 模拟基金和 V19 长期对照，继续隔离预测、投资收益与自主学习的验证。

[十轮结果与误差归因](docs/v23.md) · [独立复算](tests/replay_manager.py) · [仪表盘源码](web/manager.js) · [本机打开](http://127.0.0.1:18791/manager)

## V22 · 读财报的大模型能预测得更准吗？

**加入反方有帮助，持续胜过纯财务模型仍缺证据。** 在 240 份年报上运行 480 次本地语言模型分析，独立对照 235 份可核实的后续财报。反方加入后，综合误差在 10 轮中有 7 轮低于单方分析。自适应组对纯财务模型只赢 5 轮。

| 下一财年平均绝对误差（百分点） | 收入增长 | 营业利润率变化 | 自由现金流变化 / 本期资产 |
|---|---:|---:|---:|
| 沿用上期 | 15.27 | 6.66 | 3.29 |
| 纯财务模型 | 13.33 | 6.52 | 3.19 |
| 加入正反两方 | 13.34 | 6.51 | 3.19 |
| V22 自适应 | 13.43 | 6.52 | 3.20 |

20 份额外生成的跨年备忘录中，16 份未通过引用检查，已隔离。V19 继续作为投资收益对照。V22 只检验企业预测。

[十轮研究报告](docs/v22.md) · [逐条预测](docs/v22-predictions.csv) · [管理层指引](docs/v22-guidance.csv) · [递归自我改进设计](docs/v22-rsi.md)

## 读完财报，能比简单模型强吗？

**暂时保留 V19。** V21 阅读年报和季报正文，追踪经营变化、同行和替代风险，为每条投资论点寻找相反证据。每月沿用 V19 选出的 20 只股票，只调整权重，单只最多偏离 2.5 个百分点。

| 平均累计净收益 | 1 个月 | 3 个月 | 12 个月 | 36 个月 |
|---|---:|---:|---:|---:|
| SPY | 0.83% | 2.91% | 13.25% | 47.78% |
| V19 质量估值 | 0.99% | 3.37% | 14.53% | 47.43% |
| V21 财报深读 | 0.98% | 3.29% | 14.59% | 48.15% |
| V21 胜过 V19 的轮数 | 6/10 | 5/10 | 6/10 | 5/10 |

每个期限 120 个起点，持有期重叠，收益未年化。36 个月平均领先 V19 0.72 个百分点，95% 区间为 −1.87 至 +3.17 个百分点。2,884 条可核实的现金流方向判断中，模型命中 50.38%，始终猜增长能命中 57.32%。四个期限均未通过检验。

[研究报告与复算](docs/v21.md) · [财报索引](docs/v21-filings.csv) · [逐条预测](docs/v21-forecasts.csv) · [十轮结果](docs/v21-rounds.csv) · [配对检验](docs/v21-tests.csv)

## 能提前识别现金流恶化，就能跑赢指数吗？

**十轮实验中，四个期限都没有通过检验。** 用历史年报训练下一财年现金流和恶化风险模型。预警组的现金流恶化比例为 40.92%，未预警组为 12.54%。但在最新自由现金流收益率至少 8% 的便宜股中，两组分别是 22.62% 和 22.98%。模型对这类价值陷阱的辨别能力仍然不足。

| 组合 | 1 个月 | 3 个月 | 12 个月 | 36 个月 |
|---|---:|---:|---:|---:|
| SPY | 0.83% | 2.91% | 13.25% | 47.78% |
| V19 质量与估值排序 | 0.99% | 3.37% | 14.53% | 47.43% |
| V20 预测现金流排序 | 0.86% | 2.80% | 10.93% | 31.60% |
| V20 护城河与风险筛选 | 0.85% | 2.74% | 12.23% | 36.68% |
| V20 自适应配置 | 1.00% | 2.96% | 13.23% | 42.38% |

每组 120 批平均累计净收益，未年化，持有期重叠。可用股票月占比从 26.0% 增至 57.4%。三年期后六轮全部持有指数。对无法确认的退出做全损处理后，三年期自适应组降至 39.96%。

[方法和全部对照](docs/v20.md) · [现金流预测核对](docs/v20-forecast-test.csv) · [退市与失败案例](docs/v20-cases.csv) · [十轮决策](docs/v20-rounds.csv) · [事后诊断](docs/v20-diagnostics.csv)

## 等到足够便宜，值得吗？

**自适应折价门槛在四个周期均未通过检验。** 将六位投资者的公开材料整理成 11 张认知卡，按当时披露的年报估算企业价值。每轮只用已到期的结果选择下一轮门槛，分别跟踪 1、3、12、36 个月。

| 组合 | 1 个月 | 3 个月 | 12 个月 | 36 个月 |
|---|---:|---:|---:|---:|
| SPY | 0.83% | 2.91% | 13.25% | 47.78% |
| 质量与估值排序 | 0.99% | 3.37% | 14.53% | 47.43% |
| 固定折价 25% | 0.27% | 0.87% | 4.19% | 9.52% |
| 自适应门槛 | 0.85% | 2.95% | 13.26% | 32.65% |

每组 120 个起点的平均累计净收益，持有期重叠，未年化。36 个月组等待时改持 SPY 后，自适应组升至 44.92%，仍落后直接持有 SPY。这项事后诊断没有改变原实验。历史成分中只有 26% 的股票月能纳入分析，结论限于覆盖样本。

[完整六组与方法](docs/v19.md) · [十轮结果](docs/v19-rounds.csv) · [认知卡与原文](value/library.json) · [等待成本](docs/v19-diagnostics.csv) · [估值反例](docs/v19-calibration.csv)

## 机构持仓、年报和政策能提高收益吗？

**融合组只在十年中的两年超过 V17。** 先按公开日期整理机构持仓，再让模型组合基本面、研发、资本开支、政策关注和宏观条件。每年只用此前已完成的月份选择假设，固定后再看下一年。

| 2016–2025 | 年化净收益 | 最大回撤 |
|---|---:|---:|
| A　动态被动基准 | 10.14% | 27.49% |
| B　V17 风险管理 | 7.44% | 20.30% |
| C　企业基本面 | 7.34% | 20.30% |
| D　机构行为 | 6.97% | 20.29% |
| E　技术、宏观与政策 | 6.83% | 20.68% |
| F　多维融合 | 7.26% | 20.84% |

从 458 份机构申报中核对通过 418 份，130 份在评估期进入信号。新增四组只改变美国股票的行业配置。V16 和 V17 的独立模拟基金继续按原规则运行。

[结论与限制](docs/v18.md) · [方法与复核](docs/v18-methods.md) · [年度收益](docs/v18-annual.csv) · [候选假设](docs/v18-candidates.csv) · [机构汇总](docs/v18-managers.csv) · [逐份申报](docs/v18-filings.csv)

<details><summary>前几版的实验结论</summary>

## 下跌时少亏，反弹时能跟上吗？

**回撤变小了，反弹仍然慢。** 用同样的 18 只 ETF、月度资产选择逻辑和交易成本做十轮逐年对照。V17 在 7 年里超过 V16，尚无持续超额的证据。

| 2016–2025 年 | 年化净收益 | 最大回撤 | 谷底后 63 日平均净收益 |
|---|---:|---:|---:|
| V16 原规则 | 6.78% | 25.84% | 10.10% |
| **V17 每日风险检查** | **7.44%** | **20.30%** | **8.05%** |
| 同一规则只在月初检查 | 8.97% | 19.30% | 11.13% |
| 动态被动基准 | 10.14% | 27.49% | 15.70% |

2016–2025 年，SPY 出现 5 个至少跌 10% 的回撤区间。谷底只用于评分。两只前瞻模拟基金从同一天独立记账，按共同结算日比较。另行核对 11 家机构的 100 份披露，跟踪集中度和权重变化。两只基金均不跟单。

[实验报告与前瞻规则](docs/v17.md) · [年度](docs/v17-annual.csv) · [九组指标](docs/v17-metrics.csv) · [反弹诊断](docs/v17-diagnostic.csv) · [机构研究](docs/v17-mentors.csv) · [披露索引](docs/v17-filings.csv)

## 何时主动，何时继续持有被动组合？

每年重选被动基准，每月用过去 48 个完整月份训练近邻模型。只有预期增益足以覆盖往返成本和不确定性，且满足胜率与风险限制，才把每类资产中最多四分之一的仓位交给主动规则。

| 2016–2025 年 | 年化净收益 | 最大回撤 | 年化双边换手 |
|---|---:|---:|---:|
| AI 按月决策 | 6.778% | 25.84% | 0.90 倍 |
| 同风险控制被动组合 | 6.765% | 25.84% | 0.77 倍 |
| 每月启用主动规则 | 6.483% | 25.37% | 2.08 倍 |
| 原动态基准，未加月度风险调整 | 10.138% | 27.49% | 0.45 倍 |

**持续超额收益未获验证。** 120 个月中只有 6 个月启用主动规则，全部集中在 2022 年。把这 6 个月在当年重新排列，924 种组合中有 883 种净收益更高。模拟基金从登记后开始计值，历史回测不计入前瞻净值。

[实验报告及前瞻登记](docs/v16.md) · [月度决策](docs/v16-decisions.csv) · [逐年收益](docs/v16-annual.csv) · [七组对照](docs/v16-metrics.csv) · [个股辅助检查](docs/v16-stocks.csv)

## AI 能持续跑赢简单配置吗？

覆盖 18 只美国上市 ETF，十年滚动，每年从 81 种简单配置中更新被动基准。AI 与随机搜索各有 10 次提案机会，按同样的风险限制与费用执行。

| 2016–2025 年 | 年化净收益 | 最大回撤 | 年化波动 | 日尾部损失 |
|---|---:|---:|---:|---:|
| AI 经理 | 7.20% | 21.57% | 11.27% | 1.74% |
| 动态被动基准 | 10.14% | 27.49% | 13.21% | 2.06% |
| 训练期风险最接近的前沿组合 | 8.80% | 22.19% | 11.00% | 1.68% |
| 等预算随机搜索 | 4.67% | 22.76% | 8.29% | 1.27% |
| 四类等权，留 20% 现金 | 8.05% | 18.14% | 8.47% | 1.24% |

**持续性检验未通过。** AI 在 2022 和 2025 年超过主基准。固定四类等权组合在收益和三项风险上都优于 AI。锁定 2025 年规则后，2026 年至 12 月 15 日累计净收益为 −1.55%，动态基准为 +2.05%。

[方法、逐年结果及局限](docs/v15.md) · [收益风险表](docs/v15-metrics.csv) · [能力拆分](docs/v15-skills.csv) · [810 组基准记录](docs/v15-frontier.csv) · [月收益](docs/v15-monthly.csv)

## AI 降低回撤，靠选行业还是降仓位？

连续十轮，每轮先看过去四年，再持有下一年选定的策略。三个 AI 组共提交 300 个提案，按执行规则去重后为 128 种。标普 500 ETF 持有和固定动量作为两个对照。

| 2016–2025 年 | 年化净复合收益 | 最大回撤 | 日尾部损失 | 平均股票仓位 |
|---|---:|---:|---:|---:|
| A　持有 SPY | 14.94% | 33.70% | 2.76% | 100% |
| B　固定动量 | 12.17% | 33.21% | 2.73% | 100% |
| C　AI 无记忆 | 8.96% | 39.19% | 2.67% | 100% |
| D　AI 有记忆 | 10.17% | 37.04% | 2.59% | 100% |
| E　AI 组合管理 | 6.88% | 16.70% | 1.48% | 65.94% |
| 辅助对照　SPY 跟随 E 的目标仓位 | 9.58% | 17.05% | 1.61% | 65.98% |

**减少股票仓位就能复现大部分回撤改善。** 同样的仓位决策投向 SPY，年化净收益高 2.70 个百分点，最大回撤仅多 0.35 个百分点。2026 年至 12 月 15 日的封存复测中，E 组累计收益 4.15%，同仓位 SPY 为 2.26%。短期结果方向发生变化，仍需前瞻检验。

[方法与限制](docs/v14.md) · [评价指标](docs/v14-metrics.csv) · [逐年收益](docs/v14-annual.csv) · [月度对照](docs/v14-monthly.csv) · [匿名候选](docs/v14-candidates.csv) · [固定仓位测试](docs/v14-passive.csv)

## 把失败记录交给 AI，下一轮会更好吗？

两组模型从同样的四个因子出发，连续三轮各自修改公式。学习组能看到之前的失败原因和历史表现，对照组只收到公式。第三个参照保留原始因子，始终不改。

| 2023 至 2025 年，共同留出 34 个月 | 相对同池等权的月均收益差 |
|---|---:|
| 保留原始因子 | −10.10 基点 |
| 学习组 | −15.69 基点 |
| 对照组 | −28.76 基点 |

学习组比对照组每月多 13.07 个基点，95% 区间为 −2.91 至 +31.38 个基点。**保留原始因子表现最好**。24 个提案去重后有 18 个公式，无一通过全部检查。三轮共享相同留出月份，无法作为三次独立验证。

数据覆盖 138 个月，按历史成员逐月计算，价量可用比例平均 99.49%，同时匹配到财报的比例平均 77.43%。共 671 家公司、18,763 份财报进入样本。退市对价和财报仍有缺口。

[三轮对照与限制](docs/v13.md) · [24 项结果](docs/v13-trials.csv) · [每月数据覆盖](docs/v13-coverage.csv)

## AI 找到的组合能带来额外收益吗？

模型读取 2014 至 2019 年的月度统计，提出 4 个价量组合和 4 个财报与价量组合。锁定后统一检验。2023 至 2025 年的 34 个留出月份里，5 个组合超过当月可用股票的等权收益，只有 2 个还超过各自的两条单因子。**没有一个通过全部检查。**

最容易误判的是 F2。它比同池等权每月多赚 48.09 个基点，却比其中较强的单因子少赚 27.73 个基点。用这个结果无法证明组合有用。另一个问题来自数据，补回历史股票后，P3 的月均超额从 21.95 降到 11.40 个基点。

[实验与复核方法](docs/v12.md) · [分阶段结果](docs/v12-summary.csv) · [逐月覆盖](docs/v12-coverage.csv)

## 记住四年的失败，比只看上一年更好吗？

用 8 只 ETF，固定 60 日趋势、波动率和期限利差四种组合。每年只参考已经结束的年份，选择过去损失较小的规则。考察期从 2016 年至 2026 年 12 月 16 日。

| 方案 | 累计净收益 | 持仓日占比 | 对持仓比例基准的年度差值均值 |
|---|---:|---:|---:|
| 固定 60 日趋势 | 66.27% | 64.14% | −5.54 个百分点 |
| 一年失败记忆 | 36.56% | 50.22% | −4.77 个百分点 |
| 四年失败记忆 | 57.30% | 51.52% | −4.16 个百分点 |
| 等权买入持有 | 223.65% | 100% | — |

四年记忆比一年记忆多赚了 20.74 个百分点，但年度相对表现只有 2 年更好、1 年更差、8 年相同。两组在整个期间均落后持有。这个实验只改变记忆窗口，无法证明大模型变得更会投资。[实验方法与限制](docs/v11.md) · [分年明细](docs/v11-annual.csv)

## 三层数据检查

- **历史库**　保存当期名录、交易日、原始来源指纹和缺口。当前股票名单会引入幸存者偏差。末段通过不代表全历史连续。
- **核心池**　27 个标的另核对最近 20 日收盘价。股票和 ETF 对照 Nasdaq 或新浪，现货对照 OKX。日更失败保留上一份通过的快照。其余标的只有一个日线来源。
- **前瞻观察**　登记后只追加新交易日，固定信号、成本和观察起点。历史记录不能回填为模拟业绩。

</details>

<h2 id="start">快速开始</h2>

macOS 或 Linux，Python 3.9+。以下命令可在新克隆中离线运行。

```sh
git clone -b v35.0.0 https://github.com/mbabby/strategy-audit-v2.git
cd strategy-audit-v2
python3 run.py demo
python3 run.py test
python3 run.py gap audit
python3 tests/replay_gap.py
python3 run.py gap database
python3 run.py gap dashboard
python3 run.py cloud audit
python3 tests/replay_cloud.py
python3 run.py cloud dashboard
python3 run.py chain audit
python3 tests/replay_chain.py
python3 run.py chain dashboard
python3 run.py expect audit
python3 tests/replay_expect.py
python3 run.py expect dashboard
python3 run.py compound audit
python3 tests/replay_compound.py
python3 run.py compound dashboard
python3 run.py winner audit
python3 tests/replay_winner.py
python3 run.py winner dashboard
python3 run.py change audit
python3 tests/replay_change.py
python3 run.py change dashboard
python3 run.py rank audit
python3 tests/replay_rank.py
python3 run.py decision audit
python3 tests/replay_decision.py
python3 run.py cycle audit
python3 tests/replay_cycle.py
python3 run.py progress audit
python3 tests/replay_progress.py
python3 run.py progress stress
python3 run.py learn audit
python3 tests/replay_apprentice.py
python3 run.py manager audit
python3 tests/replay_manager.py
python3 run.py cognition audit
python3 run.py reading audit
python3 run.py earning audit
python3 run.py serve --offline --open
```

打开[换股验证](http://127.0.0.1:18791/decision)、[行业认知](http://127.0.0.1:18791/cycle)、[进化验证](http://127.0.0.1:18791/progress)、[失败学习实验](http://127.0.0.1:18791/learn)、[基金经理能力](http://127.0.0.1:18791/manager)、[预测验证](http://127.0.0.1:18791/cognition)、[财报深读](http://127.0.0.1:18791/reading)、[企业盈利预测](http://127.0.0.1:18791/earning)、[企业估值](http://127.0.0.1:18791/value)、[机构研究](http://127.0.0.1:18791/intelligence)或[基准前沿](http://127.0.0.1:18791/frontier)查看已发布的实验快照。生成本机实验后优先展示本机结果。

[V22 模型、管理层指引与独立复算](docs/v22.md#replay)

[V21 财报证据查询与完整复算](docs/v21.md#replay)

[V20 企业历史查询与复算](docs/v20.md#replay)

[V19 估值查询与完整复算](docs/v19.md#replay)

[V18 数据下载、持仓查询和十轮复核](docs/v18-methods.md#复核命令)

[V16、V17 行情备用源与只读预检](docs/paper-feeds.md)

[V17 回测、复算与模拟操作说明](docs/v17.md#reproduce)。新克隆不含前瞻账本，公开快照与模拟收益分开显示。

<details><summary><b>运行 V16 月度决策与前瞻模拟</b></summary>

新建历史实验需要公开行情、网络、curl 和 DuckDB。V16 的近邻模型在本机训练，无需大模型额度。

```sh
python3 -m pip install --target core/data/pydeps duckdb==1.3.2
python3 run.py frontier build
python3 run.py mandate run
python3 run.py mandate verify
python3 tests/replay_mandate.py
python3 run.py mandate sensitivity
```

另可在构建 V13 面板后运行 `python3 run.py mandate stocks`。前瞻基金使用独立本地登记。在最近一个美股交易日结束并完成数据发布后、下一开盘前至少五分钟，执行一次 `python3 run.py paper register`。用 `python3 run.py paper status` 查看，下一个交易日完成后运行 `python3 run.py paper tick` 和 `python3 run.py paper audit`。新克隆不带个人账本或设备定时任务。不要覆盖现有登记目录。

</details>

<details><summary><b>运行 V15 动态基准实验</b></summary>

使用 Python 3.9 至 3.13、curl 和已登录的 Codex CLI。首次建库访问公开行情及利率。首次研究调用模型 10 次，只发送受限规则和以往模拟反馈。需要模型额度，重新生成的提案会变化。个股附加检查可选，需先构建 V13 历史数据面板。

```sh
python3 -m pip install --target core/data/pydeps duckdb==1.3.2
python3 run.py frontier build
python3 run.py frontier run
python3 run.py frontier verify
python3 tests/replay_frontier.py
```

</details>

<details><summary><b>运行 V14 组合实验</b></summary>

Python 3.9 至 3.13、curl 和可用网络。本机需要已登录的 Codex CLI 和模型额度。首次建库下载公开行情和利率。首次搜索共发起 30 次请求。运行时只向模型提供研究规则及允许的历史汇总。

```sh
python3 -m pip install --target core/data/pydeps duckdb==1.3.2
python3 run.py fund build
python3 run.py fund run
python3 run.py fund verify
python3 tests/replay_portfolio.py
```

启动研究台后打开[本机组合研究](http://127.0.0.1:18791/fund)。新克隆会生成独立实验。原始日线、逐日持仓和提案留在本机。

</details>

<details><summary><b>运行 V13 失败反馈实验</b></summary>

首次运行需 curl、DuckDB、可用的 Codex CLI 和模型额度。数据在本机约占 3 GB，下载和构建时需额外空间。首次运行会发出 6 次模型请求。没有 V12 的本地提案时使用内置起点，生成独立样本。

```sh
python3 -m pip install --target core/data/pydeps duckdb==1.3.2
python3 run.py evolve build
python3 run.py evolve run
python3 run.py evolve verify
python3 tests/replay_evolution.py
```

[本机因子进化](http://127.0.0.1:18791/evolve) 可查看父代、修改依据、反证和对照结果。原始研究记录仅保存在本机。[方法、数据来源及适用范围](docs/v13.md)

</details>

<details><summary><b>从零运行 V12 因子研究</b></summary>

需要 curl、网络和已登录的 Codex CLI。首次下载使用 Python 3.9 至 3.13 及下列依赖。已有 V11 对应快照可跳过 hub build。新运行会产生新的提案。

```sh
python3 -m pip install --target core/data/pydeps xlrd==2.0.2 duckdb==1.3.2
python3 run.py hub build
python3 run.py factors build
python3 run.py factors run
python3 run.py factors verify
python3 tests/replay_factors.py
```

运行研究台后打开[因子研究](http://127.0.0.1:18791/factors)。公开仓库只存代码、方法与汇总。行情、财报、模型回复和持仓表留在本机。[数据限制与复核边界](docs/v12.md)

</details>

<details><summary><b>下载行情并复核 V11 实验</b></summary>

需要 curl 和可用网络。历史全量下载超过一千个标的。新安装没有私人快照、提案和失败记忆，实际覆盖可能受名单变化、数据修订和访问限制影响。

```sh
python3 -m pip install --target core/data/pydeps xlrd==2.0.2
python3 run.py hub build
python3 run.py hub sync
python3 run.py hub research
python3 run.py hub verify
python3 run.py hub register
python3 run.py serve --open
```

首次日更成功后，正常启动的研究台在运行期间每三小时检查一次。关闭本地进程会停止监控。全量快照仍按需更新。[查看更新和核验规则](docs/foundation.md)

</details>

## 从这里读代码

| 目的 | 入口 |
|---|---|
| 换股验证 | [配对和答卷](core/decision27.py) · [结算](core/decision_score.py) · [补报](core/missing27.py) · [诊断](core/decision_report.py) |
| 行业认知 | [财报和同行](cycle26/data.py) · [反馈与复验](cycle26/study.py) · [年报证据](core/cycle_text.py) · [复算诊断](core/cycle_report.py) |
| 经理能力 | [双模型实验](evaluation/design.py) · [评价](evaluation/score.py) · [归因](evaluation/attribution.py) · [缺失压力测试](evaluation/stress.py) |
| 预测验证 | [语言模型](cognition/analyst.py) · [管理层指引](cognition/guidance.py) · [预测](cognition/forecast.py) · [独立复算](tests/replay_cognition.py) |
| 财报深读 | [原文索引](reading/index.py) · [证据抽取](reading/language.py) · [投资论点](reading/research.py) · [对照实验](reading/study.py) |
| 盈利预测 | [双目标回归](earning/model.py) · [机会成本](earning/policy.py) · [风险验证](earning/validation.py) · [十轮检验](earning/study.py) |
| 企业估值 | [认知库](value/library.py) · [现金流折现](value/engine.py) · [等待与成交](value/portfolio.py) · [跨周期对照](value/study.py) |
| 机构研究 | [长期行为库](intelligence/database.py) · [因子面板](intelligence/panel.py) · [假设生成](intelligence/learn.py) · [六组实验](intelligence/study.py) |
| 风险恢复 | [风险规则](recovery/risk.py) · [九组对照](recovery/study.py) · [双基金比较](recovery/contest.py) · [机构研究](recovery/mentors.py) |
| 模拟基金 | [近邻判断](mandate/decision.py) · [对照实验](mandate/study.py) · [行情](mandate/feed.py) · [前瞻账本](mandate/paper.py) |
| 动态基准 | [候选配置](frontier/policy.py) · [年度决策](frontier/study.py) · [归因及检验](frontier/evaluate.py) · [独立市场](frontier/transfer.py) |
| 组合研究 | [报价](portfolio/data.py) · [净值账本](portfolio/engine.py) · [AI 提案](portfolio/search.py) · [前沿与选择](portfolio/study.py) · [报告](portfolio/report.py) |
| 因子进化 | [历史财报](evolution/financials.py) · [交易与退市](evolution/panel.py) · [模型反馈](evolution/learning.py) · [配对检验](evolution/evaluate.py) |
| 因子研究 | [历史成分](factors/data.py) · [申报日期](factors/filings.py) · [因子提案](factors/ideas.py) · [组合检验](factors/evaluate.py) |
| 维护行情 | [下载](foundation/ingest.py) · [核对](foundation/evidence.py) · [监控](foundation/monitor.py) |
| 复核研究 | [逐年选择](foundation/research.py) · [失败检索](foundation/recall.py) · [前瞻观察](foundation/paper.py) |
| 查看旧实验 | [V10 风险匹配](docs/v10.md) · [V9 AI 提案](docs/v9.md) · [V8 文章复核](docs/guide-v8.md) |
| 开发与迁移 | [本机界面](web/) · [测试](tests/) · [旧版引擎](core/) · [目录说明](docs/layout.md) |
