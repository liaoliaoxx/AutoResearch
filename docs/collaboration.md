# 本地协作与人工通知

以下是默认手动模式。可选的 [Commander](commander.md) 通过 Pi 在同一账本上代为通知，每次 `next` 后由新的规划进程接手，不能同时人工推进。

两个客户端打开同一个仓库、同一分支和同一个课题目录。使用自定义 AR_HOME 时两边须一致。所有交接保存在本机，项目不启动客户端、监听消息或调用另一方 API。用户只在交付后通知对方。两个客户端各自读取文件时仍遵循其自身的数据处理设置。

[Gemini 负责人说明](../GEMINI.md) · [Codex 严格执行说明](../.agents/skills/autoresearch/references/executor.md)

## 状态机

下面以 trial 课题为例。命令由相应客户端执行。新课题先 init。已有课题保留原数据库和运行。先运行 `python3 ar.py trial status`，检查 workflow 下的 mode、phase、owner、round、folder 和顶层的 remaining。每次命令中的 N 都指当前轮，start 指新轮号。占位符请换成整数。

| 当前状态 | 谁操作 | 动作 | 完成后 |
|---|---|---|---|
| autonomous 或 finished | 用户指定开启 | `python3 ar.py trial collab start 1`，已有五轮则用 6 | planning |
| finished（paper / empirical，有初稿） | 用户授权 Commander | `python3 commander.py adopt trial --target '会议及年份'`，校验旧交付，新轮只建立复评目录 | review，沿用旧实验，不自动派发 |
| planning | Gemini | 完成 planner/，执行 `python3 ar.py trial collab publish N --stage 阶段` | ready |
| ready | Codex | `python3 ar.py trial collab take N` | executing |
| executing | Codex | 完成 executor/，执行 `python3 ar.py trial collab deliver N` | review |
| review | Gemini | 复评、登记决定，执行 `python3 ar.py trial collab next N` | planning，自动创建 N+1，由 Gemini 接着规划、发布 |
| review 或 planning | Gemini | 登记决定后执行 `python3 ar.py trial collab finish N --result 层次` | finished，保留协作记录 |

- 仅在用户明确切回自主研究时执行 `python3 ar.py trial collab solo N`。不会删除记录。重启协作使用更大的轮号。未开启协作的课题保持原流程。
- 通过同一 SQLite 账本记录轮次、当前步骤、文件摘要和本轮新增的任务编号。STATUS.md 自动生成，手写内容放到对应文件。上轮决定可在 STATUS.md 的最近交接中找到。模式与轮号优先于历史手写计划。
- 每个交接动作校验轮次及前序阶段。发布后交接程序校验 planner/ 摘要，交付后开下一轮或结题校验 executor/ 摘要。避免修改、移动或增加已交付文件，输入原件另保存在稳定路径。不要在交接目录放符号链接、凭据或大数据集。摘要只用于识别文件变化，不能恢复原件。CLI 限制阶段，无法鉴别当前操作者身份，双方应轮流工作。
- 规划和复评阶段可登记 route、card、scope 和 decide。执行阶段可 run，API 发送仍须额外有用户授权。技术卡没有绑定路线时，基线须与已登记画像一致。授权内预算用 budget 记录累计上限。没有新增预算的交接不会消耗运行次数。
- 任务中断时恢复 executing，不重复 take。先查 show、运行目录及任务状态。完整交付默认 complete。部分完成用 `--outcome partial`，无法执行用 `--outcome blocked`。先确认中断任务已停止，保留状态不明的原记录。执行结果统一交给 Gemini。补做用 next 开新轮。已完成的配对运行会重新审计，专用分析和非配对任务由报告列出输入、命令与文件。结果为负也可完整交付。
- 结束或开下一轮都须有本次规划或交付后的 decide 和 review/research_decision.md。日常补证可用 `python3 ar.py trial decide 补证 '已观察的事实' '下一项验证'`。正式继续仍受[方向复评](scope.md)约束。交接流程不改变原研究证据要求。

## Commander 论文团队的权限边界

仅 `submission` 目标在 `review` 且 `readiness.empirical` 成立后，允许 [Commander](commander.md) 另派独立 GPT 角色做证据整理、全文交叉评审、逐项核数、按单绘图和排版。前三者无工具。Gemini 收集 10 张相似框架原图，用户选 1–2 张后 Gemini 整理绘图单。GPT 只在指定绘图或排版目录工作，不改科学内容。实验执行员权限不变。独立评审不执行交接或决定；Gemini 负责研究判断、统一写作、回应和最终验收。此流程不改变手动协作规则。

## 论文主线与场景的交接

[故事与场景挖掘](story.md)由 Gemini 在 planning 和 review 内完成，无需增加一轮通知。已有课题沿用原阶段。课题根目录的 story.md 是长期研究笔记，按需创建，不放入冻结目录。

- 规划时把候选取舍摘入 planner/research_analysis.md。首次对标前提出暂定问题。已有初证时先核对选择，首轮正式验证发布前明确主线与必要场景。把决定落实到假设、协议和任务单，不能要求执行方追踪动态笔记。
- ready 或 executing 时 Codex 只执行已发布任务，不能根据 story.md 改动比较、追加 case 或承担选题判断。
- 复评时对照原预测，记录支持和反驳证据。Gemini 在 review/research_decision.md 说明维持、修订或放弃的理由。若改变正式主张，保留原反例，更新方向与对标，按下文复评后再进入下一轮。写作前核对主线与证据。

## 实验阶段和结题层次

所有新旧课题执行[同行对标和实证复评](quality.md)。Gemini 在 planning 或 review 登记 benchmark 和 readiness。其他阶段只读。自动状态和建议没有新增授权。

- 发布前选定对标，给 publish 指定 --stage pilot、mechanism 或 paper，省略时为 pilot。无对标时只可用 `collab publish N --stage pilot --pilot-reason '先核实最小反例，尚缺同行原文'` 发布探索，记录原因。旧轮无需改写。paper 默认发布全部场景，分批时重复使用 `--case 场景编号`，所选资源均须已核实。任务单写明编号、每个 case、正式运行与辅助核验、资源使用和未完成分支。
- Codex 按流程领取，正式协议带 stage 与 case。同一轮可有更早阶段的补充验证。执行方只交付已指派的事实，逐项列出证据路径和实际成本。complete 仅说明本轮执行完成。paper 轮每个发布场景都要有本轮审计成功的正式运行，缺失时交付 partial 或 blocked。
- Gemini 逐项核对新交付。已绑定对标的轮次在 next 或正常结题之前先更新 scope 和 readiness，再用 decide 记录研究决定。即使有缺口仍可 next 补证。受限归档或提前停止可直接明确记录原因和缺口。
- finish 必须带 --result，选择 stopped（停止）、pilot（初步验证）、mechanism（机制验证及边界有据）、resource（资源受限）、empirical（完成论文级实证）、submission（已完成投稿前复核）。后两项要求完整交付和当前实证检查通过。submission 还要求审稿文件、回应和最近一次 decide 投稿准备。finished 保留结果层次和当时的缺口。不得仅凭 finished 宣称可以投稿。

## 任务单清单

Gemini 在 `rounds/round_NNN/planner/` 写研究分析、假设、推导、实验设计，最后写 task.md。将一次能运行的多个步骤和条件分支放在同一张任务单。每一项都明确以下内容。

| 字段 | 要写清的内容 |
|---|---|
| 目标 | 本轮唯一要回答的问题，具体需要执行的计算，禁止改变的部分 |
| 输入 | 课题相对路径、版本、样本 ID、划分、可见字段、缺失值处理 |
| 方法 | 公式、边界、伪代码、比较组、参数、种子、并列规则、技术卡与基线 |
| 预算 | 本地运行上限、最长期限、重试余量、模型及网络限制 |
| 验收 | 指标及单位、逐项检查、汇总方式、预设停止条件、需生成的表图 |
| 分支 | 输入缺失、超时或触发阈值时分别跳过、停止或继续哪些步骤 |

发布至少填好 task.md。Codex 只负责执行和故障处理。交付至少填好 execution_report.md 和 reproduce.md，按任务逐项写是否完成、命令、运行 ID、原始结果位置、预算消耗和未完成原因。任一必填文档只有模板标题时不能交接。机器只核验流程和已有运行记录，科学内容由 Gemini 评估。

## 产物位置

每个课题保留原 brief.md、progress.md、runs/、report.md。开启协作时保留已有同名笔记，缺少时新建 research_context.md、research_questions.md、contributions.md、decisions.md、failures.md 和 paper/。Gemini 维护这些长期材料。初次迁入有历史的课题，可在 onboarding/ 整理一次性阅读资料。各轮的 planner/、executor/ 和 review/ 保留当时的输入、执行与复评，后续不覆盖。

执行方只在用户通知后读已发布任务。自动状态提示不等于客户端已经启动。默认不将 projects/ 加入 Git，也不要求用户手工拷贝文件。
