---
name: autoresearch
description: 在 AutoResearch 仓库中用 Codex 和本地研究账本推进低预算机器学习科研。适用于从宽泛兴趣发现问题、文献与跨领域技术迁移、设计和运行配对小试、基于证据写论文或续做已存课题。普通问答、单纯翻译和项目代码维护无需使用。
---

# AutoResearch

先确定用户要达到的阶段。下面的 `ID`、文件名和引号里的内容均为示意，替换为真实值。仓库根目录下执行 `python3 ar.py list`。无法确定继续哪一个且会混淆时再询问。若首次启动，用 `python3 ar.py ID init '研究兴趣与限制'`，将资源、可用证据、排除项和本次交付写进 `projects/ID/brief.md`。不把教学样例作为研究依据。

续做先执行 `python3 ar.py ID status`，读 `projects/ID/progress.md`、brief.md 与最近的人工笔记。对 started 或 failed 任务通过 `show 任务ID` 和运行目录核实，先搞清楚是否已消耗资源。不要自动重发。已排除方案只在出现新证据时重开。

按需选择路径，命令与字段见仓库 [README](../../../README.md)。

- 方向、技术、论文、失败日志 → 读 [调研和立项](references/discovery.md)。手中没有可验证的现象时，先交付最短核实办法。保持一个核心问句，难点数量由证据决定。
- 小试、实验、复核 → 读 [验证和写作](references/evidence.md)。助手负责思考，脚本负责执行和计算。请求只到设计阶段时不启动实验。
- 续写与评审 → 先重算报告，再读 [验证和写作](references/evidence.md) 的写作部分。结论强度不得超过证据。
- 只有用户要求外部模型且授权范围覆盖材料与成本，才使用仓库 API 适配器。文献检索可按用户指定的范围独立进行。API 反馈没有执行权限。

每个有意义的判断执行 `python3 ar.py ID decide 补证 '观察与依据' '下一次能改变决定的动作'`，也可用继续、收窄、放弃、修复或重审。基于成功运行时追加 `--run 运行ID`。失败要写明排查依据。需要共享时执行 `python3 ar.py ID report`，为用户链接当前成果。笔记放在课题目录，避免编辑自动生成的 progress.md 和 report.md。
