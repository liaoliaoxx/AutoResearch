# Commander：有限轮次的前台调度

Python 3.10+，macOS / Linux，使用本机 PATH 中可信的 `pi`。先用 `pi --list-models` 确认两个模型，分别登录。高推理使用 `--thinking high`，不自动降级或换供应商。原 `ar.py` 仍可独立使用，不依赖 Pi。只管理由 `commander.py start` 新建的课题，不接管旧账本。所有命令使用同一个 `AR_HOME`（默认 `projects/`）。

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

GPT 指 `openai/gpt-6.3-astra`，Gemini 指 `google-ai-ultra/gemini-4-neon`。`--advisors` 在创建时选择，顾问共享同一批次但不共享回答。查重建议不是已查重，独立意见不能替代正式审稿记录。`next` 后不在同一进程继续规划。排版、编译、绘图与复现按需由负责人写入任务单，非固定产物。

`--goal` 取 pilot、mechanism、empirical、submission（默认）。执行前若发布阶段超过目标则停派；研究是否达标仍按 [协作协议](collaboration.md) 和 [证据标准](quality.md) 判断。可提前停止；finished 不等于有论文，submission 不代表已提交或被录用。

## 论文团队：不改变研究轮次的七批工作

目标为 `submission`、阶段 `review` 且 `readiness.empirical=true` 时自动进入。研究复评员更新实证后留在 review，后续按下表派发。与普通的 6000 字符顾问摘要不同，论文团队要发出完整材料；即使无工具的论文角色也不在 `--advice-only` 授权内。`--trust-tools` 会让两个供应商处理稿件及分配的研究材料，请先确认可外发。独立进程不共享会话。手动模式和其他研究目标不自动启动此流程。

| 批次 | 角色与模型 | 输入和交付 |
|---|---|---|
| 1 | director · Gemini | 核对证据，准备 `claims.md`、`paper/writing.md`、`paper/sources.md` 和 `report.md`。写作卡明确语言、模板、范文和主线。 |
| 2 | style · Gemini / evidence · GPT | 并行准备结构建议与主张、图表、运行映射。 |
| 3 | writer · Gemini | 统一主笔写完整 Markdown，含图注、表格、引用。 |
| 4 | technical · Gemini / cross_review · GPT / numbers · GPT | 同一份初稿并行交给两位[九维审稿人](referee.md)和独立核数员。前两者只见稿件及评审要求，互不看意见。核数员另见 claims 和报告，不代替 audit。 |
| 5 | revision · Gemini | 读原稿、两份评审及核数意见，统一修订，逐条回应，保留未解决风险。 |
| 6 | typesetter · GPT | 只在本版目录排版，交付 `main.tex`；本地有可用编译器且输入安全才尝试编译。是否生成 PDF 查排版记录。 |
| 7 | finalizer · Gemini | 核实主张、原始结果、版本和回应，按实补实验、重写、停止或通过现有投稿前检查。 |

额外预留至少 10 个 Agent 名额和 7 批，例如累计已用 9 个可用 `python3 commander.py resume trial01 --trust-tools --steps 7 --max-agents 19`。第 2–5 批没有工具，按上下文计划传递材料；单文件超过 500000 字节或无工具提示超过 180000 字节时停止，不截断。评审只见文本，不等于核对图像或版式。标题格式与文件检查不能保证意见正确，必须人工或由负责人核实。

`status` 的 `next_agents` 给出下一批；`edition` 指向 `paper/edition-编号/`。目录内 `draft.md` 是送审原稿，`review.md` 汇总两份评审与核数，`paper.md` 是修订稿，`response.md` 是回应，`main.tex` 是排版源码。单份意见及排版日志见 `commander/`。结题前要用本版 `review_file` 登记 readiness。登记后上述五份文件改动会使实证复核过期，不自动重启已结束课题。

同轮、同材料的成功工作可以复用；失败只重派缺项。不要覆盖交付原件。更新写作卡或其他源材料触发新版本；需要新实验必须由研究负责人走 `next`。若只需改稿，负责人在写作卡记录修改要求，留在 review。对新数据或实质改动不能沿用旧稿的评审结论。没有自动投稿。

## 限额、暂停与故障

- `--steps` 默认 5 批，通常一轮。`--max-agents` 累计默认 12 个 Pi 启动名额；一轮通常 5 个，含可选顾问为 9 个。启动前整批预占，失败也计数，整批不够则停。`insufficient` 表示不足。`resume ... --trust-tools --max-agents 18` 将累计上限改成 18，不是再加 18。此预算**不是**请求数、token、费用、训练时间或 `ar.py` 的实验/API 预算。每个有工具代理可能多次请求模型。
- 另一个终端 `python3 commander.py pause trial01` 请求当前批结束后暂停，不中断实验。`status` 看阶段、余额和下一批；`report` 另含启动历史与证据缺口。标准输出为 JSON，进度在标准错误。前台进程退出后没有后台常驻调度。课题锁仅阻止其他 Commander 同时派发，不拦截人工 `ar.py`。
- `--timeout` 每个进程默认 900 秒，超时尝试终止其进程组。先核查现存进程、`ar.py ID status`、`show` 与运行目录。不要自动重发不明实验。失败后用 `resume` 从实际阶段恢复，已成功的同一交接序号顾问不会重跑。若调度器自身崩溃导致记录仍为 running，确认无残留后再加 `--recover`，保留 interrupted 记录。脱离进程组的任务需单独处理。
- `commander/state.json` 保存授权上限、目标与派发历史，编号 Markdown 为模型最终输出。`status: ok` 仅表示进程返回非空内容；工具代理另核对 `handoff`。实际结论以账本、冻结文件和原始运行记录为准。所有资料本地明文，备份整个课题，不提交到 Git。
