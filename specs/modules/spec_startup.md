# Module Spec: 启动装配（helloagent/startup.py）

> **Version:** v1.0 | **Last Updated:** 2026-12-26

## 1. 职责

`helloagent/startup.py` 集中创建并连接运行所需对象：

- 按 `Settings.workspace_root` 注册工作区文件工具；
- 创建 `LLMClient`；
- 创建 `Agent`，注入 `max_rounds`、`workspace_root` 与确认器；
- 保持密钥隔离：不把 `api_key` 写入系统提示词、工具参数或日志。

本模块不解析命令行参数、不读取 `.env`、不运行交互循环；配置读取与校验由 `helloagent/config.py` 完成。

## 2. 公开接口

```python
def build_agent(
    settings: Settings,
    *,
    llm: LLMBackend | None = None,
    approver: Approver | None = None,
) -> Agent: ...
```

参数：

- `settings`：已校验的配置对象；
- `llm`：可选，测试或调用方注入的模型后端；缺省创建 `LLMClient(settings)`；
- `approver`：可选确认器实现；透传给 `Agent`，缺省为 `None`（需要确认的工具默认拒绝）。

## 3. 行为约定

1. 调用 `tools.register_workspace_tools(settings.workspace_root)` 注册 5 个文件工具；`count_words` 已由 `tools/__init__.py` 导入时注册；
2. 工具注册重复时按工具网关约定抛出 `ValueError`；同一进程只应装配一次，测试需隔离工具注册表；
3. 缺省 `llm` 时创建 `LLMClient(settings)`；
4. 创建 `Agent(llm, max_rounds=settings.max_rounds, workspace_root=settings.workspace_root, approver=approver)`；
5. 不校验或修改 `settings.workspace_root`（目录存在性由 `load_settings` 负责）；
6. 返回已装配的 `Agent`。

## 4. 约束

- 仅 import `helloagent/config.py`、`helloagent/llm.py`、`helloagent/agent.py`、`helloagent/approval.py` 与 `tools` 包公开接口；
- 不 import `helloagent/cli/`；终端确认器由交互入口实现并通过 `approver` 注入；
- 不在模块级创建客户端或 Agent，不保留全局状态。
