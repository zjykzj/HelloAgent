# Module Spec: 启动装配（helloagent/startup.py）

> **Version:** v2.0 | **Last Updated:** 2026-12-26

## 1. 职责

`helloagent/startup.py` 集中创建并连接运行所需对象：

- 按 `Settings.workspace_root` 注册工作区文件工具；
- 根据启动时指定的会话名，创建 `SessionStore` 并加载初始历史；未指定会话名时不读写会话文件；
- 创建 `LLMClient`；
- 创建 `ContextManager`（注入上下文预算与基于模型客户端的摘要器）；
- 创建 `Agent`，注入 `max_rounds`、`workspace_root`、确认器、初始历史与上下文管理对象；
- 保持密钥隔离：不把 `api_key` 写入系统提示词、工具参数、会话文件或日志。

本模块不解析命令行参数、不读取 `.env`、不运行交互循环、不负责每轮保存；配置读取与校验由 `helloagent/config.py` 完成，会话文件的读写由 `SessionStore` 完成。

## 2. 公开接口

```python
def load_session(
    settings: Settings,
    session_id: str | None = None,
) -> tuple[SessionStore | None, list[dict]]: ...


def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
    initial_history: Sequence[dict] | None = None,
    context_manager: ContextManager | None = None,
) -> Agent: ...
```

参数：

- `settings`：已校验的配置对象；
- `session_id`：启动时指定的会话名；为 `None` 时不启用会话存储；
- `llm`：可选，测试或调用方注入的模型后端；缺省创建 `LLMClient(settings)`；
- `approver`：可选确认器实现；透传给 `Agent`，缺省为 `None`（需要确认的工具默认拒绝）；
- `initial_history`：可选，从 `load_session` 得到的非系统消息列表；透传给 `Agent`；
- `context_manager`：可选，测试或调用方注入的上下文管理对象；缺省创建使用 `settings.context_chars` 与模型客户端摘要器的 `ContextManager`。

## 3. 行为约定

### 3.1 `load_session`

1. `session_id is None` 时返回 `(None, [])`，不创建 `SessionStore`，不访问文件系统；
2. 否则创建 `SessionStore(settings.session_dir)`，调用 `store.load(session_id, settings.workspace_root)`；
3. 返回 `(store, messages)`；`SessionError` 不捕获，由交互入口在启动阶段处理并退出；
4. 不修改会话文件；不自动创建不存在的会话文件或目录。

### 3.2 `build_agent`

1. 调用 `tools.register_workspace_tools(settings.workspace_root)` 注册 5 个文件工具；`count_words` 已由 `tools/__init__.py` 导入时注册；
2. 工具注册重复时按工具网关约定抛出 `ValueError`；同一进程只应装配一次，测试需隔离工具注册表；
3. 缺省 `llm` 时创建 `LLMClient(settings)`；
4. 缺省 `context_manager` 时创建 `ContextManager(char_budget=settings.context_chars, summarizer=LLMSummarizer(llm))`；其中 `llm` 为实际使用的模型后端（缺省客户端或注入的假实现）；
5. 创建 `Agent(llm, max_rounds=settings.max_rounds, workspace_root=settings.workspace_root, approver=approver, initial_history=initial_history, context_manager=context_manager)`；
6. 不校验或修改 `settings.workspace_root` 与 `settings.context_chars`（分别由 `load_settings` 与 `ContextManager` 校验）；
7. 返回已装配的 `Agent`。

## 4. 约束

- 仅 import `helloagent/config.py`、`helloagent/llm.py`、`helloagent/agent.py`、`helloagent/approval.py`、`helloagent/context.py`、`helloagent/session.py` 与 `tools` 包公开接口；
- 不 import `helloagent/cli/`；终端确认器由交互入口实现并通过 `approver` 注入；
- 不在模块级创建客户端、会话存储或 Agent，不保留全局状态；
- 不把 `settings.api_key` 写入系统提示词、初始历史、上下文管理消息或日志。
