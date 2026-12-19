# 快速开始

从零开始，把 HelloAgent 跑起来，并完成第一次对话。

***当前运行环境：Python 3.12***

## 1. 安装依赖

```bash
git clone https://github.com/zjykzj/HelloAgent.git
cd HelloAgent
pip install -r requirements.txt
```

`requirements.txt` 只有三个依赖：

| 依赖 | 用途 |
|---|---|
| `openai` | 以 OpenAI 兼容协议调用 DeepSeek |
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

启动后会先显示一行启动信息，再显示提示符 `› `。输入问题即可开始对话：

```text
HelloAgent · deepseek-flash · /path/to/HelloAgent

› 看一下 README.md 的前 5 行
README.md 的前 5 行主要介绍了项目定位、最小 Agent 循环和快速开始方式……
```

Agent 会根据需要调用内置只读工具 `Read`、`Glob`、`Grep` 查看当前工作目录中的文件，
然后输出最终回答。示例中的回答由模型生成，实际措辞可能不同。

输入 `exit`、`quit`，或按 `Ctrl+D` 退出程序。
