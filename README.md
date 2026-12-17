<p><img src="assets/v10.svg" width="100%" alt="Strategy Audit V10。三组共 108 次尝试，63 套不同规则，没有一条通过全部检验。"></p>

<p align="center"><a href="https://github.com/mbabby/strategy-audit-v2/tree/v10.0.0"><b>V10.0.0</b></a>　·　<a href="#start">快速开始</a>　·　<a href="docs/v10.md">跨市场实验</a>　·　<a href="docs/data.md">行情覆盖</a>　·　<a href="docs/layout.md">目录与迁移</a>　·　<a href="docs/guide-v8.md">文章复核</a></p>

**Strategy Audit** 从文章、GitHub 源码、研究论文或 AI 提出的假设出发，用真实历史行情复算交易。每次尝试都留下规则、成本、反例和复核记录。只做研究，无交易账户接入。

## 换一个市场，AI 还能从失败中获益吗？

我们把第九版的 12 条失败交给 AI，分别在美股、A 股和加密现货上探索。每批第一轮两组 AI 共用相同提案，后两轮只有 C 组能读取失败记录。三批全部结束后，才在另外九个标的上统一验证。

| 后两轮合并 | 累计净收益中位数 | 持仓时间中位数 | 年化匹配差中位数 | 匹配差为正 | 全部通过 |
|---|---:|---:|---:|---:|---:|
| A　参数搜索 | −3.16% | 44.18% | −0.48 个百分点 | 9 / 24 | 0 |
| B　AI 提案 | −7.68% | 30.06% | −0.67 个百分点 | 2 / 24 | 0 |
| C　AI + 失败记忆 | −7.82% | 30.52% | −1.01 个百分点 | 6 / 24 | 0 |

**C 组有更多规则跑赢匹配对照，但其中位数比 B 组低。** 12 次跨批修订只引用了 5 条不同的旧失败。本轮没有证据表明失败记忆能持续提高择时表现。

匹配对照按每个标的、年份、趋势和波动档，分配与策略相同的资金占用。表中差额为扣费策略相对无费对照的年化算术差。此对照只用于事后归因。三批使用同一验证窗口，固定网格和部分提案重复，不能按 108 个独立样本理解。[查看方法与限制](docs/v10.md) · [下载分批分轮统计](docs/v10-groups.csv)

<h2 id="start">快速开始</h2>

macOS 或 Linux，Python 3.9+。离线示例和测试不需要模型或交易账户。

```sh
git clone -b v10.0.0 https://github.com/mbabby/strategy-audit-v2.git
cd strategy-audit-v2
python3 run.py demo
python3 run.py test
python3 run.py serve --open
```

<details><summary><b>下载行情并启动三组实验</b></summary>

需要 curl、可用的行情网络和登录后的 Codex CLI。新实验会提交规则及探索期摘要并消耗模型额度。首次安装没有私人记录，跨批记忆从本次研究开始积累。重新调用模型会产生新的样本。

```sh
python3 run.py refresh
python3 run.py quality
python3 run.py study
python3 run.py memory
python3 run.py verify
```

在[本机研究台](http://127.0.0.1:18774/study)按市场和轮次查看结果。端口以终端为准。完整行情、提案和交易记录留在本机。

</details>

## 从这里读代码

| 目的 | 入口 |
|---|---|
| 了解实验与失败记忆 | [实验编排](v10/study.py) · [记忆查询](v10/journal.py) · [风险与持仓匹配](v10/evaluate.py) |
| 检查数据 | [27 个标的与更新限制](docs/data.md) · [快照生成](v10/feeds.py) |
| 复核旧研究 | [原引擎](core/) · [第九版三组实验](docs/v9.md) · [第八版使用指南](docs/guide-v8.md) |
| 开发与迁移 | [研究台](web/) · [回归测试](tests/) · [旧版命令与路径](docs/layout.md) |

## 过去的发现

- [第九版](docs/v9.md) 三条跑赢持有的规则，单边成本从 0.1% 提高到 0.2% 后全部落后。
- [第八版](docs/experiment-summary.csv) 34 项已完成的实验里，14 项跑赢持有，其中 9 项仍然亏损。
- [逐笔成交审计](core/fill_audit.py) 一个公开双均线项目的 64 笔成交都能对上，净值曲线却漏记了滑点。
