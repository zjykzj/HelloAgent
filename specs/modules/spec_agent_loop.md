# Module Spec: Agent 循环（helloagent/agent.py）

> **Version:** v3.0 | **Last Updated:** 2026-12-26

## 1. 职责

维护进程内消息历史，驱动 Agent 循环（模型决策 ↔ 确认 ↔ 工具执行），实现最大轮数护栏与失败回滚。
对外暴露 Agent facade（见 `interfaces/spec_agent_facade.md`）。
确认步骤位于模型提出工具调用请求之后、工具网关执行之前；路径边界由文件工具执行，不由本模块承担。

## 2. 循环语义

`chat(message)` 流程：

1. 校验 `message` 是字符串且可编码为 UTF-8；否则抛出 `ValueError`（不修改历史）；
2. 记录本轮起点 `start = len(history)`，追加 user 消息；
3. 循环（最多 `max_rounds` 轮）：
   - 调用 `llm.complete(history, schemas())`；若抛出异常，执行
     `del history[start:]` 回滚本轮新增消息后上抛；
   - 追加 assistant 原始消息 `reply.raw` 到历史；
   - 若 `reply.tool_calls` 非空：
     - 逐个处理工具调用：
       - 查询 `tools.registry.requires_approval(name)`；
       - 若需要确认：调用 `request_approval(name, arguments, approver=self._approver, workspace_root=self._workspace_root)`；
         - 决定为拒绝：不调用工具网关，生成 `ToolResult.failure("用户拒绝执行")`，确认状态 `denied`；
         - 决定为允许：调用工具网关 `call(name, arguments)`，确认状态 `approved`；
       - 若不需要确认：直接调用工具网关 `call(name, arguments)`，确认状态 `not_required`；
     - 记录 `ToolCallRecord(call_id, name, arguments, result, approval)`；
     - 把结果序列化为 `role="tool"`、`tool_call_id=call.id` 的消息追加回历史；
     - 继续下一轮循环（被拒绝的调用同样产生一条工具结果消息）；
   - 若没有工具调用：
     - 返回 `AgentResponse(text=reply.text or "", steps=steps)`；
4. 循环次数用尽仍有工具调用 → 抛出
   `AgentError("达到最大轮数(N)，已中止")`；
5. `AgentError` 不回滚历史，已追加的 `tool_calls` 均有对应 tool 结果，保证历史配对完整。

## 3. 消息历史

- 历史为 `list[dict]`，首条为 system 提示词，跨 `chat()` 调用保留；
- 每轮追加顺序：user → assistant（可能带 `tool_calls`）→ tool（每个工具一条）→ … → 最终 assistant 文本；
- 某个 assistant 消息含多个 `tool_calls` 时，按返回顺序逐一处理与回传；需要确认的调用逐个确认；
- 被拒绝的调用必须生成一条 `role="tool"` 消息，内容为序列化后的失败结果，使用原调用 ID；
- 确认请求、确认器交互与确认决定不作为消息写入模型上下文；模型通过工具结果中的 `错误: 用户拒绝执行` 得知结果；
- 消息历史只保存在当前进程内，不写入磁盘；
- `history()` 返回副本，仅用于测试与调试。

## 4. 工具结果序列化

- 成功且未被截断 → `json.dumps(data, ensure_ascii=False)`；序列化失败退化为 `str(data)`；
- 成功且被网关截断 → 使用网关返回的截断文本（字符串），不再二次序列化；
- 失败 → `"错误: {error}"`；
- 若 `result.truncated` 为真且结果文本尚未包含截断标记，追加 `\n...[已截断]`。

## 5. 系统提示词

默认系统提示词包含：

- 角色定位（命令行助手）；
- 工作区根目录与操作系统；
- 工具使用约定：列出、读取、搜索工作区文件；创建/覆盖或替换文件前程序会请求确认；统计文本单词数量时使用 `count_words`；
- 只操作工作区内的文件，不执行系统命令或访问网络；
- 工具返回错误时向用户解释原因并尝试调整；
- 回答简洁、使用中文。

系统提示词不读取项目记忆文件，也不包含访问密钥。确认要求与路径边界由程序强制执行，不依赖系统提示词中的文字要求。

## 6. 确认与错误边界

- 无确认器、输入结束、中断、确认器异常或无效决定均按拒绝处理（由 `permissions/approval` 入口返回拒绝）；
- 拒绝属于工具业务失败：写回失败结果，循环继续，不触发回滚；之前已允许并执行的调用保留；
- 系统级异常（模型错误、未预期程序异常）仍撤销本轮新增消息后上抛；
- 超过最大轮数错误保留已配对历史。
