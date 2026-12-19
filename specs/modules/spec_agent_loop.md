# Module:Agent 循环与会话(helloagent/agent.py)

> **Version:** v2.0 | **Last Updated:** 2026-12-19

## 1. 职责

维护会话历史;驱动 Agent 循环(LLM 流式决策 ↔ 工具执行);执行权限策略;
把完成的会话写入 Session;支持上下文压缩与项目记忆注入。
对外暴露 Agent facade(见 `interfaces/spec_agent_facade.md`)。

## 2. 循环语义

`chat(message, on_event)` 流程:

1. 校验消息可编码为 UTF-8;否则抛 `ValueError`(不修改历史);
2. 记录本轮起点 `start = len(history)`,追加 user 消息;
3. 循环(上限 `MAX_TOOL_ROUNDS`,默认 10):
   - 调用 `llm.complete(history, get_schemas(), on_text_delta=...)`:
     - 文本增量通过 `TextDelta` 事件转发给 `on_event`;
   - 追加 assistant 原始消息到历史;
   - 若有 `tool_calls`:
     - 逐个处理:查询 `get_spec(name)` 判断 `read_only`;
     - 非只读且不在已记住的 allowlist 中时调用 `permission_handler`;
     - `DENY` → 不执行,生成失败 `ToolResult("用户拒绝了工具调用")`;
     - 允许 → `ToolStart` 事件 → `call(name, arguments)` → `ToolEnd` 事件;
     - 记录 `ToolCallRecord`,把结果序列化后作为 tool 消息追加回历史;
     - 继续循环;
   - 无 `tool_calls`:
     - 返回 `AgentResponse(text=..., steps=steps)`;
4. 超过上限 → 抛 `AgentError("达到最大工具调用轮数(N)")`;
5. 成功返回前,若绑定 session,则持久化非 system 消息。

事件顺序约定:`TextDelta` 只在模型文本增量时发出;`ToolStart` 在权限允许后、执行前;
`ToolEnd` 在该工具记录生成后发出(包括被拒绝的情况)。

## 3. 会话历史

- 历史为 `list[dict]`,首条为 system 提示词,跨 `chat()` 调用保留;
- 每轮 append:user → assistant(可能带 `tool_calls`)→ tool(每个工具一条)→ … → 最终 assistant 文本;
- **异常回滚**:`LLMError` 或 `ChatAborted` 时执行 `del history[start:]`,回滚本轮新增消息;
- `Max rounds` 抛错时历史中已有的 tool_call 均有对应 tool 结果,无悬挂状态;
- `reset()` 清空至仅剩 system,并同步清空绑定 session 的存储;
- 绑定 session 时,初始化把 session 中已保存的非 system 消息恢复到 system 之后。

## 4. 工具结果序列化

- 成功 → `json.dumps(data, ensure_ascii=False)`,序列化失败退化为 `str(data)`;
- 失败 → `"错误: {error}"`。

## 5. 系统提示词与项目记忆

- 系统提示词包含:角色定位(迷你 Claude Code 编码助手)、当前工作目录与平台、
  工具使用约定、权限与错误处理约定、简洁中文回复要求;
- 启动时若配置的项目记忆文件(默认 `CLAUDE.md`,位于当前工作目录)存在,
  读取其文本并注入系统提示词;超过 20000 字符时截断并注明;
- 恢复会话时系统提示词重新生成,不保存到 session 文件。

## 6. 上下文压缩

`compact() -> str`:

1. 无非 system 历史消息时,不发 LLM 请求,返回空字符串;
2. 构造摘要请求:摘要系统提示 + 当前非 system 历史 + 一条要求压缩为要点的 user 指令,
   工具列表传空,不使用流式回调(实现仍走 `LLMClient.complete`);
3. 用返回文本作为摘要,把历史替换为 `[system, {"role": "assistant", "content": "[对话摘要]\n" + summary}]`;
4. 若绑定 session 则保存;成功返回摘要文本;
5. LLM 调用失败时保持原历史不变,抛出 `LLMError`。

## 7. 可观测性

`ToolCallRecord {name, arguments, result, elapsed}` 随 `AgentResponse.steps` 返回,
同时通过 `ToolEnd` 事件交给交互层展示。
