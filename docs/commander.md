# Commander：有限轮次的前台调度

Python 3.10+，macOS / Linux，使用本机 PATH 中可信的 `pi`。先用 `pi --list-models` 确认两个模型，分别登录。高推理使用 `--thinking high`，不自动降级或换供应商。原 `ar.py` 仍可独立使用，不依赖 Pi。使用 `commander.py start` 新建课题，或显式 `adopt` 接管满足条件的历史论文。所有命令使用同一个 `AR_HOME`（默认 `projects/`）。

## Pi 主助手与科研简报

从受信任的仓库根目录启动 Pi，已有会话 `/reload`。自然语言分流由 [Commander Skill](../.agents/skills/autoresearch-commander/SKILL.md) 执行，可直接用 `/skill:autoresearch-commander 看看 trial01 的进展，不派发`。Pi 主助手跨阶段管理；被派发的 GPT 实验执行员只运行冻结任务。进程标记 `AR_COMMANDER_CHILD=1` 用于防止误操作，子进程只能调用 Commander 的查询入口；这不是操作系统沙箱。不会改 Pi 全局设置或当前聊天模型。

```sh
python3 commander.py brief trial01                 # 实时中文 Markdown，不写文件、不联网
python3 commander.py brief trial01 --save          # 仅受管课题，另存三份索引
python3 commander.py preferences trial01 --mode supervised --note '优先 CPU；用中文汇报'
```

`brief` 也可只读查看原有课题，不接管、不重新生成实验报告。已登记决定、证据边界和 gaps 来自本课题；未登记时不猜测。`--save` 及有实际派发且正常返回的 `--trust-tools` 主线运行会在 `commander/` 刷新 `context.md`、`milestones.md`、`pending_questions.md`。这是时点索引，不是独立事实源；重新进入会话仍要查实时状态。`preferences --note` 整体替换 `user_preferences.md`，空串清空，最多 6000 字节。偏好仅附给后续 planner、lead、总编的三个步骤，不覆盖冻结条件，不向专项任务隐式发送，不授予调用权限。

`start`、`adopt` 的 `--mode` 设长期节奏，`preferences --mode` 可调整，`resume --mode` 只覆盖本次（`applied_mode`）。这与研究分工 `workflow.mode` 不同，三种节奏都保留原角色和审批：

- `interactive`：每次最多一批，一批可含多个并行角色。
- `supervised`：新题和新接管默认；批数内连续派发，在进入下一轮、复评转入论文团队、实验交付 partial 或 blocked 时提前返回，由主助手汇报和重新核实授权。
- `autonomous`：可连续跨轮，未设置模式的历史 Commander 保留这一原有行为。并非后台服务。全部模式保留 `--steps`、启动额度、异常、未结算任务、用户暂停、人工选图与结题停止条件；不扩大授权。

## 独立专项任务

适用于已受管课题，包括暂停、已结束的课题。咨询不恢复主线，不改变阶段、冻结交付、论文、实验账本或暂停标记。只调用无工具 Pi 子进程，不能联网查新、执行实验或直接改稿。只在问题与文件范围明确且获授权时派发。默认仅预览：

```sh
python3 commander.py task trial01 --role technical-reviewer --model both \
  --instruction '分别指出最强替代解释及最低成本检验' --input brief.md
```

核对 `models`、`inputs`、`agents_left`，明确同意本次外发后，原命令追加 `--send 预览返回的request值`。校验值只绑定课题、模型、输入和提示，不等于用户授权或一次性令牌；重复发送会重新计数。材料变化先重新预览。`--instruction -` 从标准输入读，避免命令行包含敏感正文。无 `--input` 时不附带课题文件。只允许显式指定本课题内非隐藏、无链接的文稿、文本数据和最多三张 PNG；材料只读，提示上限 180000 字节，不截断。不要提供凭据、私密资料或未授权附件。

| `--role` | 专项任务 |
|---|---|
| technical-reviewer / direction-reviewer | 技术反证、研究方向判断建议 |
| novelty-check / failure-analyst | 已有材料查重分析、负结果归因 |
| evidence-auditor | 核对数字和证据缺口，默认 GPT |
| paper-reviewer | 指定稿件的九维审查；请显式提供正文，必要时附 PNG |
| editor | 给出候选段落，不回写论文 |

其余角色默认 Gemini；`--model gpt` 或 `gemini` 可加 `--copies 1` 至 `3`，`both` 各一份，启动相互隔离。复用同一课题锁、累计启动额度、超时与失败记录。结果与请求存入 `tasks/编号-角色/`，`report` 中 `task` 指相应目录名。单个失败也计数；其他已返回意见保留，不自动重试。主助手应区分意见、可复现实验和正式审稿，不自行将咨询结论登记为事实。

## 接管已有初稿（仅论文复评）

```sh
python3 ar.py trial01 status
python3 commander.py adopt trial01 --target '目标会议及年份' --goal submission --max-agents 15
python3 commander.py status trial01
# 核实材料、进程、预算和外发授权后，前四批共 6 个启动名额：
python3 commander.py resume trial01 --trust-tools --steps 4 --timeout 1800
```

`adopt` 只接受无 Commander 目录的协作课题，要求已按 `paper` 阶段 `empirical` 结题、当前实证及对标仍有效、无未结算任务、末轮三份交接摘要匹配、有 `paper/main.tex`。先备份整个课题，不得同时手工推进。不会初始化、消耗实验额度或启动模型。它在原账本追加一条 `adopt`，新建下一轮的 `review/`，以 `evidence_folder` 引用旧交付，不生成新的实验或覆盖旧轮。`adopted_from` 保留原结题状态，`commander/original/` 备份原稿、已有 PDF、文献表、写作卡和清单等，不是全库备份。现有团队版本目录会阻止接管。

总编按原稿逐节列修改优先级和验收条件。写法、证据和主笔角色另收原 TeX；仍按 180000 字节限制整批检查，不截断。原稿、PDF、文献表的摘要不符或本轮实证失效时停止派发。沿用下文的版本目录、选图、失败恢复和定稿要求。复评决定写入新轮，结题时重验旧轮交付；需要新实验时另行授权转入常规交接，接管不授权自动启动下一实验轮。

## 从预览到执行

```sh
python3 commander.py start trial01 --topic '免训练的低预算 Agent 可靠性研究，不使用私有数据' \
  --target NeurIPS --goal submission --advisors --max-agents 12
python3 commander.py status trial01
python3 commander.py resume trial01 --advice-only
# 检查课题下 commander/*.md，接受下方权限后才执行：
python3 commander.py resume trial01 --trust-tools --steps 5 --timeout 900
python3 commander.py report trial01
```

- 不带授权参数：`start` 写简报、建立账本并开启协作第一轮；`resume` 仅预览，不改上限或清除暂停。授权每次单独给出。
- `--advice-only`：向模型提供当前课题路径、目标、状态和简报；复评时还包括任务单、执行报告，独立评审可见 claims.md、paper/main.tex、paper.md（每文件最多前 6000 字符）。顾问 Pi 无工具、无独立检索能力，不将建议当作论文证据。遇需要工具的阶段停止。
- `--trust-tools`：包括上述授权，另允许代理使用 `read,write,edit,bash`。文件内容、命令结果可能进入远端模型上下文，可能产生费用。请在隔离、最小权限、无私密资料的环境中运行。**不是沙箱**：仅本课题可写、只查公开文献、仅 CPU、禁止付费服务/提交论文/修改预算等是提示约束，不是系统访问控制。不要向不可信输入开放。这里禁用扩展、MCP、自动上下文和会话保存，不代表供应商不保留数据。

## 谁决定下一步

调度器从 SQLite 读取真实阶段，GPT 统筹给出交接建议，不解析模型返回的命令。每次以独立 Pi 进程工作，研究角色按 `GEMINI.md`，执行角色按 `AGENTS.md` 和执行协议。文本声称完成但账本没有预期交接，调度立即停止。

| 阶段 | 一批无工具建议 | 下一批唯一有工具的代理 | 预期交接 |
|---|---|---|---|
| planning | GPT 统筹，可选并行 Gemini 查重建议与理论顾问 | Gemini 规划、核实文献、登记对标、发布 | ready 或 finished |
| ready / executing | 无 | GPT 领取或续做，按冻结任务实现、运行、复现、整理产物 | review |
| review | GPT 统筹，可选并行 Gemini 证据评审与反方 | Gemini 复评、登记决定 | 新一轮 planning、论文团队或 finished |

GPT 指 `openai/gpt-6.3-astra`。Gemini 默认 `google-ai-ultra/gemini-4-neon`；经授权可在 `start`、`resume` 或 `task` 加 `--gemini carbon` 选 `google-ai-ultra/gemini-4-carbon`，或显式 `--gemini neon`。只影响本次派发的全部 Gemini 角色，不持久化、不自动切换，也不重做已成功的角色。专项任务预览与发送要使用同一型号。`--advisors` 在创建时选择，顾问共享同一批次但不共享回答。查重建议不是已查重，独立意见不能替代正式审稿记录。`next` 后不在同一进程继续规划。排版、编译、绘图与复现按需由负责人写入任务单，非固定产物。

`--goal` 取 pilot、mechanism、empirical、submission（默认）。执行前若发布阶段超过目标则停派；研究是否达标仍按 [协作协议](collaboration.md) 和 [证据标准](quality.md) 判断。可提前停止；finished 不等于有论文，submission 不代表已提交或被录用。

## 论文团队：十一批工作，中间由用户选图

目标为 `submission`、阶段 `review` 且 `readiness.empirical=true` 时自动进入。研究复评员更新实证后留在 review，后续按下表派发。与普通的 6000 字符顾问摘要不同，论文团队要发出完整材料；即使无工具的论文角色也不在 `--advice-only` 授权内。`--trust-tools` 会让两个供应商处理稿件及分配的研究材料，请先确认可外发。独立进程不共享会话。手动模式和其他研究目标不自动启动此流程。

| 批次 | 角色与模型 | 输入和交付 |
|---|---|---|
| 1 | director_check · Python + Gemini | Python 重算配对统计、准备证据包并刷新 `report.md`；Gemini 核查主张与反例，存疑时定点回查原件，必要时建立 `claims.md`。 |
| 2 | director_plan · Gemini | 读取核验结果，不重跑核验。维护 `paper/writing.md`、`paper/sources.md`，明确语言、模板、范文和主线。 |
| 3 | director · Gemini | 无工具。根据两份检查点、写作卡及接管的原 TeX，逐节列优先级、修改依据、验收条件与未决问题。 |
| 4 | style · Gemini / evidence · GPT / figure_scout · Gemini | 并行准备写法、证据映射和 10 张相似框架原图。**停止派发，等用户选图。** |
| 5 | figure_brief · Gemini | 读用户指定的 1–2 张图及本文依据，整理绘图单。不代用户选图。 |
| 6 | figure_artist · GPT | 根据绘图单和相同顺序的参考图，画原创 `method.svg` 和高清 `method.png`。 |
| 7 | writer · Gemini | 统一主笔写完整 Markdown，引用并解读方法图。 |
| 8 | technical · Gemini / cross_review · GPT / numbers · GPT | 初稿和新图并行交给两位[九维审稿人](referee.md)，互不看意见。独立核数员另读初稿、claims 和报告，不代替 audit。 |
| 9 | revision · Gemini | 读原稿、方法图、两份评审及核数意见，统一修订和逐条回应。 |
| 10 | typesetter · GPT | 本版目录内排版，`main.tex` 引用 `method.png`；有编译器且安全才尝试编译。 |
| 11 | finalizer · Gemini | 核实主张、图文、原始结果、版本和回应，按实补实验、重写、停止或结题。 |

总编三步各占一批、一个启动名额。每步在 `commander/编号-角色.md` 独立交付；检查章节、结束标记和文件摘要，不代表学术结论正确。`status.director_checkpoints` 列当前轮可复用成果。失败或中断时停止，核查后经授权 `resume` 从缺项继续，不把半成品算作完成。更改写作卡或来源表从规划重做，证据文件变化从核验重做。已交付的检查点本身被改动则停止。旧版已通过且材料仍匹配的单步总编和后续版本继续有效。

完整新流程至少预留 15 个启动名额，选图前 6 个、选图后 9 个。相较旧流程增加 2 个；不自动提高已有上限，`adopt` 默认 13 个不足以完成全部新流程。第 1、2、4（仅调研员）、6、10、11 批开放本机工具。无工具提示超过 180000 字节时不截断，停止派发。图片用 Pi `@文件` 附件；授权前确认可向两个模型提供所选原图和研究材料。程序检查格式、文件摘要、候选数与重复项，不自动判断来源真伪、许可或图意正确性。

### 第一步的本地证据包

```sh
python3 commander.py evidence trial01  # 只读核验并将 JSON 写到标准输出；不派发、不落盘
```

仅适用于实证仍有效、没有在跑或未结算任务的受管论文复评课题。该命令在本地按 `report` 的同一套 `audit` 读取冻结快照、核对文件摘要、从原始配对重算统计，不执行实验脚本，不占运行或代理名额。证据包包含本课题全部运行的 ID 和状态、当前正式场景与全部重复的映射、配对数、基线与候选值、指标方向、增益区间、保护量、胜平负、既有复评与证据位置。负结果保留，失败运行不填测量；未匹配当前正式场景的不自动计入正式结论。包内不复制逐条样本、脚本、调用记录或失败日志；材料仍属私有研究内容，不要公开。

真正授权 `director_check` 时，在启动前重新组包；整份提示连同已有 `claims.md`、接管的原 `paper/main.tex` 和偏好超过 180000 字节，或审计不通过时，不截断、不派发。通过后刷新 `report.md` 并保存 `commander/编号-evidence.json`，成功交接后 `status.evidence_packet` 指向核验包，包与检查点一同校验。仅生成包不表示 Gemini 已完成判断。此步骤只开放 Pi `read`，缺 `claims.md` 时另开放 `write` 用于新建主张表，均不开放 `bash` 和 `edit`；不是操作系统沙箱。模型只按疑点回查，须区分自动重算、本人回查和未核实项。后续步骤的分工、权限和人工选图不变。

### 人工选图

第 4 批后 `python3 commander.py status trial01` 显示 `figures.waiting=true`、`figures.page` 和图库编号。打开本地选图页，点击放大，按顺序选主参考和可选辅助参考。告诉助手图号，或复制页面底部生成的命令在仓库根目录执行。页面不自动提交，反复 resume 也不会代选。

```sh
# 示例，图库编号由页面给出。不需要额外 API 或网页服务器。
python3 commander.py select-figures trial01 --gallery 0123456789abcdef 7 2
# 只登记选择，不会启动任何模型。确认后继续，按累计用量核对上限：
python3 commander.py resume trial01 --trust-tools --steps 7 --max-agents 22
```

图库保存在 `paper/references-编号/`，含来源、页码、图号、借鉴理由和 10 张 PNG。收集不齐时查 report 与调研输出，保留已收集项后恢复。图库不得公开发布或直接入稿。选图按图库绑定，旧页命令不能用于新一版。结题前可重新选择，改变顺序也会使后续任务改用对应版本。方法图失败时保留原件；不要手动覆盖目录。实际图意由 Gemini 按[绘图协议](writing.md)确定。

`status` 的 `next_agents` 给出下一批；`edition` 指向 `paper/edition-编号/`。目录内 `draft.md` 是送审原稿，`review.md` 汇总两份评审与核数，`paper.md` 是修订稿，`response.md` 是回应，`main.tex` 是排版源码。单份意见及排版日志见 `commander/`。结题前要用本版 `review_file` 登记 readiness。本版另有 `figure-brief.md`、`method.svg`、`method.png`，登记后这八份文件改动会使实证复核过期，不自动重启已结束课题。

同轮、同材料的成功工作可以复用；失败只重派缺项。不要覆盖交付原件。更新写作卡或其他源材料触发新版本；需要新实验必须由研究负责人走 `next`。若只需改稿，负责人在写作卡记录修改要求，留在 review。对新数据或实质改动不能沿用旧稿的评审结论。没有自动投稿。

## 实时进度与无活动检测

需要支持 `pi -p --mode json` 的 Pi。示例（仅在已授权的情况下执行）：

```sh
python3 commander.py resume trial01 --mode supervised --trust-tools --steps 2 \
  --gemini carbon --heartbeat 30 --timeout 1800
# 若当前界面缓冲标准错误，可在另一终端查询：
python3 commander.py status trial01
python3 commander.py brief trial01
```

- 默认每 30 秒在标准错误打印每位代理的 PID、阶段、已用时间、无事件时间、工具次数和文本输出量。`--heartbeat 60` 可调整间隔。`status.live` 是运行中各角色最近一次记录，不是进程存活证明。看 `progress.at` 判断记录是否过时。正常结束时 `live` 为空；历史见 `report`。
- `commander/编号.events.jsonl` 在收到工具开始、结束、模型重试和心跳时刷新，可用 `tail -f` 跟踪。默认只记时间、工具名、成功与否、输出量等，不记提示、参数、思考内容或工具原文。最终交付只取正常完成的最后一条助手回答。仅在确认可保存工具文本时加 `--log-tool-output`，每次工具结束附前 2000 字符到本地事件日志（权限 0600），可能包含敏感数据，不进入 `status`，不要公开。日志不是实验凭证。
- 失败时查 `status.diagnostics`、`report` 和事件日志。Pi 返回错误、自动重试和退出时，只保留预设类别（如请求限流、上下文超限、权限、网络、服务端异常）、内部重试次数和退出状态，不保存原始服务错误或标准错误。无法识别则标明未知；分类基于错误信号，并非根因证明。内部重试不等于 Commander 重派，不另扣启动名额。旧日志缺少的诊断不能追溯恢复。
- 连续 300 秒无 Pi 事件会提醒，默认不因静默取消。明确需要时可加 `--idle-timeout 600`，连续 600 秒无事件就终止该代理，记失败，不自动重试。心跳不重置无活动时间；有事件也不延长 `--timeout`。长计算、服务端等待可能没有事件，静默不等于死锁。
- `Ctrl+C`、`SIGTERM`、`SIGHUP` 中断当前派发时，终止尚在运行的代理进程组，记录 `interrupted`，不退额度。每位代理另有独立监护进程；即使 Commander 被强杀，监护进程也会在发现父进程退出后清理对应进程组。强杀可能来不及更新账本；监护进程也被强杀或任务自行脱离进程组时不能保证清理。仍需先核查进程、日志和实验，再按下方流程恢复。希望当前批正常做完请用 `pause`。

## 限额、暂停与故障

- `--steps` 默认 5 批，通常一轮。`--max-agents` 累计默认 12 个 Pi 启动名额；一轮通常 5 个，含可选顾问为 9 个。启动前整批预占，失败也计数，整批不够则停。`insufficient` 表示不足。`resume ... --trust-tools --max-agents 18` 将累计上限改成 18，不是再加 18。此预算**不是**请求数、token、费用、训练时间或 `ar.py` 的实验/API 预算。每个有工具代理可能多次请求模型。
- 另一个终端 `python3 commander.py pause trial01` 请求当前批结束后暂停，不中断实验。`status` 看阶段、余额和下一批；`report` 另含启动历史与证据缺口。标准输出为 JSON，进度在标准错误。前台进程退出后没有后台常驻调度。课题锁仅阻止其他 Commander 同时派发，不拦截人工 `ar.py`。
- `--timeout` 每个进程默认 900 秒，超时尝试终止其进程组。先核查现存进程、`ar.py ID status`、`show` 与运行目录。不要自动重发不明实验。失败后用 `resume` 从实际阶段恢复，已成功的同一交接序号顾问不会重跑。若调度器自身崩溃导致记录仍为 running，确认无残留进程和未结算实验后，可用 `python3 commander.py recover trial01 --checked` 仅登记 interrupted，不派发、不解除暂停；只有明确授权恢复主线才用 `resume --recover`。脱离进程组的任务需单独处理。
- `commander/state.json` 保存授权上限、目标与派发历史，编号 Markdown 为模型最终输出。`status: ok` 仅表示进程返回非空内容；工具代理另核对 `handoff`。实际结论以账本、冻结文件和原始运行记录为准。所有资料本地明文，备份整个课题，不提交到 Git。
