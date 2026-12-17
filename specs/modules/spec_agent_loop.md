# Module:Agent 循环与会话(scratch/core/agent.py)

> **Version:** v1.0 | **Last Updated:** 2026-12-17

## 1. 职责

维护会话历史;驱动 Agent 循环(LLM 决策 ↔ 工具执行);
对外暴露 Agent facade(见 interfaces/spec_agent_facade.md)。

## 2. 循环语义

`chat(message)` 流程:

1. 用户消息入历史
2. 循环(上限 MAX_TOOL_ROUNDS,默认 10):
   - LLM 决策(附全部工具 schema)
   - 有工具调用 → 逐个执行并回传结果(含耗时记录)→ 继续循环
   - 无工具调用 → 最终答复,返回
3. 超过上限抛 `AgentError`("达到最大工具调用轮数")

单请求多步是循环的自然结果(如 "(3+5)×2" 先 add 后 multiply);
澄清提问是零工具调用轮次的自然结果。

## 3. 会话历史

- 历史为 `list[dict]`,首条为 system 提示词,跨 `chat()` 调用保留(多轮指代)
- **LLM 调用失败(非瞬时错误)时:回滚本轮历史**(删除本轮 user/tool 消息),返回错误文本而非抛异常——防止悬挂 tool_call 脏状态
- `reset()` 清空至仅剩 system

## 4. 错误与护栏

| 场景 | 行为 |
|---|---|
| 工具返回 ok=False | 错误消息回传 LLM,由其向用户解释 |
| LLM 调用失败 | 回滚本轮 + 返回"模型服务调用失败"文本 |
| 达到最大轮数 | 抛 AgentError |
| 工具结果序列化 | 成功给 JSON 数据(失败退化为 str);失败给 `"错误: {error}"` |

## 5. 系统提示词

角色:计算助手。规则:① 必须调用工具,不心算;② 单请求可多步调用;
③ 工具错误(如除零)友好解释;④ 与计算无关礼貌拒答、不调工具;⑤ 简洁中文。

## 6. 可观测性

`ToolCallRecord {name, arguments, result, elapsed}`:每次工具调用的过程记录,
随 AgentResponse.steps 暴露;CLI `--verbose` 展示。
