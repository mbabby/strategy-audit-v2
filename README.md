<p><img src="assets/v9.svg" width="100%" alt="Strategy Audit V9 · 参数搜索、AI 提案和带失败记忆的 AI 各测试 12 条规则，均未通过全部检验。"></p>

<p align="center"><a href="https://github.com/mbabby/strategy-audit-v2/tree/v9.0.0"><b>V9.0.0</b></a>　·　<a href="#start">快速开始</a>　·　<a href="docs/v9.md">实验方法</a>　·　<a href="docs/v9-groups.csv">分轮数据</a>　·　<a href="docs/guide-v8.md">文章与源码复核</a></p>

<h2>AI 读过失败记录，下一次会做得更好吗？</h2>

<p>让 AI 先写下交易假设、相反解释和推翻预测的条件。程序只接受能用日线验证的规则，记下每一次失败。三轮结束后，所有规则同时拿到同一份历史考卷。</p>

<table><thead><tr><th>组别</th><th>第一轮</th><th>第二轮</th><th>第三轮</th><th>跑赢持有</th><th>通过全部检验</th></tr></thead>
<tbody><tr><td>A　参数搜索</td><td>8.47%</td><td>7.56%</td><td>12.00%</td><td>1 / 12</td><td>0</td></tr>
<tr><td>B　AI 提案</td><td>15.62%</td><td>13.57%</td><td>4.78%</td><td>0 / 12</td><td>0</td></tr>
<tr><td>C　AI + 失败记忆</td><td>15.62%</td><td>21.29%</td><td>30.72%</td><td>2 / 12</td><td>0</td></tr></tbody></table>

<p>每轮展示四条规则的累计净收益中位数。B、C 共用第一轮提案，随后只有 C 能读取自己的探索期结果。C 后两轮更常持仓，期间三只 ETF 都在上涨。单次实验无法把收益差归因于失败记忆。</p>

<blockquote><p><b>3 条跑赢持有，单边成本从 0.1% 提到 0.2% 后，3 条全部落后。</b> 所有尝试均保留，未将任何规则升级为可交易策略。<a href="docs/v9.md">追踪一次失败如何改变下一轮 →</a></p></blockquote>

<h2 id="start">在本机复核</h2>

<p>macOS 或 Linux，Python 3.9 及以上。先离线运行内置示例和均线随机对照，再打开研究台。无需交易账户。</p>

<pre><code>git clone -b v9.0.0 https://github.com/mbabby/strategy-audit-v2.git
cd strategy-audit-v2
python3 audit.py --demo
python3 lab_report.py --h01
python3 server.py --open</code></pre>

<details><summary><b>研究新材料还需要什么？</b></summary>
<p><a href="docs/v9.md#run">启动三组实验</a>和新来源提取需要本机已登录的 Codex CLI，可能消耗账号额度。PDF 解析需 pypdfium2。股票数据需另行获取。仓库不含私人研究记录、股票快照或作者原文。<a href="docs/guide-v8.md">查阅安装与数据说明</a>。</p>
</details>

<h2>上一轮研究 · 跑赢了，为什么还在亏钱？</h2>

<p>我们把从 GitHub 和论文中核出的 7 套均线规则放到 5 个标的上。34 组完成，14 组跑赢同期买入持有，<strong>其中 9 组仍然亏损</strong>。要判断均线有没有择时能力，得先问一句，换成同样长的随机空仓，结果会差多少？</p>

<p><img src="assets/overview.svg" width="100%" alt="V8 历史实验，34 组完成，其中 9 组亏损但跑赢持有。"></p>

<p>图中每行是两条均线的周期，1 代表收盘价。× 代表交叉触发，其余按均线相对位置持仓。斜线代表一次无法确认的开盘成交。<a href="docs/experiment-summary.csv">35 组记录</a>均来自历史实验，未通过原文业绩核对的信号不进入策略库。</p>

<p>V9 沿着这个问题做了 1,999 次持仓段重排。BTC 和 ETH 的 20 日均线组合亏了 5.69%，随机安排的中位数亏了 27.57%。各去掉最好的一笔，优势就消失了。这个窗口在 V8 已经看过，只供探索。</p>

<h2>从一笔交易查起</h2>

<p>一个<a href="https://github.com/xingyang2001/dual-ma-strategy/tree/7a570d1e71c0dd8272b0378676738a17e62e84ee">公开双均线项目</a>的 64 笔交易，买卖日期和成交价都能逐笔对上。可是代码只在成交价里计算了滑点，净值曲线漏掉了这笔成本。</p>

<table><thead><tr><th>同一批买卖日期</th><th>核对成交</th><th>原净值累计收益</th><th>计入单边 0.1% 滑点后</th></tr></thead><tbody><tr><td>沪深 300 指数</td><td>34 / 34</td><td>−8.81%</td><td><b>−14.80%</b></td></tr><tr><td>贵州茅台</td><td>30 / 30</td><td>−39.97%</td><td><b>−43.47%</b></td></tr></tbody></table>

<p>这是对原代码的专项审计，沿用作者同日收盘成交假设，不能视为实际可执行收益。<a href="https://github.com/mbabby/strategy-audit-v2/blob/v8.0.0/fill_audit.py">查看复算逻辑 →</a></p>

<p>V8 统一实验使用 2025 年 1 月至 2026 年 11 月的历史留后窗口，收盘确认、次日开盘、单边成本 10 bp。相对无成本买入持有，按全部 35 项尝试做 Bonferroni 校正，无一达到 5% 显著性水平。历史留后表现不能替代未来验证。</p>
