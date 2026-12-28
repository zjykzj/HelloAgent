# Module Spec: 命令执行（Bash 工具与命令执行器）

> **Version:** v1.3 | **Last Updated:** 2026-12-28

> **Claude Code 对齐基准:** 本地 Claude Code CLI 2.1.289（`claude --version`；`BashInput`/`BashOutput` 以包内 `sdk-tools.d.ts` 为准，超时/输出/环境/退出码与 `Shell cwd was reset to <dir>` 行为由包内实现/二进制字符串核对：`BASH_DEFAULT_TIMEOUT_MS`、`BASH_MAX_TIMEOUT_MS`、`BASH_MAX_OUTPUT_LENGTH`、`pwd -P` 回读及退出码解释）。
> **显式差异:** 不提供 `run_in_background` 与后台任务/自动转后台/`Ctrl+B`；不提供沙箱与 `dangerouslyDisableSandbox`；不把超大输出落盘为文件（仅在 30000 字符内联上限处截断）；不提供 shell profile 快照/alias/函数继承；不支持 PowerShell/Windows 与 Windows 专属退出码解释（`where`/`robocopy`）；不提供权限规则/Hooks/白名单；仅支持 POSIX shell 与上述前台命令行为。

## 1. 目的与范围

本文档定义 v4.0 新增的 `Bash` 命令执行工具及其进程执行行为。参考基准为本地 Claude Code CLI 2.1.289 的 `Bash` 工具 schema、执行包装与模型结果映射；对当前范围明确排除的能力（后台任务、沙箱、权限规则、超大输出落盘、shell profile 快照）在本文档标明边界。
同一命令执行单元同时服务两种入口：模型通过 `Bash` 工具请求的命令（调用前必须逐次确认），以及用户通过 CLI `!` shell mode 直接输入的命令（用户显式调用，不经过模型与确认，直接调用已注册的 `Bash` 工具网关）；两者共享同一个 `CommandRunner` 的会话级 cwd、净化环境、默认超时、输出上限与退出码语义。命令执行器只产生模型可见文本与 `metadata["bash"]`；交互终端的当前展开/历史折叠、above-the-fold 行数与 `Ctrl+O` 展开属于 CLI 展示层，不改变执行器的输出上限或结果内容。

实现位于 `tools/command_tools.py`（工具注册与参数/结果映射）与 `tools/command_runner.py`（子进程执行、cwd 状态、超时与输出捕获）；两者只依赖 Python 标准库与 `tools` 包内契约，不 import `helloagent/`。

## 2. 公开接口与注册

```python
DEFAULT_COMMAND_TIMEOUT_MS = 120000
MAX_COMMAND_TIMEOUT_MS = 600000
DEFAULT_MAX_OUTPUT_CHARS = 30000
MAX_OUTPUT_CHARS_ENV_CAP = 150000


@dataclass(frozen=True)
class CommandResult:
    command: str
    exit_code: int | None
    stdout: str
    stderr: str
    timed_out: bool
    truncated: bool
    timeout_ms: int
    timeout_clamped: bool
    return_code_interpretation: str | None
    cwd: str


class CommandRunner:
    def __init__(
        self,
        workspace_root: Path,
        *,
        env: Mapping[str, str] | None = None,
        shell: str | None = None,
        default_timeout_ms: int | None = None,
        max_timeout_ms: int | None = None,
        max_output_chars: int | None = None,
    ) -> None: ...

    @property
    def cwd(self) -> Path: ...

    def run(
        self,
        command: str,
        *,
        timeout_ms: int | None = None,
    ) -> CommandResult: ...


def register_command_tools(
    workspace_root: Path,
    *,
    env: Mapping[str, str] | None = None,
    shell: str | None = None,
    default_timeout_ms: int | None = None,
    max_timeout_ms: int | None = None,
    max_output_chars: int | None = None,
) -> None: ...
```

- `register_command_tools` 创建一个 `CommandRunner` 并注册 `Bash` 工具；工具名在网关中唯一，重复注册按网关约定抛出 `ValueError`；
- 当 `default_timeout_ms`、`max_timeout_ms`、`max_output_chars` 未显式传入（`None`）时，按 Claude Code 环境变量规则从环境映射解析（构造时的 `env` 映射，缺省为 `os.environ` 副本；显式传入的非 `None` 参数优先于环境变量，便于测试注入）：
  - `BASH_DEFAULT_TIMEOUT_MS`：值为正整数时作为默认超时，否则使用 `120000`；
  - `BASH_MAX_TIMEOUT_MS`：值为正整数时 `max_timeout_ms = max(该值, 解析后的 default_timeout_ms)`，否则 `max_timeout_ms = max(600000, 解析后的 default_timeout_ms)`；
  - `BASH_MAX_OUTPUT_LENGTH`：值为正整数时作为输出上限（超过 `150000` 时钳制为 `150000`），否则使用 `30000`；
  - 非法值（非数字、`<= 0`、空值）忽略并回退默认值，不使启动失败；
- 启动装配负责传入固定的 `workspace_root`、净化后的命令环境（移除用于访问模型的访问密钥）与默认执行策略；
- `Bash` 的 `ToolSpec`：
  - `name = "Bash"`；
  - `requires_approval = True`；
  - `parameters` 是 JSON Schema object，包含：
    - `command`：`string`，必填；说明为要执行的命令；
    - `timeout`：`number`，可选；说明为超时毫秒数（前台命令最大 600000）；
    - `description`：`string`，可选；说明为清晰简洁的主动语态操作描述，用于展示与确认摘要，不改变命令执行；
  - **不包含** `run_in_background` 与 `dangerouslyDisableSandbox`（v4.0 不提供后台任务与沙箱）。

## 3. 参数校验

- `command` 必须是字符串；缺失或非字符串由网关/工具返回以 `参数错误:` 开头的失败结果；
- `command` 不得包含会在确认提示中隐藏内容的控制字符：除换行 `\n`、回车 `\r`、制表符 `\t` 外的 Unicode 控制字符（Cc）一律拒绝，返回 `参数错误: command 包含不可见控制字符`；空字符串允许，按空命令执行（退出码 0、无输出）；
- `timeout` 若提供：
  - 必须是有限正数（整数或浮点数，布尔值不算），单位毫秒；非数字、`bool`、`NaN`/无穷或 `<= 0` 返回 `参数错误: timeout 必须是正整数（毫秒）`；
  - 超过 `max_timeout_ms` 时截断为 `max_timeout_ms`（不报错），`timeout_clamped=True`；
  - 缺省使用 `default_timeout_ms`；
- `description` 若提供必须是字符串，否则返回 `参数错误: description 必须是字符串`；首尾空白在展示摘要中可去除，不参与执行；非字符串不参与执行；
- 不要求 `description` 必填；任何模型参数都不能改变工作目录、环境、输出上限或超时上限。

## 4. 工作目录与 shell 状态

- `CommandRunner` 持有会话级 `cwd`，初始为解析后的固定 `workspace_root`；它是进程内运行时状态，不写入完整历史或会话文件；恢复会话时从工作区根目录重新开始；模型 `Bash` 工具与用户 `!` shell mode 共享该运行期 cwd，任一入口的成功命令都可改变后续另一入口的起始工作目录；
- 每条命令启动新的 shell 子进程，子进程初始 cwd 为当前 `cwd`；
- **命令之间持久化 cwd**（与 Claude Code 一致）：命令以退出码 0 正常结束后，shell 包装代码把最终 `pwd -P` 写入临时文件，执行器读取并校验：
  - 回读路径是存在的目录且位于 `workspace_root` 内（按解析后的路径判断包含关系）时，更新 `cwd` 为该路径；
  - 回读路径位于 `workspace_root` 之外或不是有效目录时，将 `cwd` 重置为 `workspace_root`，并向 stderr 追加一行 `Shell cwd was reset to <workspace_root>`（随后参与输出合并与限制）；
  - 命令退出码非零或超时/被中断时，不更新 `cwd`；
  - 若运行前 `cwd` 已不存在，执行器先把它重置为 `workspace_root` 再启动命令；`workspace_root` 也不存在时返回 `命令启动失败:` 失败结果；
- **shell 状态不持久化**：每条命令都是新的非交互 shell；上一命令中的环境变量导出、变量赋值、别名、函数、`cd` 以外的 shell 选项不会带到下一命令。`cd` 的持久化只通过上述 cwd 回读实现；
- 环境：使用构造时传入的 `env` 映射作为子进程环境（缺省使用当前进程环境副本）；启动装配传入净化后的环境，不包含模型访问密钥；不加载交互式 shell profile 快照、alias 或函数定义（v4 显式边界）；
- shell 选择：优先使用构造参数 `shell`；否则读取环境中 `SHELL` 的 basename，若为 `bash`/`zsh`/`sh` 则使用该路径，否则使用 `/bin/bash`；只支持 POSIX shell，不实现 PowerShell/Windows 分支；
- 每条命令通过系统 shell 以非交互方式解释命令字符串，支持管道、重定向、命令组合、引号与变量展开；不重新拼接或改写模型给出的命令字符串。

## 5. 非交互执行

- 命令进程不连接交互式终端（不分配 TTY），标准输入重定向为 `/dev/null`（立即 EOF）；命令内部自行使用 `< file` 重定向时由 shell 正常生效；
- 不读取用户输入，不打开分页器或编辑器；等待输入的命令会读到 EOF 并结束/失败；
- 命令在独立进程组中启动（POSIX 新会话/进程组），便于超时或中断时终止整组进程。

## 6. 超时与进程清理

- 有效超时 `effective_timeout_ms = min(timeout_ms or default_timeout_ms, max_timeout_ms)`；默认 120000ms，最大 600000ms；超上限截断而非报错；
- 超时从命令启动开始计时；超时后终止整个命令进程组：先发送 `SIGTERM`，在短暂宽限（约 0.5 秒）后仍未退出则发送 `SIGKILL`；关闭管道并回收子进程；
- 超时后保留已捕获的 stdout/stderr 作为部分输出；`exit_code=None`、`timed_out=True`；
- 超时返回**工具失败结果**：`error` 首行为 `Command timed out after <seconds>s`（`<seconds>` 为有效超时的秒数，去除多余小数，例如 `30s`、`1.5s`），若已有输出则其后换行附上合并后的输出；`metadata["bash"]` 记录 `exit_code=None`、`timed_out=True`、`truncated`、`timeout_ms`、`timeout_clamped`、`return_code_interpretation=None`；
- 命令执行期间收到 `KeyboardInterrupt`/取消时，同样终止进程组、关闭管道并回收子进程，再把中断向上抛出；不返回半成品结果；
- v4.0 不实现 Claude Code 的“超时自动转后台”（后台任务不在范围内），因此超时按上述终止并返回超时错误处理。

## 7. 输出捕获与截断

- stdout 与 stderr 分别通过管道增量读取，避免管道写满阻塞；字节流按 UTF-8 解码，无法解码的字节用替换字符（U+FFFD）降级，不抛解码异常；
- 输出清洗：
  - stdout 去掉开头的空白行，并去除末尾空白（对齐 Claude Code 的 stdout 处理）；
  - stderr 去除首尾空白；
  - 模型可见文本为两者按顺序合并：两者都非空时用 `\n` 连接，只有一个非空时使用该文本；
- 输出上限 `max_output_chars` 默认 30000 字符（可被 `BASH_MAX_OUTPUT_LENGTH` 覆盖，上限 150000；见 §2）：
  - 合并文本长度不超过上限时不截断；
  - 超过上限时保留开头部分，并在末尾追加截断标记 `\n\n... [N lines truncated] ...`，其中 `N` 为未保留部分的行数；截断后的总长度不超过 `max_output_chars`（含标记）；
  - 截断只影响本次工具结果文本与展示元数据，不改变真实历史中已被截断的结果消息（历史保存的是截断后的模型可见文本）；
- 成功且合并文本为空时，模型可见 `data` 为 `(Bash completed with no output)`（与 Claude Code 通用空结果占位一致）；失败且无输出时不添加该占位；
- 模型可见结果文本就是合并后的输出（或截断后的输出/空结果占位）；内部 stdout/stderr 不作为 JSON 字段回传模型；`metadata["bash"]` 记录展示信息：
  ```json
  {"bash": {
    "description": "<description 或空字符串>",
    "exit_code": 0,
    "timed_out": false,
    "truncated": false,
    "timeout_ms": 120000,
    "timeout_clamped": false,
    "return_code_interpretation": null
  }}
  ```
  （失败与超时结果同样附带该元数据；不进入模型文本、历史或会话文件。）

## 8. 退出码语义

- 退出码 `0`：成功，返回 `ToolResult.success`，`data` 为合并后的输出文本；
- 非零退出码默认视为命令失败，返回 `ToolResult.failure`：
  - `error` 首行为 `Exit code <code>`；存在输出时紧接换行与输出文本；
  - Agent 序列化后模型看到 `错误: Exit code <code>\n<输出>`（遵循项目工具错误前缀约定）；
  - 该失败属于工具业务结果，不触发系统异常或历史回滚；
- 特殊非错误退出码（对齐 Claude Code，按命令字符串中最后一个简单命令的 basename 判定；无法解析时按默认规则处理）：
  | 命令 | 退出码 1 的解释（非错误） |
  |---|---|
  | `grep` / `rg` / `egrep` / `fgrep` / `findstr` | `No matches found` |
  | `find` | `Some directories were inaccessible` |
  | `diff` / `fc` | `Files differ` |
  | `test` / `[` | `Condition is false` |
  | `git diff` | `Files differ` |
  | `git grep` | `No matches found` |
  - 这些命令的退出码 `1` 返回 `ToolResult.success`（输出为空时 `data` 为 `(Bash completed with no output)`），并在 `metadata["bash"]["return_code_interpretation"]` 中记录解释文本；退出码 `>= 2` 仍按默认失败处理；
  - `robocopy`、`where` 等 Windows 专属解释不实现（v4 POSIX 范围）；
- 命令无法启动（shell 不可用、工作目录异常等）：返回 `ToolResult.failure("命令启动失败: <原因>")`，不崩溃程序；不写 `exit_code` 或使用 `None`；
- 退出码与超时结果都不设置工具网关的 `truncated` 标志；命令自身输出截断记录在 `metadata["bash"]["truncated"]`。

## 9. 安全与隔离边界

- `workspace_root` 仅作为初始工作目录与 cwd 重置目标；**不是沙箱或路径边界**：命令以当前用户权限运行，可使用绝对路径、`..`、符号链接访问工作区外文件，也可访问网络或其他系统资源；程序不做命令安全检查或路径限制；
- 确认由 Agent 核心在调用工具前执行（见 `spec_approval.md`）；命令工具自身不询问用户、不读取确认器；
- 用于访问模型的访问密钥不传给命令进程，不写入命令参数、输出或元数据；但命令仍可能读取用户可读文件（如工作区 `.env`），非沙箱执行不具备保密隔离能力；
- 命令输出可能包含敏感信息，将作为普通工具结果文本进入完整历史与会话文件（明文，不自动脱敏）；
- 超时与中断清理进程组降低孤儿进程风险，但不是绝对隔离保证；命令若主动脱离进程组不在保证范围内；
- 不提供后台任务、`run_in_background`、`dangerouslyDisableSandbox`、命令白名单、持久 shell 或并行执行。

## 10. 约束与测试边界

- 不 import `helloagent/`；只依赖标准库；
- 模块级不持有跨 Agent 的全局 cwd 或进程状态；每个 `CommandRunner` 独立保存自己的 cwd；
- 命令结果中的 `metadata` 不参与 `Agent` 序列化与历史/会话保存；
- 测试使用临时工作区与轻量本地命令验证：cwd 持久化/越界重置与提示、shell 状态不残留、stdin EOF、stdout/stderr 合并、退出码与特殊解释、超时钳制/进程组清理/部分输出、输出截断与标记、非 UTF-8、环境变量隔离、中断清理、命令启动失败；超时测试使用毫秒级超时并留余量；用户 `!` shell mode 复用同一 `CommandRunner`，不新增第二套执行语义。
