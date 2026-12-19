# 使用与配置

本页说明 HelloAgent v1.0 的启动方式、交互行为、内置工具、配置项与常见问题。

## 启动

在**项目根目录**运行：

```bash
python -m helloagent
```

v1.0 不接受命令行参数。启动时加载配置并创建 `LLMClient` 与 `Agent`，随后进入交互循环。

## 交互

- 启动后先输出一行 `HelloAgent · <模型> · <当前目录>` 启动信息；
- 显示提示符 `› ` 后读取一行输入；TTY 下提示符带 ANSI 样式，在支持 GNU `readline` 的环境提供基础行编辑，方向键可移动光标；
- 空行或只有空白的输入会被忽略；TTY 下会清理多余提示符行，避免提示符堆叠；
- 输入 `exit` 或 `quit`（不区分大小写）退出；
- 按 `Ctrl+D`（EOF）或 `Ctrl+C` 也会退出；
- Agent 的最终回复输出到标准输出，回复后空一行；工具调用过程不会单独打印；
- 模型调用失败、超过最大工具调用轮数或输入无法编码时，会输出
  `错误: <原因>` 到标准错误，然后继续等待下一次输入，不会退出程序。

## 内置工具

v1.0 只提供只读工具：

| 工具 | 作用 | 主要参数 |
|---|---|---|
| `Read` | 读取文件并返回带行号内容 | `file_path`，可选 `offset`、`limit` |
| `Glob` | 按 glob 模式查找文件 | `pattern`，可选 `path` |
| `Grep` | 按正则搜索文件内容 | `pattern`，可选 `path`、`glob` |

工具路径相对当前工作目录解析。文件不存在、参数错误、正则非法等都会作为失败结果回传给模型，
不会导致程序崩溃。

<a id="config"></a>
## 配置

配置从**项目根目录的 `.env` 文件**（存在则加载）和**环境变量**读取；同名时环境变量优先。
配置在启动时读取一次，修改后需要重启程序才会生效。

| 环境变量 | 默认值 | 说明 |
|---|---|---|
| `DEEPSEEK_API_KEY` | 无（必填） | DeepSeek API Key |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | OpenAI 兼容接口地址 |
| `DEEPSEEK_MODEL` | `deepseek-flash` | 模型名称 |
| `DEEPSEEK_DISABLE_THINKING` | `1` | 是否关闭思考模式；`1/true/yes/on` 或 `0/false/no/off` |
| `DEEPSEEK_TEMPERATURE` | `0.7` | 采样温度，必须大于等于 0 |
| `DEEPSEEK_MAX_TOKENS` | `2048` | 单次回复最大 token 数，正整数 |
| `MAX_TOOL_ROUNDS` | `10` | 单次请求最大工具调用轮数，正整数 |

`.env` 示例（与仓库中的 `.env.example` 一致）：

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx

# 以下均有默认值，按需覆盖
# DEEPSEEK_BASE_URL=https://api.deepseek.com
# DEEPSEEK_MODEL=deepseek-flash
# DEEPSEEK_DISABLE_THINKING=1
# DEEPSEEK_TEMPERATURE=0.7
# DEEPSEEK_MAX_TOKENS=2048
# MAX_TOOL_ROUNDS=10
```

配置契约见
[specs/modules/spec_config.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_config.md)。

## 常见问题

| 现象 | 原因与处理 |
|---|---|
| `配置错误: 缺少 DEEPSEEK_API_KEY...` | `.env` 不存在或 Key 为空。按 [快速开始](quickstart.md#2-api-key) 配置后重启。 |
| `ModuleNotFoundError: No module named 'helloagent'` | 没在项目根目录运行。`cd` 到仓库根目录再执行 `python -m helloagent`。 |
| `错误: 模型服务调用失败。` | 检查 API Key、网络、`DEEPSEEK_BASE_URL` 与额度；本轮历史已回滚，可直接重试。 |
| `错误: 消息包含无法编码的字符...` | 终端编码异常或粘贴内容损坏，重新输入或检查终端编码。 |
| `错误: 达到最大工具调用轮数(10)，已中止` | 单次请求工具调用超过上限。程序不会退出，可继续输入；必要时调大 `MAX_TOOL_ROUNDS`。 |
| 开启思考模式后工具调用异常 | 恢复 `DEEPSEEK_DISABLE_THINKING=1`。 |

## 已知限制

- 只提供只读工具 `Read`、`Glob`、`Grep`，不会修改文件或执行命令；
- 消息历史只保存在当前进程中，退出后不保留；
- 非流式调用，不支持流式显示、事件、生成期间中断或工具调用过程展示；
- 仅支持单行输入；在支持 GNU `readline` 的环境提供基础行编辑，不含多行编辑、自定义补全与语法高亮。
