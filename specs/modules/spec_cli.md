# Module Spec：CLI 交互层（helloagent/cli/）

> **Version:** v1.4 | **Last Updated:** 2026-12-19

## 1. 职责

提供 v1.0 最小交互式命令行界面：读取用户输入、调用 Agent、打印最终回复与可读错误。
CLI 只依赖 `interfaces/spec_agent_facade.md` 暴露的 Agent 接口，不直接访问消息历史或 LLM 客户端内部。

## 2. 启动方式

入口：`python -m helloagent`（在项目根目录执行）。

- 不解析命令行参数；
- 启动时调用 `load_settings()` 读取配置；
- 配置错误（`ConfigError`）输出 `配置错误: <消息>` 到标准错误并返回退出码 `1`；
- 配置有效时创建 `LLMClient(settings)`，并创建
  `Agent(llm, max_tool_rounds=settings.max_tool_rounds)`，然后进入交互循环；
- 配置有效并构建好 Agent 后、进入交互循环前，向标准输出输出一行启动信息：
  `HelloAgent · <model> · <cwd>`，后接一个空行；不包含 API Key；标准输出为 TTY 且支持颜色时
  产品名可加粗显示，否则使用纯文本。

## 3. 交互循环

### 3.1 输入

- 在标准输出显示提示符 `› ` 后读取一行输入；
- 在默认交互终端中，如果标准输出是 TTY、未设置 `NO_COLOR`、`TERM` 不是 `dumb` 且 GNU
  `readline` 可用，提示符可使用 ANSI 样式(加粗/颜色)；不满足条件或使用注入的输入/输出流时
  使用纯文本 `› `；
- 如果运行环境提供 GNU `readline`，CLI 启动时加载它，使方向键移动光标、退格等基础终端行编辑生效；
  如果环境不提供 `readline`，退化为普通 `input()`，不影响启动与输入；
- 未注入 `input_fn` 且未传入自定义 `output` 时，将提示符 `› ` 交给内置 `input()`，让行编辑库
  获知提示符；注入 `input_fn` 或传入自定义 `output` 时，由 `run_chat()` 将提示符写入指定输出流后
  读取，不依赖终端行编辑；
- 如果终端以 `surrogateescape` 方式解码非法字节而产生代理字符，CLI 在调用 Agent 前先尝试按
  `surrogateescape` 还原原始字节并以 UTF-8 替换解码；仍无法处理时用替换字符替代，
  避免正常输入被编码校验直接拒绝；
- 空行或仅包含空白字符的输入忽略，不调用 Agent；在默认交互 TTY 中清掉该空回车产生的提示符行
  后重新显示提示符，避免提示符堆叠；非 TTY 或注入输入流保持原行为；
- `exit` / `quit`（忽略大小写与首尾空白）退出程序；
- EOF（Ctrl+D）或 Ctrl+C 退出程序；
- 退出码为 `0`。

### 3.2 回复与错误

- 调用 `agent.chat(message)`；
- 回复文本非空时输出到标准输出并追加一个空行，使下一轮提示符与回复之间有空行分隔；
  空回复不输出额外空行；
- 捕获以下异常，输出 `错误: <消息>` 到标准错误后继续下一轮输入，不退出程序：
  - `LLMError`（模型调用失败）；
  - `AgentError`（超过最大工具调用轮数）；
  - `ValueError`（如输入无法 UTF-8 编码）。
- 回复中的工具调用过程不单独打印；v1.0 只输出最终文本。

### 3.3 可测试接口

`helloagent/cli/main.py` 提供：

```python
def run_chat(
    agent: Agent,
    *,
    input_fn: Callable[[], str] | None = None,
    output: TextIO | None = None,
    error: TextIO | None = None,
) -> int: ...


def main() -> int: ...
```

- `run_chat` 传入 `None` 时使用当前的 `input`、`sys.stdout`、`sys.stderr`；
- `main` 负责加载配置、构建客户端与 Agent，然后调用 `run_chat`；
- `helloagent/__main__.py` 调用 `main()` 并将返回值作为进程退出码。

## 4. 不包含

- 命令行参数、非交互打印模式、斜杠命令体系；
- 多行编辑、自定义补全与语法高亮；
- 流式输出、工具过程渲染；
- 权限确认；
- 会话持久化、恢复、压缩与项目记忆。
