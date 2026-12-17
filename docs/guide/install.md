# 安装与配置

## 环境要求

- Python 3.12+
- 一个 DeepSeek API Key([platform.deepseek.com](https://platform.deepseek.com/))

## 1. 获取代码并安装依赖

```bash
git clone https://github.com/zjykzj/HelloAgent.git
cd HelloAgent
pip install -r requirements.txt
```

`requirements.txt` 包含三个依赖:

| 依赖 | 用途 |
|---|---|
| `openai` | 调用 DeepSeek 的 OpenAI 兼容协议 SDK |
| `python-dotenv` | 从 `.env` 加载配置 |
| `pytest` | 运行单元测试 |

## 2. 配置 API Key

```bash
cp .env.example .env
```

编辑 `.env`,填入你的 Key:

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx
```

> `.env` 已在 `.gitignore` 中,不会被提交到仓库。其余配置项都有默认值,通常只需填 Key。

## 3. 验证安装

在**项目根目录**运行单元测试(使用脚本化假 LLM,不会调用真实 API,也不需要 Key):

```bash
python -m pytest scratch/tests/ -v
```

看到全部用例通过即安装成功。接下来去 [快速开始](quickstart.md) 开启第一次对话。
