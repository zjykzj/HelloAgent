# Module Spec: 启动装配（helloagent/startup.py）

> **Version:** v3.4 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；启动时配置/工具注册/会话加载边界由 `claude --help` 与包内实现核对）。
> **显式差异:** 当前启动装配不加载 Claude Code 项目记忆（`CLAUDE.md`/`AGENTS.md`）、settings 文件层级、Hooks/Plugins/MCP 或权限规则；不负责选择/加载会话（由 CLI 完成）。

## 1. 职责

`helloagent/startup.py` 集中创建并连接运行所需对象：

- 按 `Settings.workspace_root` 注册工作区文件工具；
- 按 `Settings.workspace_root` 注册 `Bash` 命令执行工具，并注入固定初始工作目录、执行策略与净化后的命令环境；
- 创建 `LLMClient`；
- 创建 `ContextManager`（注入上下文预算与基于模型客户端的摘要器）；
- 创建 `Agent`，注入 `max_rounds`、`workspace_root`、确认器、初始历史与上下文管理对象；
- 保持密钥隔离：不把 `api_key` 写入系统提示词、工具参数、命令进程环境、会话文件或日志。

本模块不解析命令行参数、不读取 `.env`、不运行交互循环、不选择或读写会话文件；配置读取与校验由 `helloagent/config.py` 完成，会话选择、加载与保存由 `helloagent/cli/` 通过 `SessionStore`（`helloagent/session.py`）完成。

## 2. 公开接口

```python
def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
    initial_history: Sequence[dict] | None = None,
    initial_compaction: CompactionState | None = None,
    context_manager: ContextManager | None = None,
) -> Agent: ...
```

参数：

- `settings`：已校验的配置对象；
- `llm`：可选，测试或调用方注入的模型后端；缺省创建 `LLMClient(settings)`；
- `approver`：可选确认器实现；透传给 `Agent`，缺省为 `None`（需要确认的工具默认拒绝）；
- `initial_history`：可选，从会话存储加载的非系统消息列表；透传给 `Agent`；
- `initial_compaction`：可选，从会话存储加载的压缩检查点；注入到新建的 `ContextManager`；
- `context_manager`：可选，测试或调用方注入的上下文管理对象；缺省创建使用 `settings.context_tokens` 与模型客户端摘要器的 `ContextManager`。

## 3. 行为约定

1. 调用 `tools.register_workspace_tools(settings.workspace_root)` 注册 5 个文件工具；`count_words` 已由 `tools/__init__.py` 导入时注册；
2. 构造净化后的命令环境：复制当前进程环境 `os.environ`，移除 `DEEPSEEK_API_KEY`，并移除任何值等于 `settings.api_key` 的环境变量；不把 `settings.api_key` 本身写入该环境；
3. 调用 `tools.register_command_tools(settings.workspace_root, env=<净化后环境>)` 注册 `Bash` 工具；缺省策略使用 `spec_command_execution.md` 的默认超时 120000ms、最大超时 600000ms、最大输出 30000 字符；
4. 工具注册重复时按工具网关约定抛出 `ValueError`；同一进程只应装配一次，测试需隔离工具注册表；
5. 缺省 `llm` 时创建 `LLMClient(settings)`；
6. 缺省 `context_manager` 时创建 `ContextManager(max_tokens=settings.context_tokens, summarizer=LLMSummarizer(llm))`；其中 `llm` 为实际使用的模型后端（缺省客户端或注入的假实现）；
7. 创建 `Agent(llm, max_rounds=settings.max_rounds, workspace_root=settings.workspace_root, approver=approver, initial_history=initial_history, context_manager=context_manager)`；
8. 不校验或修改 `settings.workspace_root` 与 `settings.context_tokens`（分别由 `load_settings` 与 `ContextManager` 校验）；
9. 返回已装配的 `Agent`。

## 4. 约束

- 仅 import `helloagent/config.py`、`helloagent/llm.py`、`helloagent/agent.py`、`helloagent/approval.py`、`helloagent/context.py`、`helloagent/session.py`（仅 `CompactionState` 类型）、`tools` 包公开接口与标准库 `os`；不执行会话加载或保存；
- 不 import `helloagent/cli/`；终端确认器由交互入口实现并通过 `approver` 注入；
- 不在模块级创建客户端、会话存储或 Agent，不保留全局状态；
- 不把 `settings.api_key` 写入系统提示词、初始历史、上下文管理消息或日志；命令工具不接收 `settings` 对象，只接收净化后的环境映射；
- 工作目录固定在启动时解析的 `workspace_root`（作为命令初始 cwd 与越界重置目标）；命令的会话级 cwd 持久化由 `CommandRunner` 在运行期维护，不写入会话文件。
