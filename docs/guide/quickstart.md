# 快速开始

从零开始，把 HelloAgent 跑起来，并完成第一次对话与文件操作。

## 环境要求

- Python 3.12+
- 一个 DeepSeek API Key（在 [platform.deepseek.com](https://platform.deepseek.com/) 获取）

## 1. 安装依赖

```bash
git clone https://github.com/zjykzj/HelloAgent.git
cd HelloAgent
pip install -r requirements.txt
```

`requirements.txt` 只有三个依赖：

| 依赖 | 用途 |
|---|---|
| `openai` | 以 OpenAI 兼容协议调用 DeepSeek（含流式输出） |
| `python-dotenv` | 从 `.env` 加载配置 |
| `pytest` | 运行单元测试 |

## 2. 配置 API Key

```bash
cp .env.example .env
```

编辑 `.env`，填入你的 Key：

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx
```

`.env` 已在 `.gitignore` 中，不会被提交。其余配置项都有默认值，通常只需要填 Key；
完整配置项见 [使用与配置](usage.md#config)。

<a id="api-key"></a>
## 3. 验证安装

在**项目根目录**运行单元测试。测试使用脚本化假 LLM，不调用真实 API，也不需要 Key：

```bash
python -m pytest tests/ -v
```

全部用例通过即安装成功。

> **注意**：之后所有命令都必须在项目根目录执行。`python -m` 依赖当前目录在模块搜索路径中，
> 换到其他目录会出现 `ModuleNotFoundError`。

## 4. 开始第一次对话

```bash
python -m helloagent
```

启动后会显示版本、模型、会话 ID 与当前工作目录：

```text
HelloAgent 3.0.0 | 模型: deepseek-flash | 会话: 20261219-103000-a1b2c3
工作目录: /path/to/your/project
输入消息开始对话;输入 /help 查看命令,/exit 或 Ctrl+D 退出。

你> 看一下 README.md 的前 5 行
```

Agent 会调用 `Read` 工具读取文件，再把结果总结给你：

```text
⏺ Read(file_path="README.md", offset=1, limit=5)
  ⎿ ✓ {"file_path": "...", "total_lines": ..., "content": "...", "truncated": false}
...
```

> 示例中的文本由模型生成，实际措辞与工具参数可能不同。

尝试让 Agent 修改文件。副作用工具会先请求确认：

```text
你> 在 notes.txt 写入 hello
需要执行工具: Write
参数: {"file_path": "notes.txt", "content": "hello"}
允许执行? [y] 一次 / [a] 总是 / [n] 拒绝 (默认 n): y
⏺ Write(file_path="notes.txt", content="hello")
  ⎿ ✓ {"file_path": "...", "bytes_written": 5}
```

## 5. 常用选项

```bash
python -m helloagent --help                  # 查看全部参数
python -m helloagent --verbose               # 显示完整工具参数/结果/耗时
python -m helloagent --continue              # 继续最近一次会话
python -m helloagent --resume <SESSION_ID>   # 恢复指定会话
python -m helloagent -p "解释这个仓库"        # 非交互模式,输出答复后退出
python -m helloagent -p "创建文件 a.txt" --yes  # 非交互模式自动允许副作用工具
```

## 接下来

- 命令、权限、配置与排错 → [使用与配置](usage.md)
- 想理解背后的原理 → [学习 Agent](../learn/index.md)
- 想看本工程如何一步步实现 → [动手 Agent](../practice/index.md)
