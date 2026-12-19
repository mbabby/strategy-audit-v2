# 外部产品对照 · 截至 2026-12-19

**按下列十项公开可核验的功能，Strategy Audit V27 在选取的五个平台里排第四。** 这是项目方根据公开材料给出的相对定位，没有独立机构背书。没有购买全部付费账户或在各平台运行相同账户，无法给出真实业绩、数据错误率、可靠性、用户数或市场份额排名。分数只表示是否找到产品证据，不包含数据质量或收益保证。

## 同类产品怎么选

限于支持自定义美股或 ETF 规则、历史回测、组合操作的个人或小团队研究平台。选择 QuantConnect、Portfolio123、QuantRocket 和 Composer，对照本项目从财报到回测、从假设到组合的流程。未全面普查市场。此表也没有把 V26 内部自评分换算成行业百分位。

每列有两个独立检查项，每项 1 分。缺乏明确依据计 0，不能理解为厂商不具备。各家按其现成能力计，含需要订阅、配置或另购数据的功能。允许项目已实现的固定实验，需从头编程才能实现的潜在功能不计。

1. **数据**　可按当时可见的财务信息回测。另有面向用户可持续更新、明示包括退市公司的基本面数据产品。
2. **选股**　有基于公司基本面的横截面选股。另有供用户配置的多因子排名或通用因子管线。
3. **验证**　能计算交易成本。另有滚动、多窗口或走步验证工具。
4. **智能研究**　内置 AI 或统计学习流程能改变投资规则或预测。另能以自然语言生成可执行的研究或策略。
5. **运营**　支持持续跟踪模拟或真实组合。另能与券商连接执行交易。此列衡量可交付范围，不代表本项目应解除禁用实盘的限制。

| 名次 | 平台 | 数据 | 选股 | 验证 | 智能研究 | 运营 | 合计 |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | QuantConnect | 2 | 2 | 2 | 2 | 2 | 10 |
| 2 | Portfolio123 | 2 | 2 | 2 | 1 | 2 | 9 |
| 2 | QuantRocket | 2 | 2 | 2 | 1 | 2 | 9 |
| 4 | Strategy Audit V27 | 1 | 1 | 2 | 2 | 1 | 7 |
| 5 | Composer | 0 | 0 | 1 | 2 | 2 | 5 |

**排名对用途敏感。** 只按数据、选股与验证这三项，前三家同为 6/6，本项目 4/6，Composer 1/6。若只关心自然语言构建与自动运行，Composer 4/4，本项目 3/4。项目的 7 分不代表达到商用系统七成的可靠性。V27 的成本复算和历史持仓实验可以离线重放，但原始数据依赖本机归档，手工校验较多。

## 可复核依据

- **QuantConnect** 支持含退市公司的[财务股票池及排序](https://www.quantconnect.com/docs/v2/writing-algorithms/universes/equity/fundamental-universes)、[交易统计](https://www.quantconnect.com/docs/v2/cloud-platform/backtesting/results)、[走步优化](https://www.quantconnect.com/docs/v2/writing-algorithms/optimization/walk-forward-optimization)和[模拟交易](https://www.quantconnect.com/docs/v2/cloud-platform/live-trading/brokerages/quantconnect-paper-trading)。[Mia](https://www.quantconnect.com/docs/v2/ai-assistance/predefined-agents/mia) 可编程、运行回测并管理部署。最值得学习的是把助手接入真实的可复算研究流程。
- **Portfolio123** 在[历史数据口径](https://www.portfolio123.com/doc/Backtesting_Data_Methods.pdf)、[多因子排名与滚动回测](https://invest.portfolio123.com/quant-research/)、[滑点模型](https://community.portfolio123.com/t/advanced-slippage-now-available/76713)、[AI 因子](https://www.portfolio123.com/ai-factor)和[账户操作](https://beta.portfolio123.com/invest)上有直接证据。它最贴近本项目的基本面选股路线。AI 因子只计预测，未凭此推断支持自然语言生成完整策略。
- **QuantRocket** 的[数据和交易文档](https://www.quantrocket.com/docs/)涵盖 Sharadar 按原申报日和含退市的财务数据、Pipeline、Zipline 成本与交易。另有[机器学习逐期训练](https://www.quantrocket.com/codeload/kitchensink-ml/kitchensink_ml/Part4-Walkforward-Optimization.ipynb.html)和[接口](https://www.quantrocket.com/docs/api/)。使用时要核实佣金和滑点开关，不能默认所有回测都已计费。
- **Composer** 有[自然语言创建策略](https://help.composer.trade/article/108-create-with-ai)、[交易成本](https://help.composer.trade/article/78-slippage-and-fees)、[基准与回测说明](https://help.composer.trade/article/67-backtest-basics)及[自动交易](https://www.composer.trade/)。本次未确认可直接配置含退市主体的历史财报横截面、通用基本面排序和自动走步验证，故不计这几项。面向 ETF 自动化用户，用上述基本面标准会低估它的吸引力。
- **本项目** 的依据来自 [V19 财报与持仓](v19.md)、[V17 前瞻模拟](v17.md)、[V9 自主假设](v9.md)、[V25 错配反馈](v25.md)及 [V27 真实换股检验](v27.md)。有固定排名规则和实验代码，尚无同等通用的用户配置引擎。未接券商。最突出的内部能力是追溯每一笔“原本想换、最后没换”的机会成本，现有证据不足以宣称独家或行业领先。

## 企业研究工具另行比较

[Fiscal.ai](https://fiscal.ai/blog/fiscal-ai-launches-an-mcp-connector-for-microsoft-copilot/) 强调数据追溯与 AI 工具连接，[Koyfin](https://www.koyfin.com/pricing/) 提供筛选、申报和组合分析，[TIKR](https://www.tikr.com/) 覆盖财报、电话会及估值工作流。它们适合作为研究效率参照。未以完整量化回测产品相同的维度给它们打分。

**优先补数据和用户可复核性。** 先对同一批陌生股票测试源数据差异、研究时间和错误率，再判断采购是否比自建便宜。当前无依据宣布收益领先，暂不以选股业绩商业化。
