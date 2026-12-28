# Agent Events：过程事件契约

> **Version:** v1.3 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`Thought`/`✻` 状态行与块间距等终端呈现参考由包内实现/字符串核对）。
> **显式差异:** 事件为本工程只读过程协议；不发出模型内部思考/推理内容（`Thought for` 仅为耗时占位），不实现 Claude Code 完整 TUI 的全部状态与遥测。

## 1. 目的

定义 Agent 核心向交互入口或其他前端发出的只读过程事件。事件用于显示模型请求状态、文本增量、工具调用过程、耗时与结果，使核心保持前端无关，同时保证事件不污染完整历史、会话文件、确认与回滚语义。

事件不是模型消息，也不是步骤记录的替代品：它只描述运行期间发生的事实，不参与 Agent 决策。

## 2. 类型契约

```python
@dataclass(frozen=True)
class ModelRequestStarted:
    round_index: int          # 本次 chat() 内的模型轮次，从 1 开始
    message_count: int        # 本次发给模型的上下文消息条数


@dataclass(frozen=True)
class TextDelta:
    text: str                 # 模型流式返回的新增文字片段，非空


@dataclass(frozen=True)
class ModelRequestFinished:
    round_index: int
    duration_seconds: float   # 模型请求实际耗时（秒）
    has_tool_calls: bool


@dataclass(frozen=True)
class ToolCallStarted:
    call_id: str
    name: str
    arguments: dict           # 模型请求的参数快照
    requires_approval: bool


@dataclass(frozen=True)
class ToolCallFinished:
    call_id: str
    name: str
    arguments: dict           # 模型请求的参数快照
    result: ToolResult        # 工具结果快照（含失败结果与展示元数据）
    approval: str             # "not_required" | "approved" | "denied"
    duration_seconds: float   # 实际工具执行耗时；未执行（如被拒绝）时为 0.0


AgentEvent = (
    ModelRequestStarted
    | TextDelta
    | ModelRequestFinished
    | ToolCallStarted
    | ToolCallFinished
)
EventCallback = Callable[[AgentEvent], None]
```

事件类型位于 `helloagent/events.py`，实现上可调整为 dataclass 以外的等价只读结构，但字段语义与类型必须保持一致。

## 3. 事件顺序与时机

一次 `chat()` 内按轮次发出事件；`round_index` 从 1 开始递增：

1. 构造模型上下文视图（包括可能的摘要请求）完成后、真正调用模型前，发出 `ModelRequestStarted`；
2. 模型流式返回期间，每收到一段非空文字片段发出一个 `TextDelta`；
   - 工具调用参数片段不产生 `TextDelta`；
   - 上下文压缩产生的摘要请求不产生任何过程事件；
3. 模型完整回复并组装完成后，发出 `ModelRequestFinished`；
4. 若回复带有工具调用，按模型返回顺序逐个处理：
   - 在取得确认与执行之前发出 `ToolCallStarted`（`requires_approval` 来自工具网关）；
   - 在确认决定与工具执行都有结果后发出 `ToolCallFinished`；
   - 被拒绝的调用同样发出 `ToolCallFinished`，`approval="denied"`、`result` 为失败结果、`duration_seconds=0.0`；
   - 不需要确认的调用 `approval="not_required"`，允许执行的调用 `approval="approved"`；
5. 下一次模型轮次重复上述顺序。

时序约束：

- 文本增量是增量展示材料，不是完整回复；完整文字由模型客户端组装后返回，并由 Agent 核心写入完整历史；
- 模型请求耗尽轮数后抛出 `AgentError` 之前，已完成的轮次已有对应的开始/结束事件；未完成的模型请求或工具调用不补发成功结束事件；
- 模型请求、上下文构造、确认或工具执行抛出系统级异常或 `KeyboardInterrupt` 时，不发出未完成步骤的 `ModelRequestFinished` / `ToolCallFinished`；Agent 仍按整轮回滚；
- 用户直接 `!` shell mode 的命令执行（`Agent.run_user_shell()`）不发出过程事件；自动触发的 `Agent.chat_user_shell()` 只为其随后的模型请求/工具调用发出上述事件；
- 没有流式能力的模型后端只发出模型请求开始/结束与工具事件，不发出 `TextDelta`；最终文字通过 `AgentResponse.text` 返回；
- `duration_seconds` 使用实际计时：模型耗时覆盖模型调用，工具耗时只覆盖网关执行工具的时间（不包括确认等待）；被拒绝或未执行的工具为 `0.0`；
- 事件按同步顺序在调用线程上发出，不并发发送。

## 4. 只读与隔离规则

- **不进入状态**：事件、事件中的参数副本、结果副本、耗时与确认状态都不写入完整历史、步骤记录或会话文件；
- **回调可选**：`on_event=None` 时行为与没有事件机制一致；
- **回调异常隔离**：事件回调抛出的普通 `Exception` 被 Agent 核心捕获并忽略，不中断循环、不触发回滚、不改变结果；`KeyboardInterrupt` / `SystemExit` 仍按取消/退出处理；
- **快照隔离**：事件中的 `arguments` 与 `result` 是独立副本或等价不可变快照；回调修改事件字段不得影响模型上下文、工具执行、历史消息或后续事件；
- **不展示内部思考**：事件只包含上述业务信息，不包含模型内部推理字段、隐藏思考文本或虚构进度；
- **仅主流程**：上下文压缩的摘要请求、`Agent.compact()` 的内部请求、会话保存与恢复不产生 Agent 过程事件。

## 5. 与其它契约的关系

- 产生方：Agent 核心（`helloagent/agent.py`）；
- 消费方：交互入口（如 CLI renderer）或其他前端；消费方只读消费，不通过事件改变核心行为；
- 事件可引用 `ToolResult`（见 `specs/interfaces/spec_tool_contract.md`），结果中的可选展示元数据只用于前端渲染，不序列化给模型；`Bash` 执行结果的 `metadata["bash"]`（退出码、超时/截断标志、超时策略与退出码解释）供 CLI 渲染摘要，事件本身不新增字段类型；
- 事件不改变 `AgentResponse`、`ToolCallRecord` 与异常契约（见 `specs/interfaces/spec_agent_facade.md`）。
