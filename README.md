# AutoResearch · 个人科研工作台

**[📖 完整用户实用指南：从第一次打开 Pi 到论文交付](docs/user-guide.md)**

[第一次研究](docs/user-guide.md#第一次研究) · [日常续研](docs/user-guide.md#日常操作) · [专项审稿](docs/user-guide.md#专项咨询) · [论文与选图](docs/user-guide.md#从实验到论文) · [故障排查](docs/user-guide.md#故障排查) · [终端速查](docs/user-guide.md#终端速查)

在 Pi 中用自然语言管理科研团队，也可使用单助手或手动协作。得到可查证的立项方案、可执行的小实验和有反例约束的研究报告。Python 3.10+ 和 SQLite 即可运行本地部分，使用标准库，无需安装第三方包。默认关闭外部模型请求。

## 快速开始：发给 Pi 的 Commander 提示词

在 Pi 中打开并信任 **AutoResearch 仓库根目录**。用新会话或 `/reload` 加载[项目 Skill](.agents/skills/autoresearch-commander/SKILL.md)，直接发自然语言即可。若没有自动匹配，手动输入 `/skill:autoresearch-commander` 后接需求。从其他工作目录打开时，请指定项目路径并让主助手读取该 Skill。

Pi 主助手负责理解意图、调度与汇报，不是 GPT 实验执行员。`commander.py` 负责预算、互斥、交接校验。**只查进度、只讨论、单独重审都不等于恢复整条科研流程。**

| 你可以直接说 | 主助手会做什么 |
|---|---|
| 用 AutoResearch 新建 agent01，研究低成本 Agent 可靠性，目标 NeurIPS，监督模式，累计 30 个启动名额。先给我看简报。 | 只初始化，未授权不派发。 |
| 继续 agent01，本次允许 Pi 将本题材料发给 GPT、Gemini 并使用本机工具，最多 5 批，不增资。 | 先检查阻塞，再按模式续研。新课题默认每轮或重要交接处停下。 |
| agent01 到哪了？读已有材料判断最可能的拒稿原因，不派发、不改文件。 | 读取实时简报、证据与现有稿件，不调用新模型。 |
| 请 GPT 和 Gemini 独立重审 agent01 最新版稿件，不推进主线。先列出拟发送的文件。 | 只预览专项任务；确认后各启动一次，无工具，结果写到 `tasks/`。 |
| agent01 让三个独立 Gemini 找反例，只看我指定的 claims.md，先预览。 | 单模型三份独立咨询，不改变研究决策。 |
| 记住 agent01 优先 CPU、汇报用中文，默认改为交互模式。 | 保存偏好，今后每次只派一批。不会保存外发或本机工具授权。 |

三种节奏：`interactive` 每次一批，`supervised` 监督式推进，`autonomous` 可跨轮连续运行，三者都受预算、批数和人工选图限制。详见[调度、专项任务与恢复](docs/commander.md)。

首次使用：在 macOS / Linux 上准备 Python 3.10+ 和 Pi，运行 `pi --list-models`，确认能登录 `openai/gpt-6.3-astra` 和 `google-ai-ultra/gemini-4-neon`。Commander 使用两者的 `high` 推理强度。开始前阅读[权限与预算](docs/commander.md)：`--trust-tools` 允许向两个供应商发送研究材料，并开放**非沙箱的本机文件读写和命令执行**。请在隔离环境使用。仅想预览时用下方的预览提示词。

### 1. 从零启动，目标是完成投稿前准备

把 `agent01` 换成新的课题 ID，修改研究方向和目标会议。已有论文或技术原型时，在“研究方向”后追加允许使用的来源和限制。以下示例**授权实际运行**：

```text
请在 AutoResearch 仓库根目录用 Commander 实际启动新课题 agent01，不要只给方案。
先读 AGENTS.md 和 docs/commander.md。若 ID 已存在，停下并报告状态，不覆盖、不重启。

研究方向：低预算 LLM Agent 的工具调用可靠性。优先免训练、可在本地 CPU 验证的方案。
目标：NeurIPS 英文论文，--goal submission，开启 --advisors。把研究方向和材料限制写入 --topic。
仅使用公开文献、公开可用资源和本课题材料，不读取其他课题，不购买算力、不调用额外付费 API、不自动投稿。
先核实最新直接竞争工作，比较三条科研路径，优先做能推翻假设的低成本实验。保留负结果，证据不足就收窄或停止。
实证达标后按项目协议写作、选图、交叉审稿、修订和排版。收集 10 张框架图后把选图页交给我，不代选。

我授权本次通过 Pi 向已配置的 GPT 和 Gemini 发送本课题材料，并使用本机读写与命令工具。
累计最多启动 30 个 Agent，本次只派发 5 批，每个进程限时 1800 秒。不要自动续批、增资或重试不明实验。
结束后用中文汇报：已验证的结论与反例、证据路径、剩余额度、当前阶段、下一步和需要我决定的事项。
```

**只预览，不启动模型**时，改用这一段（不要和上面的授权一起发）：

```text
用 Commander 新建 agent01，研究低预算 LLM Agent 工具调用可靠性，目标 NeurIPS 英文论文。
使用 --goal submission --advisors --max-agents 30。只初始化并展示简报和 status，
不要加 --trust-tools 或 --advice-only，不派发子进程、不跑实验。后续我会用原 ID 续研。
```

### 2. 后续直接发这些话

| 场景 | 发给 Pi 主助手的提示词 |
|---|---|
| 接管旧稿 | 对已按 paper / empirical 结题且有初稿的历史协作课题，先备份，再按[接管说明](docs/commander.md)运行 `python3 commander.py adopt agent01 --target '会议及年份'`。不重建账本、不启动代理；确认外发授权后另行 resume。 |
| 只查进度 | 用 Commander 查看 agent01 的 brief、status 和 report。只读，不派发。告诉我当前证据、最大缺口、剩余额度和下一批角色。 |
| 新会话续研 | 继续 Commander 课题 agent01，不要重新 start。先查 status、上次交接和未结算任务。若待选图、异常退出、额度不足或已结题，先停下说明。否则沿用原材料限制，授权本次通过 Pi 向 GPT 和 Gemini 发送本题材料并使用 --trust-tools，resume 最多 5 批、每进程 1800 秒，不增资。结束后报告证据和下一步。 |
| 暂停 | 对 agent01 执行 Commander pause，当前批结束后不再派发，告诉我如何恢复。 |
| 选图 | 查看 agent01 当前的 figures.page。我选 7 号为主参考、2 号为辅助。请用当前图库编号执行 select-figures，只登记选择，暂不派发。 |
| 选图后继续 | 核对 agent01 已选图号和顺序。若确认为 7、2，授权本次将选中图片与本题材料交给 Pi 的 Gemini 和 GPT，并使用 --trust-tools。继续最多 7 批、每进程 1800 秒，不增资。请交付绘图单、SVG、稿件、审稿意见和回应的实际路径，说明是否成功编译 PDF。 |
| 调用中断 | 只检查 agent01 的 Commander report、进程和实验记录，区分已完成、失败、状态不明的任务。先报告，不自动 --recover，不重复跑实验。 |

`submission` 是长期目标，不保证完成或录用；`pilot` 是以初证为终点，不是“完整项目的第一批”。`--steps` 限制本次派发批数，`--max-agents` 是跨会话累计启动名额，不是费用或请求次数上限。论文团队至少另需 13 个名额。Commander 在前台运行，达到批次上限或等你选图时会停下；用原 ID 续研。终端用法见下方 Commander 示例和[详细手册](docs/commander.md)。

## 从低成本探索到论文级验证

每个课题自动显示方向复评和实证复评。研究助手在立项时调查同领域代表性实验及可复用资源，分别估算首试与完整研究成本。先用小试排除无效假设，再隔离机制，最后按预登记的真实任务、模型、强对照和规模验证。早停会保留证据缺口。投稿准备还需逐条主张复核和模拟审稿。详见[同行实验标准](docs/quality.md)。

```sh
python3 ar.py portfolio
python3 ar.py trial benchmark
python3 ar.py trial assets "logits"
python3 ar.py trial gaps
python3 ar.py trial readiness
```

第一条命令只读盘点本地课题。其余命令中的 trial 换为实际 ID。没有登记资料的课题显示待对标，旧课题不自动重启。自主模式由 Codex 维护标准与证据，协作模式由 Gemini 负责，脚本核对结构及已登记证据。命令本身不会联网调研或购买资源。

## 论文故事与应用场景挖掘

已有方法，想知道最值得回答什么问题时，可以直接说：

> 我有一个技术原型。请比较几条有实质区别的论文主线，寻找能暴露关键机制的真实场景，给出最强对手、失败条件和最便宜的验证。先到研究方案为止。

> 继续 trial。根据已有正负结果决定哪条主线值得投入正式验证，区分引言例子和必做实验。列出哪些结果还需要独立确认。

[Story & Scenario Discovery](docs/story.md) 在技术明确后提出候选，在机制验证后、正式实验前决定主线，写作前核对证据。已有初证或论文可以直接从选择与回查开始。每次比较都要说明什么结果会改变判断。

自主模式由 Codex 负责，协作模式把上面的请求交给 Gemini，在规划或复评时完成。负责人按需维护课题 story.md，候选不自动列入 benchmark.cases。进度页为负责人提示入口。命令行不自动生成研究判断，不额外调用模型或启动实验。

## 从实验到论文

自主研究和协作研究共用[论文写作协议](docs/writing.md)。优先找约三年前同方向的顶会全文，提取段落功能和图表安排；另外核实近 2–3 年相关工作和近 2 年强基线。正式验证前检查 12 项实验要求，写作时先核证、写引言，再写 150–250 词英文摘要。写作卡放在课题 `paper/writing.md`，逐条证据在 `claims.md`。

> 为当前课题选一篇主范文，说明哪些写法适合我们、哪些不适合。先给我看写作卡、主表和实验缺口，暂不起草论文。

## Commander · 通过 Pi 自动交接（可选）

支持 macOS / Linux。在仓库根目录新建独立课题，默认只初始化，不启动模型。需要 Pi 已登录两个模型。详情见 [Commander 授权、调度与恢复](docs/commander.md)。

```sh
# 与上方自然语言方式二选一。已有课题跳过 start，使用原 ID。
python3 commander.py start agent01 --topic '低预算 LLM Agent 工具调用可靠性；英文稿，限本课题、公开资料和本地 CPU，不购买算力或调用额外付费 API' --target NeurIPS --goal submission --advisors --max-agents 30
python3 commander.py status agent01
```

仅调用无工具顾问（仍会发送材料、消耗额度）：

```sh
python3 commander.py resume agent01 --advice-only
```

实际推进最多 5 批：`--trust-tools` 允许自动规划、执行与复评，并授予子进程**非沙箱的本机命令和读写权限**。请先读授权说明。与下方手动模式二选一，不要并发操作同一课题。

```sh
python3 commander.py resume agent01 --trust-tools --steps 5 --timeout 1800
```

以 `--goal submission` 运行 Commander 时，论文级实证通过后自动进入[论文团队流程](docs/commander.md)：Gemini 统一主笔，Gemini 技术评审和 GPT 交叉评审分别按[九维提示词](docs/referee.md)读完整初稿，GPT 独立核数，Gemini 修订回应，GPT 排版，再由 Gemini 决定能否结题。需额外预留 9 批、13 个启动名额；不依赖 `--advisors`。只有 `--trust-tools` 可进入此流程。

**方法图由你选参考。** Gemini 调研 10 张同类顶会框架图后暂停。打开 `commander.py status` 返回的 `figures.page`，放大比较，告诉助手你要的 1–2 个图号，或复制选图命令。确认后再 `resume`，Gemini 整理科学内容，GPT 按单绘制原创 SVG 和高清 PNG。见[人工选图](docs/commander.md#人工选图)。

## Gemini CLI 与 Codex 协作

在两个客户端中打开同一个仓库根目录。对 Gemini CLI 说「按 GEMINI.md 为课题 trial 开启协作，规划并发布第一轮任务」，附研究方向与资源要求。已有课题说明从第几轮开始。启动后只需轮流通知当前负责方。

| 何时 | 发给谁 | 可以直接发送 |
|---|---|---|
| 规划或收到执行结果 | Gemini CLI | 按 GEMINI.md 继续 trial，完成本轮判断，需要实验就直接发布任务。 |
| 任务已发布或执行中断 | Codex | 严格执行 AutoResearch 课题 trial 当前任务，完成后统一交付。 |

Gemini 负责研究判断、设计、整合与写作。Codex 负责实现、运行及如实记录。双方通过课题内的 `STATUS.md` 和 `rounds/` 交接。手动模式不自动调用另一方，无需配置模型 API。详见[协作流程](docs/collaboration.md)。以下科研分工以默认自主模式为例。

## 在 Codex 中启动

在 Codex 打开解压后的 **AutoResearch 根目录**，新开会话。项目自带 [AGENTS.md](AGENTS.md) 和 [科研 Skill](.agents/skills/autoresearch/SKILL.md)。无需向系统目录复制文件。可直接发下面这段。

> 用 $autoresearch 新建课题 exploration。只考虑低预算的 Agent 或强化学习研究，从零开始，不引用其他项目。先检索公开论文和可重现实验资源，给我最值得核实的失败条件、相反解释、最接近工作和最便宜的反证实验。如果没有合格候选，说明排除原因。先到立项报告为止，不调用付费 API。

也可以分开使用。

| 想做什么 | 可以直接发给 Codex 的话 |
|---|---|
| 从论文出发 | 读我指定的这篇论文，定位它的核心操作和假设。跨领域找可迁移方法，再回原领域查重，把证据写进技术卡。 |
| 先学流程 | 运行离线演示，给我讲解为什么第一次成功以后还要做第二个实验。 |
| 继续旧会话 | 恢复 exploration，先核对最近决策和预算，沿上次未解决的问题继续，不重复运行已完成的实验。 |
| 续研并完善工具 | 用 AutoResearch 继续课题 exploration。读取最新进度，做下一项最有价值的低成本验证。遇到通用问题就修复并测试，最后分别汇报研究结论和工具改动。 |
| 执行小试 | 根据已确认的技术卡，只做一个本地 CPU 配对实验，先审查协议和脚本。记录负结果，生成统计图，判断该扩大还是停止。 |
| 写作与复核 | 重算报告，按主张逐条核对证据。写一版中文论文提纲，列出最可能被审稿人推翻的归因。 |

如果当前会话没有列出技能，可以直接要求“按仓库 AGENTS.md 和 .agents/skills/autoresearch/SKILL.md 执行”。从父目录打开时请指定项目路径。助手承担原文阅读、问题发现、创新性判断、实验设计、归因、写作和评审。命令行单独运行只完成明确的本地或网络操作。

续做时把 exploration 换成已有课题 ID。新会话打开同一个本地仓库即可，课题数据默认不会随 Git 同步。科研助手会在课题目录维护 `handoff.md`，记录关键证据与下一步。每次发出续研指令推进一轮，后台定时运行需要另行设置。

## 按基线自动选择科研路径

> 使用 $autoresearch，基线是每个查询只保留固定数量位置的稀疏注意力。请核对实现，比较三条路径，优先选择能在 CPU 或小模型上验证的一条。给出最便宜的反例、对照和停止条件。

| 路线 | 何时优先 | 第一轮验证 |
|---|---|---|
| 跨领域机制迁移 | 同一算法换了条件就失效，其他领域有可借用操作 | 对比原方法、直接移植和必要改造 |
| 假设检验与轻量数学修正 | 实际公式依赖可破坏的隐含假设 | 最小反例、退化检验、正常条件下的反向对照 |
| 算法预算再分配 | 算法级效率变体存在可调的计算预算 | 先扫质量与成本曲线，再做放宽和回收的四组对照 |

Codex 负责根据实现和数据构造基线画像。Python 负责按证据、成本和缺口比较三条路线，保存理由和下一步。仅输入短句属于初筛。同等条件无法区分时，先补证。详见 [路径选择与实验协议](docs/routes.md)。

```sh
python3 ar.py trial init "低预算验证"
python3 ar.py trial route "奖励标准化在低方差组不稳定"
python3 ar.py trial route --file examples/efficiency.json
python3 ar.py trial status
python3 ar.py trial report
```

以上用于体验选路，正式课题请使用自己的画像。选路不会自动花费实验预算。已有课题直接使用原 ID，无需重复 init。

## 研究方向复评

选路解决“怎么试”，方向复评检查“这个实验能回答什么问题”。Codex 在立项、每轮总结、续研、扩大投入和写作前核对背景、核心问题与技术细节，检查移除起始基线后的价值、同方向工作、强简单对照和跨机制证据。无需手填表格。

> 继续 exploration。先复评方向，检查上次的增益是否改变了真正关心的决策。发现走偏就保留局部结论，回到核心问题，用最便宜的反证决定下一步。

用 `python3 ar.py exploration scope` 查看，提交时加 `projects/exploration/scope.json`。旧课题直接使用。只有最新复评为“可复验”才可登记 `decide 继续`。首试、反证和补证仍可运行。见[复评规则与例子](docs/scope.md)。

## 一分钟离线演示

在项目根目录执行以下命令，或交给 Codex。

```sh
python3 demo.py
```

演示会建立两个临时教学课题，导入模拟文献，检索并登记技术卡，运行两个各有 12 个对象的合成试验，复核原始结果，再输出含图表的 report.md。第二份报告比较三条路径，并实际运行四组预算对照。每次分别写入 `demo-output/offline-*/` 下的 lesson 和 comparison 目录，正式研究列表保持不变。

| 刻意构造的条件 | 均值的绝对误差均值 | 中位数的绝对误差均值 | 方向校正增益 |
|---|---:|---:|---:|
| 三次测量中一次是极端值 | 4.5 | 1 | +3.5 |
| 三个测量误差之和为零 | 0 | 1 | −1 |

构造第二组是为了推翻“中位数总是更好”。这里的数字只验证工具行为，不能说明真实任务的效果。输入、技术卡、协议、实现都在 [examples](examples/)。

## 研究记录如何保存

```text
projects/<课题ID>/
  study.sqlite      文献、技术、研究事件、预算、请求和实验索引
  progress.md       每次操作后重新生成的状态与历史
  brief.md          Codex 根据研究目标编写
  proposal.md       最近邻比较、选择依据、反证实验或停止原因
  story.md          负责人按需记录候选主线、场景取舍、独立验证与修订依据
  scope.json        当前方向复评输入，提交后的历史保存在账本
  handoff.md        本轮结论、方向风险、下一项检验和停止条件
  runs/<运行ID>/    协议、脚本快照、配对输入输出、错误日志、统计和 SVG
  report.md         执行 report 时复算和生成的证据清单
  claims.md         Codex 写作前整理的主张与证据
  paper.md          用户要求写作时由 Codex 生成的论文或提纲
```

笔记可另存 notes.md。每个课题有独立的库，跨课题复用应明确选择来源，读取 `tech` 后连同原文记录一并迁移。备份请在命令结束后复制整个课题目录。日志与数据库以明文保存在本机。根目录的 .gitignore 默认排除研究数据、演示输出与 .env，分享前仍须核对文件列表。用环境变量 `AR_HOME` 可以另选数据根目录。

## 命令行速查

以下命令供调试和复现，日常可以让 Codex 代为执行。用 `python3 ar.py 课题ID 动作 --help` 查看参数。ID 可用中文、英文、数字、下划线和短横线。

```sh
python3 ar.py list
python3 ar.py exploration init "低预算机器学习研究" --runs 5 --seconds 60 --calls 0
python3 ar.py exploration status
python3 ar.py exploration search "robust"
python3 ar.py exploration tech
python3 ar.py exploration history
python3 ar.py exploration decide 补证 "现有摘要无法确认可用标签" "定位原文实验协议"
python3 ar.py exploration report
```

**文献**　search 默认在本课题内按子串检索。添加 --via 才向公共文献接口发送查询词。不要用私有日志或内部名称做公开查询。在线接口返回题名、链接和可用摘要，正文需要另行阅读。不同版本和不同库的同文记录要人工核对。同一规范化 URL 自动去重，标题冲突会中止导入。

```sh
python3 ar.py exploration search 'ti:"policy optimization"' --via arxiv --limit 5
python3 ar.py exploration search 'policy optimization' --via crossref --limit 5
```

[arXiv 查询语法](https://info.arxiv.org/help/api/user-manual.html) 支持字段查询。[Crossref REST API](https://www.crossref.org/documentation/retrieve-metadata/rest-api/) 用于查 DOI 及相关条目，相关性排序不保证首条就是目标论文。接口可能限流，查询失败时保留已有记录，必要时从本地导入。

**自备数据**　以下路径是待创建的真实课题文件。字段和统计口径见 [实验与数据接口](docs/protocol.md)。

```sh
python3 ar.py exploration import projects/exploration/papers.jsonl
python3 ar.py exploration card projects/exploration/card.json
python3 ar.py exploration tech '可靠性'
python3 ar.py exploration clean projects/exploration/raw.csv projects/exploration/tasks.jsonl
python3 ar.py exploration run projects/exploration/pilot.json
python3 ar.py exploration audit pilot
python3 ar.py exploration show pilot
python3 ar.py exploration decide 收窄 "仅在条件 C 观察到差异" "补一个边界样本" --run pilot
python3 ar.py exploration report
```

**资源和授权**　默认一个课题累计最多启动 5 次本地实验，单次脚本超时 60 秒，模型调用额度为 0。按授权可以用 `budget '调整理由' --runs 8 --seconds 90` 调整累计上限。运行前预占额度，即使失败或中断也计入。预算按工具任务计数，不会阻止任意脚本直接访问设备或网络。只运行审查过的可信脚本。

**可选模型**　提供抽取、交叉评审和逐条预测，支持小批量顺序处理、请求预览与已成功项跳过。默认只预览，不读取密钥。详见 [模型 API 与费用控制](docs/model.md)。

```sh
python3 ar.py exploration api examples/api.jsonl --model preview --mode review
```

## 开发与验证

```sh
python3 -m unittest discover -s tests -v
```

测试使用临时目录，网络模型由模拟响应替代。基线选择见 [匹配器](lab/routes.py)，成本核算见 [四组对照](lab/tradeoff.py)。核心实现包括 [研究账本](lab/core.py)、[文献库](lab/papers.py)、[配对实验](lab/probe.py) 和 [模型适配器](lab/model.py)。本版本面向个人、串行执行、小样本探索。没有常驻服务、定时任务、分布式训练或自动投稿。
