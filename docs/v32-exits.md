# V32 · 退出与身份复核台账

[返回研究报告](v32.md)　·　[程序与条款](../expect32/exits.py)　·　[逐笔补录及现金流结果](v32-outcomes.json.gz)

在 V31 已封存的原始面板和二次核查之上新增 70 个企业、建仓年与期限组合的终值，涉及 16 个不同的股票代码，其中 18 项落在本次候选。没有覆盖已结算的记录。以下金额均为每股美元。交易条款人工核读，价格与终值由程序复算。

| 标的 | 生效或成交日 | 处理与依据 |
|---|---|---|
| LO | 2015-06-12 | [50.50 加 0.2909 股 RAI](https://www.sec.gov/Archives/edgar/data/1275283/000119312515221972/d941569dex991.htm) |
| DTV | 2015-07-24 | [28.50 加 1.892 股 AT&T](https://investors.att.com/stockholder-services/cost-basis-guide/worksheet/directv) |
| SIAL | 2015-11-18 | [现金 140](https://www.sec.gov/Archives/edgar/data/90185/000009018515000153/exhibita.htm) |
| GAS | 2016-07-01 | [现金 66](https://www.sec.gov/Archives/edgar/data/92122/000009212216000168/so8-kaglclosing7x16.htm) |
| TE | 2016-07-01 | [现金 27.55](https://www.sec.gov/Archives/edgar/data/350563/000156459016023379/te-10q_20160630.htm) |
| RHT | 2019-07-09 | [现金 190](https://www.ibm.com/investor/news/ibm-completes-acquisition-of-red-hat) |
| WIN | 2020-09-21 | [重组旧股注销，原股归零](https://www.sec.gov/Archives/edgar/data/1282266/000114036120021072/brhc10015294_8k.htm) |
| VAR | 2021-04-15 | [现金 177.50](https://www.sec.gov/Archives/edgar/data/203527/000087666121000554/ruleprovisionnotice.htm) |
| FTR | 2021-04-30 | [重组旧股注销，原股归零](https://www.sec.gov/Archives/edgar/data/20520/000114036121015250/brhc10023633_1512b.htm) |
| KSU | 2021-12-14 | [90 加 2.884 股 CP](https://investor.cpkcr.com/stock/default.aspx?section=historical) |
| NLSN | 2022-10-11 | [现金 28](https://www.sec.gov/Archives/edgar/data/1492633/000119312522260583/d407513dex991.htm) |
| SRCL | 2024-11-04 | [现金 62](https://www.sec.gov/Archives/edgar/data/823768/000110465924113690/tm2427004d3_ex99-1.htm) |
| ATUS | 2025-11-19 | [同一主体更名 OPTU](https://www.sec.gov/Archives/edgar/data/1702780/000170278026000071/optu-20251231.htm)，核验起始价格相同后跟踪新代码 |
| IPG | 2025-11-26 | [0.344 股 OMC](https://www.sec.gov/Archives/edgar/data/29989/000002998926000006/omc-20251231.htm) |
| SEE | 2026-04-09 | [现金 42.15](https://www.sealedair.com/company/media-center/press-releases/sealed-air-announces-completion-of-acquisition-by-cdr) |
| A | 多期 | 申报代码碰撞，使用两套复权行情核对，终值倍数差小于 0.01 才通过。属于身份复核，未发生摘牌。 |

**结算约定。** 对价中股票按事件日收盘价折成现金，不计后续利息，沿用旧档案的小数股估值假设，未模拟交割等待。T 的报价需还原此后拆分单位。旧标的用事件前最后有效报价把对价转回买入时的复权单位，要求距离事件不超过七天。更名继续持有。破产事件仅适用于原普通股，早于注销生效的持有终点不据此归零。

| 期限 | V31 扩展池原未决 | 补录 | 仍未决 | V32 候选原未决 → 剩余 |
|---|---:|---:|---:|---:|
| 一年 | 60 | 11 | 49 | 4 → 0 |
| 三年 | 232 | 25 | 207 | 5 → 0 |
| 五年 | 243 | 34 | 209 | 9 → 0 |

来源覆盖、摘牌前无报价、特殊股东权利和历史身份不确定性仍可能影响选样。候选未决数量为零仅表示按本页假设均有可用终值。无法据此推断全市场幸存者偏差已消失。
