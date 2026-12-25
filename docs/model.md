# 可选模型 API

Codex 负责日常科研工作，额外接口只在需要批量处理、交叉评审或模型实验时启用。该适配器只连接 [OpenAI Chat Completions](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create)。不复用桌面登录令牌。用户选择支持该接口、system 消息和 max_completion_tokens 的模型。没有模型密钥时全部本地功能和请求预览仍可使用。

准备 JSONL，每条含唯一 id 和 text，示例见 [api.jsonl](../examples/api.jsonl)。只发送指定 text、对应角色指令及模型参数，不会自动发送整个知识库。review 用于评审，extract 用于提取论文，predict 用于单条任务推理。交叉评审时另选合适模型，仅提供必要证据，遮去原作者自评。

```sh
python3 ar.py exploration api examples/api.jsonl --model preview --mode review --tokens 800
```

预览不联网。它显示请求数、请求体字节数与最大生成 token 数。preview 只作占位。每条请求体不超过 100000 字节，单条生成上限 1–4096。输入也可能产生费用，字节数不能直接换算成金额。本项目限制次数与输出上限，无法保证人民币或美元上限。

只有在已确认材料可以外发且同意费用后，才将密钥作为进程环境变量 OPENAI_API_KEY 注入，在 AR_MODEL 环境变量中选择模型，并按实际授权设置课题累计次数上限。不要将密钥写入聊天、脚本、仓库或研究数据库。下方示例允许本课题累计一次调用。

```sh
python3 ar.py exploration budget '已批准一次公开材料评审' --calls 1
python3 ar.py exploration api examples/api.jsonl --model "$AR_MODEL" --mode review --tokens 800 --send
python3 ar.py exploration show api-example-review
```

发送必须显式加 --send。请求设置 store=false，服务商对数据的处理仍受实际服务条款约束。每条在发送前占用额度，失败后停止，没有自动重试。成功且请求内容完全相同的条目会跳过。超时、截断、状态不明或同 ID 请求内容改变时先检查历史，再决定是否用新 ID。返回的文本、用量字段和请求摘要只保存在课题数据库，API 输出不自动变为文献依据或实验结论。

大批量任务建议拆成小批，先跑一条估计实际费用与格式。当前为串行请求，不包含托管 Batch 作业或并发服务。
