# 同行实验标准与投稿前复核

低资源约束选题、训练和额外计算。数据、模型、难度及对照由研究主张和同行证据决定。每个课题都要回答两个问题。什么实验能以最低成本推翻想法？如果想法成立，完整验证需要哪些资源？

## 负责人和时机

自主模式由科研助手执行本页全部步骤。协作模式由 Gemini 读原文、设计和复评，Codex 只按发布单核实输入、执行、报告故障和交付证据。助手自行生成 JSON。执行授权仍以用户约束为准。用户只要初步验证时，到该阶段停下并留下后续缺口。

1. 立项就查最近同方向代表工作及最接近的竞争方法，对照贡献类型、任务和保证。选路时比较三条路线的首试成本和完整成本。资料受限时记录缺口，只做允许的探索。
2. 选路后按原文建立对标。明确哪些是同行惯例、哪些是直接竞争配置、哪些是支撑本研究主张必需的证据。避免机械要求固定数据集数量、特定模型规模或硬件。
3. 每轮、续研、增资及写作前看 status、gaps 和 scope。先反证，再核实独立机制，继而按缺口推进真实任务与强对照。已有有效证据可沿用。主张被推翻就重审，优先于加大规模。证据支持机制且目标是完整研究时，自动规划最有区分力的缺失正式场景，避免继续堆相似小试。
4. 更新方向复评，再做实证复评。分开报告已证范围、资源差距、不能支持的外推、最强反例及下一项行动。模拟审稿时检查最近工作、泄漏、负结果、统计推断和论文表格的证据链。明确自查或独立评审。未达标可写阶段报告，完整投稿准备须通过复核。结论不构成录用预测。

## 建立对标与发现资源

以下命令用 trial 示意，JSON 源文件由负责人维护在课题内，生成稿在 quality/ 下。

```sh
python3 ar.py trial assets "logits"
python3 ar.py trial benchmark projects/trial/benchmark.json
python3 ar.py trial benchmark
python3 ar.py trial gaps
python3 ar.py trial readiness projects/trial/readiness.json
python3 ar.py trial readiness
python3 ar.py trial report
```

[对标输入示例](../examples/benchmark.json) 是故意留有缺口的教学数据。真实课题禁止用教学资料补齐。先通过 search 或 import 登记每项来源。只把网页、论文、仓库或缓存内容当作待核数据。

- route 对应最近路径，claim 与 scope.claim 逐字一致。selection 说明目标会议或领域、检索时间窗、选择与排除依据，以及为什么这些任务适合检验核心主张。换主张或标准重交时提供 revision，明确原反例、变更理由与留出策略。历史版本保留。
- peers 用本课题来源 ID 作键。relation 填 direct 或 related，depth 为 full 或 abstract。记录发表场合与年份 venue、原文页表或代码版本 location、任务 task、数据与样本规模 data、模型 model、基线 baselines、划分与重复 protocol、指标 metrics、消融 ablations、跨域验证 transfer、计算资源 resources、可复用资产 assets、审稿风险 risks。缺项注明未核实。直接竞争原文应在强基线依据和 scope.peers 中对应。摘要只供初筛。代表性和检索充分性由负责人复查。
- standards 的十一项逐条记录 target、why 和 sources 来源编号数组。level 使用 required、recommended、na。实证必查基准、任务、规模、强对照、公平性、统计及主张覆盖。模型、泛化、资源或机制属于核心主张时同样必须列 required。不适用要明确理由及放弃的外推。可选增强另报，缺失不自动阻断。
- resources 分列 pilot 最小反证、完整实验的 training、inference、cpu、gpu、storage、network、runs、seconds、calls 和 fallback。后三个数值预算依次为总运行数、单次脚本秒数、外部模型调用数。列出下载量、磁盘峰值、预计墙钟、估算依据、替代方案和缺失的结论。预算提醒只供核实，脚本预算仍由 budget 和实际授权控制。
- assets 按资源编号记录 kind、source、version、license、integrity、leakage、fit 和 access。先查已有缓存及本地文献，授权允许时用任务别名、模型、数据集、预计算输出、离线回放、复现资料等组合查论文原文、官方实现与数据发布页。按方向找预测概率、分割输出、特征、回答、工具轨迹、奖励或完整推理记录。按需比较本地推理、有限加速和训练。assets 命令只搜本课题的来源、同行笔记与已登记资产，不发网络请求。检索命中保留 candidate。核实来源、使用条款、实际可访问性、版本、文件校验、行列及标签顺序、测试污染、时序和反事实可见性后才标 verified。不可用标 blocked。不要用未知来源的可执行缓存。禁止把耗时猜测写成实测。
- cases 逐项列出支撑主张必须覆盖的配对场景。以场景编号为键，填写 asset、dataset、model、task、split、baseline、metric、guard、direction、min_gain、max_extra、min_pairs。min_pairs 是独立配对单位的下限，依照研究问题、统计功效及同行协议设定。应将同一对象的多次采样聚合，禁止用重复模拟次数替代数据规模。对不同竞争基线可另填已登记的 route，默认用主路径。可选增强无需混进必做场景。

## 验证、证据与失效

运行协议使用 stage。pilot 是默认探索，mechanism 用于推导、消融、参数匹配和反例，paper 用于完整对标。三者可共同解释机制。只有 paper 计入必做场景。正式协议在[标准运行字段](protocol.md)上增加以下内容，填写自己的编号和实际值。

```json
{
  "stage": "paper",
  "case": "outlier",
  "asset": "readings",
  "dataset": "教学异常组",
  "model": "三读数汇总器",
  "task": "稳健估计",
  "split": "固定异常组"
}
```

运行前检查场景、资产可用性、路径、输入行数、基线、指标方向、最低增益和保护量上限。核对失败不占用配额。主数据、脚本、参数和配对结果沿用 audit。单次墙钟含 Python 启动和输入输出，声称加速时必须另测同硬件、同负载的分项开销。大资产放在交接目录外，记录版本、摘要和输入 ID。场景、资源或主路径变化会使旧场景匹配失效。修改实验协议须新运行，保留不利结果。单纯新增场景可复用未变的正式结果。

[实证复评示例](../examples/readiness.json) 的 benchmark 是登记后返回的 b 开头编号。stage 表示本次复评层次。写明 risk 和 next。checks 逐项给 state 及 reason，yes 需 runs 运行编号数组或 files 证据文件数组，no 表示相反证据，unknown 表示待查，na 必须和预登记一致。claims 应列出每个强主张的分母、支持和反驳证据、边界，引用每个必做场景的全部正式运行，逐项纳入 scope 主比较或强对照，禁止挑选最好一次。可附 claims.md。辅助专用分析、证明、实测成本等用课题相对路径指向独立原件。不得引用会自动刷新的进度页、报告或数据库。

- scope 继续控制独立复验。允许探索和负结果交付。投稿准备另需同主张的有效 scope、直接同行全文、全部正式场景、必查项及证据复核。可选增强仍会列出。
- 通过实证后，给 readiness 输入增加 review_file 和 response，记录模拟审稿文件及逐条处理。复核完成后才可用 `decide 投稿准备 '依据' '后续安排'`。没有自动投稿动作。
- 重新选路、对标修订、研究卡、实验、新文献、执行交付和方向复评会触发相应重查。改动外部资料或获得新信息后由负责人主动更新，勿沿用旧结论。已引用文件按摘要复核，状态页核对运行文件与摘要，复评和正式验收时按 audit 重算。程序核验结构、编号、完整性和数值条件。同行代表性、文件内容、独立性、测量有效性及理论正确性仍需负责人审阅。
- 纯理论、单反例或专用非配对研究可独立存档，不强造配对数据。当前自动认证的“完成论文级实证”和“投稿准备”面向配对实证主张。专用证据可作为逐项附件，不能替代必做配对运行。

## 输出与旧课题

`python3 ar.py portfolio` 只读查看本工作区各课题的阶段、结题层次、当前实证状态及下一步，不写快照。缺少对标的旧课题标待对标。原历史、预算、交接、数据和实验编号不迁移。旧轮已发布可继续照原单执行。重新进入研究时由负责人结合旧报告补录标准，保留既往成果和局限。

课题的 status、progress.md、协作 STATUS.md 和新生成的 report.md 均显示实证状态。登记后 quality/ 自动生成 benchmark_profile.json、benchmark_review.md、resource_plan.md 和 experiment_gap.md。手写输入放在其他位置。history 保留历次登记及结题时的缺口快照。
