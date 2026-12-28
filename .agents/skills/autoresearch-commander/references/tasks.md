# 专项咨询：不触碰研究主线

用户只想讨论时先在当前会话回答。用户要求另请模型时，先确认课题已接入 Commander、选择最少材料。预览不派发。下例假设指定版本确实存在，实际由 `status` 的 edition 和用户指示确定。

```sh
python3 commander.py task trial01 --role paper-reviewer --model both \
  --instruction '评估最可能的拒稿原因，区分补实验和改写' \
  --input paper/edition-0021/paper.md --input paper/edition-0021/method.png
```

1. 用 `technical-reviewer` 审查技术与反例，`direction-reviewer` 分析转向，`novelty-check` 对比已有材料，`failure-analyst` 归因，`evidence-auditor` 核数，`paper-reviewer` 九维评审，`editor` 输出局部候选改稿。不要把咨询意见登记为正式研究决定。改稿按需只给 Gemini。核数需显式提供证据。
2. `--model gemini` 或 `gpt` 可加 `--copies 2` 或 `3`；`--model both` 各一份。各进程互不看答案。只发送显式 `--input` 和问题、角色说明；题目敏感时 `--instruction -` 从标准输入读，不经命令行传递正文。不发送密钥、私人材料、未经确认的原图。不能通过目录遍历、隐式扫描扩大范围。
3. 对照预览返回的 `models`、`inputs`、`agents_left`，告知预计启动数。获本次明确授权后，用完全相同参数追加 `--send 预览的request值`。预览码仅校验内容，不等于用户同意。同一问题若用户已明确指定模型、材料和调用范围，不重复询问。材料变化则重新预览核对。失败已计费的可能性不能排除，不自动重发整批。
4. 读 `results` 文件，分别列共识、分歧、依据和能改变判断的最低成本验证。不要替用户把建议写回原文、切换阶段或增加实验。任务保存在课题 `tasks/`，不替代正式评审。若有并发运行、状态不明或预算不足，停下报告。
