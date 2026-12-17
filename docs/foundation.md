# V11 数据中心

本地研究，禁止把历史模拟当作实盘成交。默认实验快照截至 2026-12-16。V10 及更早的数据和校验代码分别保留。

## 启动与更新

macOS 或 Linux，Python 3.9 以上，使用系统时区库、curl。全量成分文件是 XLS，只有首次创建新全量快照需要 xlrd。日更和离线核验不用 xlrd。大批量请求可能受供应商限流，下载内容应按各自授权范围使用。

```sh
python3 -m pip install --target core/data/pydeps xlrd==2.0.2
python3 run.py hub build
python3 run.py hub verify
python3 run.py hub sync
python3 run.py hub status
python3 run.py hub research
python3 run.py hub recall
python3 run.py hub register
python3 run.py serve --open
```

| 命令 | 用途 |
|---|---|
| hub build | 下载当前成分名录、日线、独立抽查资料及宏观序列，生成不可覆盖的日期快照。发生网络中断可按同一日期续传。 |
| hub verify | 逐文件重算数据哈希、缺口、日历及对账结果，若有已登记的默认研究，离线复算并比对结果。 |
| hub sync | 刷新 27 个核心标的并追加已登记的前瞻观察。只接收已经结束的 UTC 日。 |
| hub status | 查看最新核验日、告警和全量快照。日更过期、异常或缺失返回非零退出码。 |
| hub research | 在固定 2026-12-16 面板运行宏观对照和记忆窗口实验。 |
| hub recall | 从已有 V9/V10 开发记忆中提取多样化反例。没有私人档案的新克隆会显示空记录。 |
| hub register / hub mark | 登记一次固定观察计划 / 根据已核验的核心快照追加记录。不得用历史日期回填登记前业绩。 |

**两个更新周期。** 全量历史库按需运行 build。可用 `--date YYYY-MM-DD` 给 build 和 verify 指定新日期。旧快照不会被覆盖。成分股与成交量来自下载时点，截止日控制行情，不会恢复历史成员。运行环境变化、供应商修订和名单变动都可能改变重新下载的样本。

首次 sync 成功后，正常启动的本机研究台会在运行期间每三小时检查一次，UTC 零点后的首小时避开尚未完结的供应商更新。同一日已通过则复核缓存。关机、休眠或关闭进程时不保证运行。用 `python3 run.py serve --offline` 关闭本次后台刷新。告警在数据中心和本机状态文件中查看，不发送外部消息。

## 覆盖与核验

- 美股以 [S&P 500 成分镜像](https://github.com/datasets/s-and-p-500-companies) 加既有清单为种子，A 股以[中证 500 成分文件](https://oss-ch.csindex.com.cn/static/html/csindex/public/uploads/file/autofile/cons/000905cons.xls)加既有清单为种子。Yahoo Finance 提供自 2011 年起可取的复权开高低收、成交量和核对用收盘价。按标普 500、上证综指各自的交易日序列检查。基准与行情可能共享数据错误。
- 加密资产由既有五个交易对加上 Binance 现货 USDT 近 24 小时成交额靠前的品种得到，剔除一部分稳定币和法币。清单可能包含新上市、锚定或代币化产品，不能将它们视为独立的同类风险资产。按 UTC 日切分，非整日和无交易记录不进入有效序列。[Binance 公共数据说明](https://github.com/binance/binance-public-data)。
- 日线检查正值、有限性、开高低收关系、时间顺序、缺日和最新日期。复权四价使用同一换算系数。不给缺失、停牌或零成交日补价。入选仅代表最后 252 个交易日连续，核心标的还须通过独立抽查。长期实验另要求完整覆盖实验日历。
- 仅原 27 个核心标的执行双源抽查。美股使用 [Nasdaq 历史行情](https://www.nasdaq.com/market-activity/etf/spy/historical)，A 股使用新浪，加密现货使用 [OKX](https://www.okx.com/docs-v5/en/)。逐日比较最新 20 个可用收盘价，股票容差为 0.30%，现货为 1.50%。不同交易所价格可能合理偏离，阈值是筛查设定。收盘价核对不能验证公司行动、每一条开盘价、全历史或实际成交。
- 日更比全量库要求更严格。核心池必须同时通过 252 日连续性、双源截止日一致、最近 20 日核对和宏观时效检查。A 股主源缺日时优先使用同一截止日且通过哈希核验的腾讯快照，否则拉取腾讯整段前复权和原始价格，再经新浪核对。未对美股或加密资产启用自动换源。失败不发布新快照，保留上次成功记录和错误，后续检查重试。
- [Cboe VIX](https://www.cboe.com/tradable_products/vix/vix_historical_data/) 和[美国财政部日收益率](https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve)分别用于波动和 10 年减 2 年期限利差。序列来自当前下载版本，不含逐次发布和修订历史，信号滞后不能完全排除事后修订。

## 本地目录

- core/data/foundation/日期 保存全量面板、成分与来源指纹、复核证据和清单。
- core/data/foundation/daily 保存核心池的滚动核验快照。
- core/runs/foundation 保存覆盖表、告警、研究、记忆检索和模拟观察账本。

上述目录由 Git 忽略。公开仓库只提供代码和汇总，无法仅凭汇总复原全部本地逐笔路径。哈希用于检查文件变化，不能阻止本机可写用户篡改或删除历史。
