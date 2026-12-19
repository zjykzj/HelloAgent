# 使用与配置

本页说明 CLI 的参数、斜杠命令、权限确认、配置项、会话管理与常见问题处理。

## 启动

在**项目根目录**运行：

```bash
python -m helloagent [options]
```

| 参数 | 说明 |
|---|---|
| `-p, --print PROMPT` | 非交互模式：执行一条消息，只输出答复文本（`--verbose` 时显示工具过程），然后退出 |
| `--verbose` | 显示完整工具参数/结果/耗时，以及错误详情 |
| `--yes` | 自动允许有副作用的工具（仅用于明确授权的场景） |
| `--continue` | 恢复最近一次会话继续对话 |
| `--resume SESSION_ID` | 恢复指定 ID 的会话 |
| `--version` | 显示版本 |
| `--help` | 显示帮助 |

`--continue` 与 `--resume` 互斥。

## 交互命令

斜杠命令全部由 CLI 本地处理，**不会发送给 LLM**：

| 命令 | 作用 |
|---|---|
| `/help` | 显示可用命令与快捷键 |
| `/clear` | 清空当前会话历史（保留系统提示词），并清空当前会话文件 |
| `/status` | 显示模型、工作目录、会话 ID、历史消息数与估算 token |
| `/compact` | 调用模型压缩当前上下文为摘要 |
| `/exit` / `/quit` | 退出程序 |

其他以 `/` 开头的输入视为未知命令，本地提示错误，不调用模型。

快捷键：

- `Ctrl+C`：生成或工具执行期间中断当前请求（回滚本轮）；在输入提示符下放弃当前输入行；
- `Ctrl+D`：退出程序；
- 空行：忽略，不发送。

## 看懂输出

- 模型文本**流式**输出，边生成边显示；
- 工具调用过程默认显示简要信息：

```text
⏺ Read(file_path="README.md", offset=1, limit=5)
  ⎿ ✓ {"file_path": "README.md", "total_lines": 60, ...} (0.001s)
```

  `⏺` 是工具调用，`⎿ ✓` 表示成功，`⎿ ✗` 表示失败；
- 加 `--verbose` 后显示完整 JSON 参数、完整结果与原始错误详情；
- 非交互（`-p`）模式默认只输出模型文本，加 `--verbose` 才显示工具过程。

## 权限确认

工具通过 `read_only` 标记区分是否只读：

- **只读工具**（`Read`、`Glob`、`Grep`）自动允许；
- **副作用工具**（`Bash`、`Write`、`Edit`）执行前询问：

```text
需要执行工具: Write
参数: {"file_path": "notes.txt", "content": "hello"}
允许执行? [y] 一次 / [a] 总是 / [n] 拒绝 (默认 n):
```

| 输入 | 结果 |
|---|---|
| `y` | 允许本次 |
| `a` | 允许，并在当前进程中记住该工具，后续不再询问 |
| `n` / 其他 | 拒绝；失败结果会回传给模型，由它解释或换方案 |

非交互（`-p`）模式下默认拒绝副作用工具；明确授权时才加 `--yes`。

<a id="config"></a>
## 配置

配置从**项目根目录的 `.env` 文件**（存在则加载）和**环境变量**读取；同名时环境变量优先。
配置在启动时读取一次，修改后需要重启 CLI 才会生效。

`.env` 示例（与仓库中的 `.env.example` 一致）：

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx

# 以下均有默认值,按需覆盖
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-flash
# 关闭思考模式(1=关闭,0=打开):保证工具调用以结构化形式输出
# DEEPSEEK_DISABLE_THINKING=1
# DEEPSEEK_TEMPERATURE=0.7
# DEEPSEEK_MAX_TOKENS=2048
# MAX_TOOL_ROUNDS=10
# 会话存储目录(相对当前工作目录)
# HELLOAGENT_SESSION_DIR=.helloagent/sessions
# 项目记忆文件名(相对当前工作目录;留空则不加载)
# HELLOAGENT_MEMORY_FILE=CLAUDE.md
```

各配置项的类型、默认值与契约语义以
[specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)
为准。

## 会话与项目记忆

- 每次启动会在 `HELLOAGENT_SESSION_DIR`（默认 `.helloagent/sessions/`）下创建一个 JSONL 会话文件，
  每行一条消息；
- 退出后可用 `--continue` 或 `--resume <id>` 恢复历史继续对话；
- `/compact` 把当前历史压缩为一条摘要，减少后续请求的上下文长度；
- 启动时若当前工作目录存在 `CLAUDE.md`（由 `HELLOAGENT_MEMORY_FILE` 指定），
  其内容会被注入系统提示词作为项目约定；文件过大时截断；
- 会话目录 `.helloagent/` 已在 `.gitignore` 中。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| `错误: 未配置 DEEPSEEK_API_KEY...` | `.env` 不存在或 Key 为空。按 [快速开始](quickstart.md#api-key) 配置后重启。 |
| `ModuleNotFoundError: No module named 'helloagent'` | 没在项目根目录运行。`cd` 到仓库根目录再执行 `python -m helloagent`。 |
| `错误: 鉴权失败/无法连接模型服务/请求超时...` | 检查 Key、网络、`DEEPSEEK_BASE_URL` 与额度；本轮历史已回滚，可直接重试。 |
| `错误: 输入包含无法编码的字符...` | 终端编码异常或粘贴内容损坏，重新输入或检查终端编码。 |
| `错误: 达到最大工具调用轮数(10),已中止` | 单请求内工具调用超过上限。程序不会退出，可继续输入；必要时调大 `MAX_TOOL_ROUNDS`。 |
| `未知命令: /xxx` | 斜杠命令由本地处理，输入 `/help` 查看可用命令。 |
| 工具提示 `用户拒绝了工具调用` | 你在权限确认中选择了拒绝；模型会据此调整方案。 |
| `错误: 会话不存在: ...` | `--resume` 的 ID 不存在，查看 `.helloagent/sessions/` 下的文件名。 |
| 开启思考模式后工具调用异常 | 恢复 `DEEPSEEK_DISABLE_THINKING=1`。 |

## 已知限制

- 仅支持单行输入，尚无行编辑历史与自动补全；
- 流式输出为纯文本，暂未做 Markdown/颜色渲染与 spinner；
- 权限只支持“一次 / 总是 / 拒绝”，尚无多种权限模式与持久化白名单；
- `/compact` 为手动触发，尚无自动压缩与精确 token 计数；
- 尚未实现子代理、hooks、MCP、技能、IDE 集成与高级沙箱。

版本计划见 [项目路线](../project/roadmap.md)。原理与实现导读见 [学习 Agent](../learn/index.md) 与 [动手 Agent](../practice/index.md)。
