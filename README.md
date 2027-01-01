<div align="center">

<a href="https://noteflowai.github.io/physical-ai-radar/"><img src="assets/banner.zh.svg" width="100%" alt="Physical AI 前沿雷达：具身智能前沿，每天八条，条条有证据"></a>

# Physical AI 前沿雷达

Product direction and acceptance milestones: [Roadmap](ROADMAP.md).

**每天 8 条具身智能前沿，按八条主线归类，每条都标注证据等级，中英日三语写清“为什么重要”。**

[![打开网站](https://img.shields.io/badge/%E6%89%93%E5%BC%80%E7%BD%91%E7%AB%99-noteflowai.github.io-8b5cf6?style=for-the-badge&logo=github&logoColor=white)](https://noteflowai.github.io/physical-ai-radar/)
[![订阅 Atom](https://img.shields.io/badge/%E8%AE%A2%E9%98%85-Atom%20%C2%B7%20JSON%20Feed-f26522?style=for-the-badge&logo=rss&logoColor=white)](https://noteflowai.github.io/physical-ai-radar/radar/feed.zh.xml)
[![每周汇总](https://img.shields.io/badge/%E6%AF%8F%E5%91%A8%E6%B1%87%E6%80%BB-%E5%8E%86%E5%8F%B2%E5%BD%92%E6%A1%A3-34d399?style=for-the-badge&logo=bookstack&logoColor=white)](radar/INDEX.md)

[![last radar](https://img.shields.io/github/last-commit/noteflowai/physical-ai-radar/main?path=radar%2Flatest.json&label=last%20radar&style=flat-square)](radar/INDEX.md)
[![published daily 07:40 SGT](https://img.shields.io/badge/published-daily%2007%3A40%20SGT-7300e5.svg?style=flat-square)](docs/automation.md)
[![CI](https://img.shields.io/github/actions/workflow/status/noteflowai/physical-ai-radar/ci.yml?branch=main&label=CI&style=flat-square)](https://github.com/noteflowai/physical-ai-radar/actions/workflows/ci.yml)
[![stdlib only](https://img.shields.io/badge/deps-Python%20stdlib%20only-3776ab?style=flat-square&logo=python&logoColor=white)](#本地运行)
[![code: MIT](https://img.shields.io/badge/code-MIT-blue.svg?style=flat-square)](LICENSE)
[![content: CC BY 4.0](https://img.shields.io/badge/content-CC%20BY%204.0-lightgrey.svg?style=flat-square)](LICENSE-CONTENT)

**中文** · [English](README.en.md) · [日本語](README.ja.md)

</div>

<table>
<tr>
<td width="50%" valign="top">

**🔎 证据可查，口径不混**<br>
`[O]` 一手官方 · `[R]` 论文预印本 · `[M]` 媒体二手。厂商自报与同行评议不混为一谈。

</td>
<td width="50%" valign="top">

**📏 只留可检验的数字**<br>
自动抽取成功率、延迟、Hz、参数量、数据小时数，并附上原文上下文；没有数字的条目不会被吹成突破。

</td>
</tr>
<tr>
<td width="50%" valign="top">

**🧭 前瞻但不玄学**<br>
自我改进闭环、推理时计算、世界模型评测、运行时安全、合规排期、可靠性经济学——每一条都挂原始链接。

</td>
<td width="50%" valign="top">

**🧪 零依赖可复现**<br>
整条流水线只用 Python 标准库，图表是手写 SVG；`python3 -m pairadar --offline` 在任何机器上跑出同样结果。

</td>
</tr>
</table>

<p align="center"><a href="https://noteflowai.github.io/physical-ai-radar/"><img src="assets/showcase.zh.webp" width="100%" alt="网站落地页与当日分享海报"></a><br><sub>网站落地页（左）与一键生成的当日分享海报（右） · 2026-09-26 截图</sub></p>

> [!TIP]
> **转发给同事：** 在[网站](https://noteflowai.github.io/physical-ai-radar/)点「生成分享图」，得到一张带二维码的当日海报，适合朋友圈、小红书和 X；「复制今日摘要」则把 8 条标题和链接变成一段纯文本，直接贴进群聊。
>
> **订阅：** [Atom（中文）](https://noteflowai.github.io/physical-ai-radar/radar/feed.zh.xml) · [JSON Feed（英文）](https://noteflowai.github.io/physical-ai-radar/radar/feed.json)，粘贴到任意 RSS 阅读器，每条都带主线、证据等级和关键数字。

<!-- RADAR:START -->
### 今日雷达 · 2027-01-01

`生成时间: 2026-12-31 23:40 UTC` ｜ `统计窗口: 论文 2026-12-25 → 2027-01-01 · 博客与报道 2026-12-02 → 2027-01-01 · 30 天内不重复 (UTC)`

| # | 条目 · 关键数字 |
| :-: | --- |
| 01<br>🔵&nbsp;`R` | **[WeaveWAM: Weaving Public Human and Robotic Data into a Causal World Action Model](https://arxiv.org/abs/2612.48085)**<br>`AI 起草` 作者提出 WeaveWAM，将公开人类与机器人数据织入因果世界动作模型。<br>`96.37%`&nbsp; `28.53%`&nbsp; `31.48%`<br><sub>仿真与评测 · arXiv 2612.48085 · 2026‑12‑30</sub> |
| 02<br>🔵&nbsp;`R` | **[AnthroVLA: Towards Human-Like Whole-Body Intelligence](https://arxiv.org/abs/2612.49157)**<br>`AI 起草` 作者提出 AnthroVLA，目标是类人的全身智能。<br>`50,000 hours`&nbsp; `4,000 hours`&nbsp; `82.5%`<br><sub>数据引擎 · arXiv 2612.49157 · 2026‑12‑30</sub> |
| 03<br>🔵&nbsp;`R` | **[TOWER: A Physically Grounded Benchmark for Contact-Rich, Long-Horizon Bimanual Manipulation](https://arxiv.org/abs/2612.47800)**<br>`AI 起草` 作者发布 TOWER，一个接触丰富的长程双臂操作基准。<br>`11.9%`&nbsp; `77.5%`<br><sub>仿真与评测 · arXiv 2612.47800 · 2026‑12‑30</sub> |
| 04<br>🟢&nbsp;`O` | **[agibot-world model on Hugging Face: EgoCraft-4B-Robocasa365-SFT](https://huggingface.co/agibot-world/EgoCraft-4B-Robocasa365-SFT)**<br>`AI 起草` agibot-world 在 Hugging Face 建立 EgoCraft-4B 模型仓库。<br><sub>基座模型 · Hugging Face official models · 2026‑12‑31</sub> |
| 05<br>🟢&nbsp;`O` | **[limxdynamics dataset on Hugging Face: tron2-candy (+5 more)](https://huggingface.co/datasets/limxdynamics/tron2-candy)**<br>`AI 起草` limxdynamics 发布 TRON 2 递糖果遥操作数据集，共 5,156 条。<br>`5,156 episodes`&nbsp; `19.3 hours`&nbsp; `30 fps`<br><sub>数据引擎 · Hugging Face official datasets · 2026‑12‑02</sub> |
| 06<br>🟢&nbsp;`O` | **[AGIBOT and Chimelong Ring In 2027 with Robot-Themed Fireworks and a 600-Drone Show over Hengqin](https://www.agibot.com/news/newsroom/agibot-and-chimelong-ring-in-2027-with-robot-the-2tjbde)**<br>`AI 起草` AGIBOT 与长隆宣布在横琴举办机器人主题跨年庆典。<br><sub>本体与供应链 · AgiBot News · 2026‑12‑31</sub> |
| 07<br>🟢&nbsp;`O` | **[BoosterRobotics repository on GitHub: BoosterRobotics](https://github.com/BoosterRobotics/BoosterRobotics)**<br>`AI 起草` BoosterRobotics 在 GitHub 新建仓库，介绍其人形机器人。<br><sub>本体与供应链 · GitHub official accounts · 2026‑12‑30</sub> |
| 08<br>🟡&nbsp;`M` | **[Why Analog Fuel Metering Still Matters in Autonomous Vehicle Engineering](https://roboticsandautomationnews.com/2026/12/30/why-analog-fuel-metering-still-matters-in-autonomous-vehicle-engineering/109547/)**<br>`AI 起草` 媒体撰文称模拟式燃油计量对自主载具仍然重要。<br><sub>边缘与实时性 · Robotics & Automation News · 2026‑12‑30</sub> |

🟢 `O` 官方一手 · 🔵 `R` 论文预印本 · 🟡 `M` 媒体二手

<details><summary><b>为什么重要</b> · 01–08</summary>

1. **WeaveWAM** — `AI 起草` 若遥操作数据已不够训练世界动作模型，可把混用公开人类、手持与机器人视频列为备选；但作者自报的 90.0% / 80.0% 真机数字，需回原文核对测试条件后再采信。
2. **AnthroVLA** — `AI 起草` 人形机器人移动操作的验收不应只看任务成功率，还要检查动作是否抖动、分块间是否停顿、行走时是否偏离轨迹；本文 82.5% 的平均成功率属作者自报。
3. **TOWER** — `AI 起草` 评测长程双臂操作时，建议在最终结果之外记录部分完成度：作者称发现了此前被掩盖的 11.9% 至 77.5% 部分完成情况。
4. **agibot-world model on Hugging Face** — `AI 起草` 做 RoboCasa 相关 VLA 实验的团队可把它列入待查权重；页面目前只给出标签，性能、训练细节和适用本体需自行核实后再排期。
5. **limxdynamics dataset on Hugging Face** — `AI 起草` 若要验证按颜色指令递物的数据流程，可用这批 TRON 2 真机遥操作示范试跑；任务单一，迁移到其他机体或任务前应先做小规模检验。
6. **AGIBOT and Chimelong Ring In 2027 with Robot-Themed Fireworks and a 600-Dro…** — `AI 起草` 这是跨年庆典活动的官方预告，可见内容没有可靠性、价格或交付数据，不宜据此调整选型或采购判断。
7. **BoosterRobotics repository on GitHub** — `AI 起草` 评估 Booster 人形机器人的团队可从该仓库入手查看 SDK、T2 操作与运动训练资料；代码完整度和许可需进库确认。
8. **Why Analog Fuel Metering Still Matters in Autonomous Vehicle Engineering** — `AI 起草` 自主平台的实时性验证应覆盖物理执行端：除软件控制回路外，还要在高海拔、长时间运行等条件下确认供油执行跟得上；此为媒体观点，需另行核实。

</details>

**[今日雷达 ›](radar/daily/2027-01-01.zh.md)** · [每周汇总 ›](radar/weekly/2026-W53.zh.md) · [历史归档 ›](radar/INDEX.md)

<img src="assets/cadence.zh.svg" width="100%" alt="每日节奏（每轮清出的条目）">
<img src="assets/evidence-mix.zh.svg" width="100%" alt="来源构成">
<!-- RADAR:END -->

## 和常见信息源有什么不同

| | **本雷达** | 其他常见信息源 |
| --- | --- | --- |
| **更⁠新** | 每天 07:40 Asia/Singapore，自动 | 通讯每周或不定期 · awesome 列表随贡献 · arXiv 每天 |
| **范⁠围** | 论文 + 官方 + 媒体，八条主线 | 通讯看编辑选题 · awesome 按主题累积 · arXiv 只有论文、全量 |
| **证⁠据** | 每条标 `O` / `R` / `M` | 通常不标 |
| **数⁠字** | 自动抽取，附原文上下文 | 看作者，或自己读 |
| **语⁠言** | 中 / 英 / 日各自成文 | 通常只有英文 |
| **格⁠式** | Atom × 3 · JSON Feed · `latest.json` | 邮件 · Markdown · arXiv 的 RSS / API |
| **复⁠现** | 规则与权重全在仓库里，离线可重跑 | 很少公开 |

它不替代通讯的深度评论，也不替代 arXiv 的全量——它是每天早上先看的那一页。

## 八条主线

| 主线 | 关注什么 → 为什么值得单独看 |
| --- | --- |
| **基座模型（VLA / WAM）** | 视觉-语言-动作模型、世界动作模型、开放权重<br>→ 决定下游任务的起点与跨本体迁移能力 |
| **数据引擎** | 遥操作、第一人称人类视频、清洗与 scaling<br>→ 决定单位新任务的数据成本 |
| **训练与自我改进** | RL 后训练、advantage conditioning、车队级回流<br>→ 决定策略部署后还能不能继续变强 |
| **仿真与评测** | sim2real、real-to-sim、闭环成功率、评测平台<br>→ 离线指标不等于闭环成功率 |
| **边缘与实时性** | 端侧推理、量化、异步推理、控制频率<br>→ 超出实时预算的模型进不了控制回路 |
| **安全、权限与合规** | 安全过滤器、CBF、ISO / 法规时间表<br>→ 认证空窗期里安全靠架构而非合格证 |
| **系统与编排** | 长程任务、编排器、记忆、多策略路由<br>→ 运维对象从"一个模型"变成"一组能力边界" |
| **本体与供应链** | 人形、执行器、触觉、BOM 与产线<br>→ 成本曲线与交付节奏的实际限速器 |

## 怎么读

1. **先看证据标注再看结论**。`[R]` 的数字是作者自报，`[M]` 的出货量常有口径冲突，`[O]` 也要区分"平台可用"和"客户已部署"。
2. **关键数字优先于形容词**。每条尽量给出成功率、延迟、数据量；没有数字说明这条还在叙事阶段。
3. **合规看日期**。标准与法规条目直接给生效或阶段日期，方便抄进项目计划。

## 拿去用：订阅与数据

全部是 GitHub Pages 上的静态文件，不需要账号或 key。

| 你想要 | 地址 |
| --- | --- |
| RSS 阅读器 | [中文 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.zh.xml) · [英文 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.xml) · [日文 Atom](https://noteflowai.github.io/physical-ai-radar/radar/feed.ja.xml) |
| 程序读取当天 | [`radar/latest.json`](https://noteflowai.github.io/physical-ai-radar/radar/latest.json)：每条的主线、证据、分数、数字 |
| JSON Feed | [`radar/feed.json`](https://noteflowai.github.io/physical-ai-radar/radar/feed.json) |
| 推到 Slack / 飞书 / Discord | 任何支持 RSS 的机器人订阅上面的 Atom 即可 |

```bash
R=https://noteflowai.github.io/physical-ai-radar/radar
# 今天的 8 条：证据等级、主线、标题
curl -s $R/latest.json | jq -r '.picked[] | "[\(.evidence)] \(.lane)\t\(.title)"'
# 只看带可核对数字的
curl -s $R/latest.json | jq -r '.picked[] | select(.numbers | length > 0) | "\(.numbers | join(", "))\t\(.title)"'
# 最近 10 条（JSON Feed 1.1）
curl -s $R/feed.json | jq -r '.items[:10][] | "\(.date_published[:10])  \(.title)  \(.url)"'
```

内容以 [CC BY 4.0](LICENSE-CONTENT) 授权：转载、做周报、喂给你自己的 agent 都可以，注明出处并链接回原条目即可。

## 自动更新机制

跨仓库本机 CI 的公共容器提供器使用 Docker 标准进程回收器；
固定版本采用与回滚见[本机 CI 进程生命周期](docs/local-ci-process-lifecycle.md)。

```mermaid
flowchart LR
  F["fetch<br/>arXiv + 10 个官方与媒体源"] --> D["distill<br/>相关性门槛 · 八主线归类<br/>抽取数字 · 可解释打分 · 限额"]
  D --> R["render<br/>三语日报 · README · 归档"]
  D --> S["site<br/>落地页 · 分享海报 · 二维码"]
  D --> E["feeds<br/>Atom × 3 · JSON Feed · 周报"]
  R --> C["commit<br/>有变化才推送 main"]
  S --> C
  E --> C
  C -. "每晚" .-> A["agent 起草三语点评<br/>另一模型复核 · 测试全绿才合并"]
```

`scripts/publish_daily.sh` 每天在新加坡时间 07:40（前一日 23:40 UTC / 08:40 JST）发布早报，日报日期按新加坡日历计算。07:40 早于 arXiv 当日常规公告；21:30 的统一夜间批次会补采新热点、完成雷达分析，并为包括本仓库和 WordPress 插件在内的五个专责项目开发功能。每仓库每天最多完成一个完整功能，支持经过审查的 GPU 实验；次日 02:30 自动补跑未完成步骤。详见[每日功能开发](docs/daily-features.md)。

<details>
<summary>各步骤明细</summary>

```
scripts/publish_daily.sh（维护者机器上的 cron，07:40 Asia/Singapore / 08:40 JST）
  └─ fetch    arXiv API（六组 cs.RO 查询，API 不可用时改读分类 RSS）+ 官方、期刊与媒体 Atom/RSS（AWS / NVIDIA / DeepMind / HF / OpenAI / Google Research / MIT / BAIR / TRI / Nature MI / IEEE / The Robot Report / TechCrunch / Robohub / Import AI / 雷峰网 / 量子位 / MONOist（日文；自 2026-11-17 起停读：robots.txt 的回复无法被读成规则））+ LeRobot、Isaac Lab、MuJoCo 发布 + 热度信号（HF Daily Papers / HN / GitHub stars，只用于排序）
  └─ distill  相关性门槛 → 归类到八条主线 → 抽取量化指标 → 可解释打分（含热度与新闻稿降权）→ 每主线、每来源、每证据等级限额 + 重点栏配额（arXiv ≤ 一半，保留官方与热点各一席）
  └─ charts   手写 SVG：主线分布 / 每日节奏 / 证据构成 / README 横幅
  └─ render   生成三语日报 + 注入三份 README + 更新归档索引与 latest.json
  └─ feeds    radar/feed.json（JSON Feed 1.1）+ 每种语言一份 Atom + 本周汇总（radar/weekly/）
  └─ site     落地页 index.html · en/ · ja/（深色主题、雷达图、分享海报与二维码）
  └─ commit   有变化才提交并推送到 main
```

</details>

## 本地运行

微信公众号内容包可以先做[离线校验与交付](docs/wechat-editorial.md)：
保留稿件、配图和公开来源，逐项核对实际哈希；本地通过与平台发布分别记录。

```bash
git clone https://github.com/noteflowai/physical-ai-radar.git
cd physical-ai-radar

python3 -m pairadar --offline --out /tmp/radar   # 不联网，产物写到别处，不改动仓库
python3 -m pairadar --offline                   # 不联网，直接改写仓库内的日报与 README
python3 -m pairadar                             # 联网抓取当日新内容
python3 -m unittest discover -s tests           # 测试
```

无需 pip install，无需虚拟环境，Python 3.10+ 即可。

不带 `--out` 的运行会**就地改写**三份 README 的雷达区块、`radar/` 与 `assets/`
（这正是每日任务要做的事）；想先看看产出，用 `--out` 写到别处。
两种方式都会从仓库读取运行日志，所以"30 天内不重复"仍然生效。

<details>
<summary>目录结构</summary>

```
data/        sources.json（源与权重）· taxonomy.json（主线与信号）
             glossary.json（三语 UI 与术语）· baseline.json（人工策展基线）
pairadar/    fetch / distill / charts / banner / render / site / qr / cli —— 全部标准库
radar/       daily/YYYY-MM-DD.{zh,en,ja}.md · INDEX.md · latest.json · history.json
assets/      自动生成的 SVG 图与 README 横幅 · site.css · site.js · 社交分享卡 og.*.png
             · showcase.*.webp（README 里的网站与海报截图，手动截取）
docs/        METHODOLOGY.md（方法论、翻译策略与已知局限）
```

</details>

## 已知局限（先说清楚）

- 摘要是**抽取式**的：英文原文摘录会标为引用块，不做机器翻译。上方的分析层**按语言分别成文**，从不逐句翻译：多数日子由 agent 起草，每行都标注为起草，其中的数字必须已出现在当天已发布的页面上；没有起草的语言由主线模板补位，不加标注。[起草如何被复核、以及它不得声称什么](docs/METHODOLOGY.md)。
- 图表**按语言各出一套**，标签用各自的语言。它们是 SVG 文本，字形由读者浏览器提供，仓库不内置任何字体。过长的名称在 `data/taxonomy.json` 里配有人工短形；仅当仍然放不下时才截断，而一个测试确保当前一条也没被截断。
- **每天的精选由模型从候选里挑选并归类**（2027-01-01 起）；重复窗口、来源与证据等级限额、证据标注仍由代码执行，模型不可用时退回下述关键词规则。
- 主线归类（未入选条目与退回时）是**关键词匹配**（整词匹配，不做子串匹配），不是分类模型：来自综合博客的条目还须命中一个 Physical AI 锚定词（robot、humanoid、VLA、world model 等），至少命中一个关键词才会归入某主线，`python3 -m pairadar.lanes` 会标出仅由单个关键词决定（`thin`）或与次选过于接近（`ambiguous`）的条目。归错主线是**可被发现**的，但不是被阻止的。

## 刻意的选择（不是局限）

这几条不会被"修掉"——正是它们让其余部分可核对。

- 排序是**可解释的加权和**，不是学习到的相关性；权重都写在 `data/` 里，可以 fork 后自行调整。agent 可以提议新权重并走一个你读得懂的 PR，但它不能把这个模型换成你读不懂的那种。
- 源限定为公开的机器可读端点，不抓取正文、不绕过付费墙。这一条是**被强制执行**的,不只是承诺：起草与复核 agent 只声明 `read`、`grep`、`glob` —— 没有 shell、没有联网 —— 它们只能在流水线已抓取并发布的内容上推理，并且有测试守住这一点。
- 唯一有边界的例外是 `page_watch`：完全没有 feed 的第一方官方来源（Figure、1X、Physical Intelligence、Unitree，以及 `standards_watch` 中的标准页面）按页面读取，而且只经由本机回环地址上自托管的 Firecrawl（`127.0.0.1`、`localhost`、`::1`，其他端点一律拒绝）。遵守 robots.txt；只有新上架的文章或有变化的页面才成为条目，并照常经过相关性门槛、证据标注和限额。本地 Firecrawl 未运行时跳过该通道，记为 `unavailable`；单个页面读不到只记为该页失败（`page_failed`），不进入 source-repair。真实运行每天写一条新鲜度记录（`pairadar-page-watch-v1`），至少读到 1 个页面才是 `ok`，全部失败为 `all-failed`，运行本身出错为 `error`；细节见 METHODOLOGY。arXiv 与各 feed 的读取方式不变。

## 相关项目

雷达追踪前沿结论，[**Robot Reel**](https://huggingface.co/spaces/glayguo/robot-reel) 做的是另一半：把其中一类结论录制成可检查的证据。

雷达发现，仓库动手：[Robot Reel](https://github.com/noteflowai/robot-reel) 回放机器人数据集 · [EvalArc](https://github.com/noteflowai/evalarc) 比对评测结果 · [Skills Anywhere](https://github.com/noteflowai/dsh-skills-anywhere) 核对并加载 Agent 技能。

- [SmolVLA Stress Lab](https://noteflowai.github.io/robot-reel/stress/) —— 同一任务在参考光照／降低光照／换视角下的 30 次真实闭环运行（NVIDIA L40S / CUDA 推理），成对种子、置信区间、逐帧动作与推理计时
- [Butterfly Lab](https://noteflowai.github.io/robot-reel/chaos/) —— 十二个 Newton 世界，释放角相差 0.05°，轨迹长成 3D 时间雕塑
- [配对结果数据集](https://huggingface.co/datasets/glayguo/robot-reel-paired-outcomes) —— 可直接读取的运行结果

雷达上"边缘与实时性""仿真与评测"两条主线里的结论，在那边通常能找到一个可以点开看的对照实验。

**披露**：两个项目由同一批作者维护。因此雷达的策展基线（`data/baseline.json`）不收录自家项目，上面的链接只出现在这里。

## 贡献

欢迎 PR：新增源（需机器可读）、修正证据标注、补充策展基线、改进三语措辞。请先读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/METHODOLOGY.md](docs/METHODOLOGY.md)。

## 许可

- 代码：[MIT](LICENSE)
- 内容（策展文字与生成页面）：[CC BY 4.0](LICENSE-CONTENT)


<div align="center">

**觉得有用？点个 ⭐ Star，明早 07:40 Asia/Singapore 见。** 转发今天的雷达：[网站](https://noteflowai.github.io/physical-ai-radar/) ·
[分享到 X](https://twitter.com/intent/tweet?text=Physical%20AI%20%E5%89%8D%E6%B2%BF%E9%9B%B7%E8%BE%BE%EF%BC%9A%E6%AF%8F%E5%A4%A9%208%20%E6%9D%A1%EF%BC%8C%E6%9D%A1%E6%9D%A1%E6%9C%89%E8%AF%81%E6%8D%AE&url=https%3A%2F%2Fgithub.com%2Fnoteflowai%2Fphysical-ai-radar) ·
[分享到微博](https://service.weibo.com/share/share.php?url=https%3A%2F%2Fgithub.com%2Fnoteflowai%2Fphysical-ai-radar&title=Physical%20AI%20%E5%89%8D%E6%B2%BF%E9%9B%B7%E8%BE%BE%EF%BC%9A%E6%AF%8F%E5%A4%A9%208%20%E6%9D%A1%EF%BC%8C%E6%9D%A1%E6%9D%A1%E6%9C%89%E8%AF%81%E6%8D%AE)

</div>

---

*本仓库为技术观察，不构成投资建议、产品承诺或安全认证结论。论文与厂商结论均以其自报为准，引用前请回到原始链接核对。*


项目版本与功能更新: [Updates](https://noteflowai.github.io/physical-ai-radar/updates/) · [RSS](https://noteflowai.github.io/physical-ai-radar/updates/feed.xml).

## AWS security first for automation

Scheduled jobs require the independently pinned
`~/.local/bin/noteflow-publication-check` from the private Agent Control repository
(`docs/aws-security-first.md`). The bootstrap scopes its trusted pre-push hook
to automation children; PR/issue titles and bodies (including diagnostic log
excerpts) and release bodies also pass an exact-text check before remote writes. Missing tools, invalid receipts and findings stop publication.
Security failures preserve the existing transaction and do not authorize provider
rotation, IAM changes or new public exposure. Authors and reviewers must preserve
least privilege, short-lived credentials, private storage, scoped trust, safe
networking, encryption and auditing. Public examples use placeholders; actual
rendered images and narration need their existing artifact reviews.
