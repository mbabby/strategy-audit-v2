# 读完 11 篇研究，哪些值得改变下一版？

2026-12-19　·　[回到 V30 实验](v30.md)　·　[读文献后追加的实验](v30-followup.json)

按能否改变研究决定选文。下列为原文方法、主要发现和本项目推论，含期刊论文、作者稿及两份有资助方的研究报告。止损论文核读出版社可见的摘要、引言与结论节选。其余依据原文中与问题相关的章节。未做引用次数排名，也没有声称复现作者数据。

## 先把「识别赢家」定义清楚

**1 · Bessembinder，[Do Stocks Outperform Treasury Bills?](https://r.jordan.im/download/investing/bessembinder2018.pdf)，2018，导言及财富创造分解。** 论文考察股票全生命周期相对于一个月期国库券的美元财富创造。样本中约 4% 的企业解释了全部净增量。这个比例不能拿来当三年三倍股的先验命中率。它促使我们同时看漏掉多少赢家、赢家对本金的贡献以及换成指数后的差异。V30 将 NVDA 相应仓位改成 SPY，三年和五年相对指数的优势都消失。

**2 · Bessembinder，[Extreme Stock Market Performers, Part III](https://media.bailliegifford.com/mws/n4ahuk1c/20210825111005_part-3-observable-characteristics.pdf)，2020，摘要和同期特征分析。** 同一十年内，赢家往往伴随现金积累、资产扩张和较高的盈利能力。以累计回报率和以创造的美元财富排序，选出的公司会不同。这些特征大多在上涨期间形成。若拿整个成功十年的财务特征去解释第一年的选股决策，会把后来才知道的事实带入信号。

**3 · Bessembinder，[Part IV · Can Observable Characteristics Forecast Outcomes?](https://media.bailliegifford.com/mws/haplwoox/20210825111032_part-4-can-characteristics-forecast-outcomes.pdf)，2020，表 3–4 的跨十年检验。** 以前一个十年的企业特征预测后一个十年的极端结果。历史研发支出、企业年龄和大幅回撤有一定辨识度，但正负两端的特征并不对称，也存在多重检验风险。第三、四部分由 Baillie Gifford 资助。V30 的短期研发强度无法等价于十年积累。建议下版先扩大到新上市、被并购和失败企业，检验同样高研发、同样大回撤的公司为什么走向不同。

## 产业景气与技术兑现需要不同的时钟

**4 · Moskowitz、Grinblatt，[Do Industries Explain Momentum?](https://andreisimonov.com/Microstr_PhD/MSU_09/MoskowitzGrinblatt99.pdf)，1999，行业组合与个股动量控制。** 对行业和个股动量分开排序，发现行业成分解释了相当部分的中期延续，较长期会减弱。原文为行业多空策略，不能直接搬用收益率。V30 读后追加了 3、6、12 个月的买入持有对照，行业信号相对基础组分别为 +0.20、+0.26、−0.30 个百分点。值得检查时间尺度，尚不足以确定最优期限。

**5 · Cohen、Diether、Malloy，[Misvaluing Innovation](https://diether.org/papers/misvaluing.pdf)，2012 作者稿，第 I 节及表 II。** 作者在企业内部将销售增长与过去一至五年研发联系起来，用滚动八年窗口估计转换能力，并设定历史观测门槛。关键在于衡量投入后有多少销售或利润兑现。V30 的研发费用率和产品相关文本只能近似表示投入及关注程度。本项目 3,090 份去重财报中只有 910 份具备可计算的研发占比，直接拟合容易留下极少数长期存活的大企业。先补历史，再做行业内收缩估计。

**6 · Kelly、Papanikolaou、Seru、Taddy，[Measuring Technological Innovation over the Long Run](https://conference.nber.org/confer/2017/SI2017/PRPD/Kelly_Papanikolaou_Seru_Taddy.pdf)，2017 会议稿，专利文本相似度方法。** 新颖性取决于和早期技术的距离，影响力涉及后续专利的关联。作者连词频权重也考虑历史时点。项目可以使用当时已经公开的专利与过往文本相似度。未来引用和后续扩散只能做验证标签。不应把新产品提及次数直接等同于技术领先。

**7 · Novy-Marx，[The Other Side of Value · The Gross Profitability Premium](https://static1.squarespace.com/static/5e6033a4ea02d801f37e15bb/t/5f5a8f2dd418ba7246912fa0/1599770413829/Novy_marx_OSoV.pdf)，2012 作者稿，盈利能力和估值条件排序。** 毛利润与总资产之比是低成本的盈利能力对照，和估值结合有辨识力。研发费用会影响营业利润。下版先以毛利润率、毛利润对资产和现金流作基础，再检验技术信号能否提供增量。V30 使用营业利润对资产，未复制原论文指标。

## 把每次卖出视为一项单独的预测

**8 · Akepanidtaworn、Di Mascio、Imas、Schmidt，[Selling Fast and Buying Slow](https://img-cdn.tinkoffjournal.ru/-/selling_fast_and_buying_slow.pdf)，2019 作者稿，反事实投资组合。** 机构投资者的买入判断和卖出判断可能具有不同水平。作者将实际卖出和可卖持仓中的随机替代比较，并检查风险暴露。V30 受此启发，锁定每期卖出的时间及仓位数量，将卖出对象随机化，重复 1,000 次。翻倍卖出在两个期限均被 987 次随机结果追平或超过。我们的检验固定初始等权仓位数，未固定当日卖出金额，没有复刻原论文的因子中性方案。

**9 · Kaminski、Lo，[When Do Stop-Loss Rules Stop Losses?](https://www.sciencedirect.com/science/article/abs/pii/S138641811300030X)，2014。** 止损效果取决于回报过程、观察频率和止损后持有什么。原研究涉及指数期货。V30 用季度观察、卖出转 SPY，不能据此评价所有止损形式。下一步要区分降低仓位、承担市场风险和选对卖出对象各自贡献了什么。

**10 · Daniel、Moskowitz，[Momentum Crashes](https://kentdaniel.net/papers/published/jfe_16.pdf)，2016，市场恐慌与反弹条件分析。** 历史动量组合的剧烈损失和市场下跌、高波动及随后反弹有关。原研究含多空组合，直接套给长仓组合会混淆做空反弹股的风险。可验证的假设是，下跌后触发卖出时，若行业同步走弱而企业份额和毛利仍然稳定，机械卖出是否会错过恢复。

## 防止把试出来的参数当作发现

**11 · Hou、Xue、Zhang，[Replicating Anomalies](https://www.ivey.uwo.ca/media/3776713/zhang_.pdf)，2017 年 4 月稿，样本筛选与组合构建。** 研究在统一的分组断点、市值权重和检验标准下复核大量因子，许多效果缩小。扩展小盘股时要同时报告等权、市值权重、流动性限制和退市回报。把行业信号试遍多个持有期后只展示最优期限，也会高估未来表现。

## 下一次最值得花钱的实验

先解决历史证券更名、并购支付和退市权益，再检验一个固定问题。对同一细分行业中研发投入接近、同样出现回撤的公司，过去研发投入能否持续转化为毛利润、自由现金流和客户留存，是否能预测下一次恢复？

1. **按申报时点建样本。** 增加中型公司和退出者，统一收入与研发口径，记录缺失原因。按企业与时间双重留出，禁止依赖未来披露完整性筛样本。
2. **先验证经营。** 用低成本的盈利能力与行业基准预测未来两年毛利润和现金流。只让 GPT 从同期披露找产品采用、主要客户流失和替代证据，记录原文及可证伪条件。
3. **再验证交易。** 固定买入名单、相同卖出日期和金额，对比持有、随机卖出、单纯财务恶化和财务加文本证据。事先声明失误成本，分别统计错卖赢家和继续持有失败企业造成的损失。
4. **停止条件。** 若经营预测无法在留出公司上改善，停止增加文本推理投入。若预测有改善但扣费后无法超过持有和可比随机卖出，将模型限定为研究辅助。历史回测不触发实盘或定时任务。
