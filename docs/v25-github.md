# 传统量化框架 Top 10 与可迁移机制

2026-12-18（北京时间） · [GitHub 搜索快照、提交号和行号](v25-github.json) · [V25 实验](v25.md)

本次从 [GitHub 公开仓库搜索](https://github.com/search?q=topic%3Abacktesting+stars%3A%3E2000+fork%3Afalse+archived%3Afalse&type=repositories) 的六个主题和四组中英文描述关键词中取得 106 个去重候选。主题结果要求星数大于 2,000，描述检索大于 8,000。每个查询按星数降序取首 100 条，排除归档和 fork。多次命中按快照查询顺序取首次星数。完整查询保存在 JSON，queries 编号从零起。

范围限定为能承载自定义规则、提供通用回测或交易事件处理的传统框架。排除以数据、终端、课程、策略合集、单一指标、AI 代理或训练模型为主的项目。按入选仓库星数排序，代表本次检索热度。GitHub 主题和描述存在漏标，不能视作全站权威榜单或收益能力排名。链接均指向这次实际检查的源码，不代表运行过整套引擎。

|排名|仓库及源码定位|星数|读到的机制|采用建议与限制|
|---:|---|---:|---|---|
|1|[freqtrade/freqtrade](https://github.com/freqtrade/freqtrade/blob/89e96f99854710a884bd9b82ac4ce62fe6083de7/freqtrade/optimize/analysis/lookahead.py#L66-L95)|58,066|analyze_indicators 对齐截断数据与完整计算的公共索引，找出变化列|用于 V25 截断检查。只比较已走到的路径，漏掉的交易和宏观修订仍需另查。|
|2|[vnpy/vnpy](https://github.com/vnpy/vnpy/blob/45710294136b82e006475ec0c245105a7655b3de/vnpy/event/engine.py#L68-L82)|46,804|EventEngine._process 先派发给专用处理器，再派给通用观察者|拆分披露、预测、兑现和审计事件。异步到达顺序不能代替财报可用时间。|
|3|[nautechsystems/nautilus_trader](https://github.com/nautechsystems/nautilus_trader/blob/d01dfc122bcb69183e956e3cbc84d3faf9ea4255/crates/backtest/src/engine.rs#L968-L991)|32,419|validate_run_data 在数据未排序时中止，并核对盘口条件|V25 执行前拒绝乱序批次和错误时点。未来引入盘口时再复用深度验证。|
|4|[mementum/backtrader](https://github.com/mementum/backtrader/blob/b853d7c90b6721476eb5a5ea3135224e33db1f14/backtrader/analyzer.py#L237-L263)|23,938|Analyzer 将结果容器和策略回调分开|把筛选、独立计分和报告分开。框架允许自定义指标，仍须预先锁定唯一主指标。|
|5|[QuantConnect/Lean](https://github.com/QuantConnect/Lean/blob/2f0b9b5529c817569d452e5ccac4b1aee046e0e4/Engine/AlgorithmManager.cs#L580-L605)|23,071|AlgorithmManager 对有效切片调用 OnData，无数据时也推进框架，再同步处理交易|把无结果的时点保留在时间线上，避免样本消失。完整引擎依赖较大。|
|6|[hummingbot/hummingbot](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/connector/client_order_tracker.py#L221-L254)|21,782|process_order_not_found 对丢失事件计数并检查终态|将晚到、缺字段、未找到与真实失败分开。订单超时阈值不可生搬到财报。|
|7|[quantopian/zipline](https://github.com/quantopian/zipline/blob/014f1fc339dc8b7671d29be2d85ce57d3daec343/zipline/pipeline/engine.py#L453-L510)|20,326|Pipeline 的 _compute_root_mask 用证券生命周期和额外历史窗口定义计算资格|把时点资格和标签兑现分开。证券存续数据须从外部提供。|
|8|[bbfamily/abu](https://github.com/bbfamily/abu/blob/8a48f0c583737f2ce54f1130bb68616b1699b29c/abupy/MetricsBu/ABuMetricsBase.py#L97-L115)|19,417|fit_metrics 区分资金、卖出和执行，fit_metrics_order 单独查看订单|保留 V25 候选表现与正式通过方法两份成绩。候选改善不能冒充已部署收益。|
|9|[yutiansut/QUANTAXIS](https://github.com/yutiansut/QUANTAXIS/blob/232aa7ac9869966108f02a8fff85f1f7b09a9ce2/QUANTAXIS/QAFactor/featurebacktest.py#L55-L79)|11,434|slice_feature 选截面分位，get_buy_list 按前一交易日读取信号|后续验证同日股票排序时参考。查找异常返回空列表的处理可能掩盖数据缺失。|
|10|[StockSharp/StockSharp](https://github.com/StockSharp/StockSharp/blob/7a3739c1a26bf6a2ce1815df855110d976f2da0d/Algo.Testing/Emulation/MarketEmulator.cs#L600-L624)|11,272|ProcessTime 先处理到期及成交事件，再分发完成的 K 线|后续检验基金结算顺序，避免用未完成的价格。引擎应在独立沙盒测。|

另看了 [myhhub/stock](https://github.com/myhhub/stock/blob/b6e0ca2268cfbadd02f5ed052159c187b6670231/instock/core/backtest/rate_stats.py#L12-L42)，其 get_rates 从信号起点的首个收盘价计算后续涨跌。适合独立做信号复盘，本榜将其归为成品选股应用。这种口径如果直接当作同日可成交收益，会忽略信号发布与成交的先后。Qlib 作为以 AI 研究为核心的平台归入 [V24 专项](v24-methods.md)，不参与本次传统框架排名。

## 代码决策

- **当前优先**　按 Freqtrade 的截断对比思路，删除本期和未来标签后重放全部信号及学习记忆。在 [progress_report.py](../core/progress_report.py) 中实现字段对比，测试注入未来标签会触发失败。[data.py](../progress25/data.py) 按固定批次顺序核对主体、日期和会计恒等式。借鉴 Backtrader 和 abu，复算程序与提案逻辑分离，候选成绩单独归档。
- **下一步优先**　把 Zipline 的存续掩码和 LEAN 的时间切片结合起来。同日可投资股票池备好后，再看净收益、风险和机会成本。vn.py 的事件路由可用于研究状态流转。
- **暂缓**　高频撮合、盘口和实盘接入。V25 的主要瓶颈在于错误能否得到独立证据支持，增加撮合精度无法解决它。

以上仅借鉴设计并在项目中自行实现，没有复制上游源码、增加运行时依赖或更换基金引擎。快照里的许可证字段来自 GitHub API，NOASSERTION 等值不能据以推断授权范围。
