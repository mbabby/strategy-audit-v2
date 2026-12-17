<p><img src="assets/v11.svg" width="100%" alt="Strategy Audit V11。1,081 个标的共 3,464,404 条日线，1,041 个通过末段检查，27 个双源抽查。"></p>

<p align="center"><a href="https://github.com/mbabby/strategy-audit-v2/tree/v11.0.0"><b>V11.0.0</b></a>　·　<a href="#start">快速开始</a>　·　<a href="docs/foundation.md">数据中心</a>　·　<a href="docs/v11.md">逐年研究</a>　·　<a href="docs/layout.md">目录与迁移</a>　·　<a href="docs/guide-v8.md">文章复核</a></p>

**Strategy Audit** 从交易文章、论文、公开代码和 AI 假设出发，核对数据、复算交易、记录失败，并将新登记的观察与历史探索分开保存。只做研究，无交易账户接入。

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

<h2 id="start">快速开始</h2>

macOS 或 Linux，Python 3.9+。以下命令可在新克隆中离线运行。

```sh
git clone -b v11.0.0 https://github.com/mbabby/strategy-audit-v2.git
cd strategy-audit-v2
python3 run.py demo
python3 run.py test
python3 run.py serve --open
```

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
| 维护行情 | [下载](foundation/ingest.py) · [核对](foundation/evidence.py) · [监控](foundation/monitor.py) |
| 复核研究 | [逐年选择](foundation/research.py) · [失败检索](foundation/recall.py) · [前瞻观察](foundation/paper.py) |
| 查看旧实验 | [V10 风险匹配](docs/v10.md) · [V9 AI 提案](docs/v9.md) · [V8 文章复核](docs/guide-v8.md) |
| 开发与迁移 | [本机界面](web/) · [测试](tests/) · [旧版引擎](core/) · [目录说明](docs/layout.md) |
