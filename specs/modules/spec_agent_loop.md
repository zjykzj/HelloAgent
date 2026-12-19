# Module Spec: Agent 循环（helloagent/agent.py）

> **Version:** v1.0 | **Last Updated:** 2026-12-19

## 1. 职责

维护进程内消息历史，驱动 Agent 循环（模型决策 ↔ 工具执行），实现最大轮数护栏与失败回滚。
对外暴露 Agent facade（见 `interfaces/spec_agent_facade.md`）。

## 2. 循环语义

`chat(message)` 流程：

1. 校验 `message` 是字符串且可编码为 UTF-8；否则抛出 `ValueError`（不修改历史）；
2. 记录本轮起点 `start = len(history)`，追加 user 消息；
3. 循环（最多 `max_tool_rounds` 轮）：
   - 调用 `llm.complete(history, get_schemas())`；若抛出异常，执行
     `del history[start:]` 回滚本轮新增消息后上抛；
   - 追加 assistant 原始消息 `reply.raw` 到历史；
   - 若 `reply.tool_calls` 非空：
     - 逐个调用工具网关 `call(name, arguments)`；
     - 记录 `ToolCallRecord(name, arguments, result)`；
     - 把结果序列化为 `role="tool"`、`tool_call_id=call.id` 的消息追加回历史；
     - 继续下一轮循环；
   - 若没有工具调用：
     - 返回 `AgentResponse(text=reply.text or "", steps=steps)`；
4. 循环次数用尽仍有工具调用 → 抛出
   `AgentError("达到最大工具调用轮数(N)，已中止")`；
5. `AgentError` 不回滚历史，已追加的 `tool_calls` 均有对应 tool 结果，保证历史配对完整。

## 3. 消息历史

- 历史为 `list[dict]`，首条为 system 提示词，跨 `chat()` 调用保留；
- 每轮追加顺序：user → assistant（可能带 `tool_calls`）→ tool（每个工具一条）→ … → 最终 assistant 文本；
- 某个 assistant 消息含多个 `tool_calls` 时，按返回顺序逐一执行并回传；
- 消息历史只保存在当前进程内，不写入磁盘。

## 4. 工具结果序列化

- 成功 → `json.dumps(data, ensure_ascii=False)`；序列化失败退化为 `str(data)`；
- 失败 → `"错误: {error}"`。

## 5. 系统提示词

默认系统提示词包含：

- 角色定位（命令行编程助手）；
- 当前工作目录与操作系统；
- 工具使用约定：`Read`、`Glob`、`Grep` 及各自用途；
- 不确定文件内容时先使用工具查看；
- 工具返回错误时向用户解释原因并尝试调整；
- 回答简洁、使用中文。

系统提示词不读取项目记忆文件，也不写入消息历史之外的位置。
