# 快速开始

从零开始,把 HelloAgent 跑起来,并完成第一次对话。

## 环境要求

- Python 3.12+
- 一个 DeepSeek API Key(在 [platform.deepseek.com](https://platform.deepseek.com/) 获取)

## 1. 安装依赖

```bash
git clone https://github.com/zjykzj/HelloAgent.git
cd HelloAgent
pip install -r requirements.txt
```

`requirements.txt` 只有三个依赖:

| 依赖 | 用途 |
|---|---|
| `openai` | 以 OpenAI 兼容协议调用 DeepSeek |
| `python-dotenv` | 从 `.env` 加载配置 |
| `pytest` | 运行单元测试 |

<a id="api-key"></a>
## 2. 配置 API Key

```bash
cp .env.example .env
```

编辑 `.env`,填入你的 Key:

```ini
DEEPSEEK_API_KEY=sk-xxxxxxxx
```

`.env` 已在 `.gitignore` 中,不会被提交。其余配置项都有默认值,通常只需要填 Key;
完整配置项见 [使用与配置](usage.md#config)。

## 3. 验证安装

在**项目根目录**运行单元测试。测试使用脚本化假 LLM,不调用真实 API,也不需要 Key:

```bash
python -m pytest scratch/tests/ -v
```

全部用例通过即安装成功。

> **注意**:之后所有命令都必须在项目根目录执行。`python -m` 依赖当前目录在模块搜索路径中,
> 换到其他目录会出现 `ModuleNotFoundError`。

## 4. 开始第一次对话

```bash
python -m scratch.cli
```

启动后输入消息即可:

```text
HelloAgent 对话助手。输入消息开始对话;
输入 退出/quit 结束,清空/clear 清空历史。

你> 3加5等于多少
Agent> 3 + 5 = 8
      [结果] 8
```

> 示例中的回复由模型生成,实际措辞可能不同;`[结果]` 是工具返回的结构化数据。

下面这些输入覆盖了主要能力:

```text
你> 3加5等于多少          ← 单步工具调用
你> 那再乘以2呢           ← 多轮对话:指代上一轮结果
你> 算一下 (3+5)×2        ← 单请求多步:先 add 后 multiply
你> 5除以0                ← 工具错误:模型向用户解释"除数不能为零"
你> 今天天气怎么样        ← 超出范围:模型礼貌说明只会计算
你> 清空                  ← 清空对话历史
你> 退出                  ← 结束程序
```

## 5. 观察工具调用过程

加上 `--verbose`,可以看到每一步工具调用的参数、结果与耗时:

```bash
python -m scratch.cli --verbose
```

```text
你> 算一下 (3+5)×2
  [✓] add{'a': 3, 'b': 5} → 8 (0.001s)
  [✓] multiply{'a': 8, 'b': 2} → 16 (0.000s)
Agent> (3 + 5) × 2 = 16
      [结果] 16
```

## 接下来

- 交互命令、输出格式、配置与故障排查 → [使用与配置](usage.md)
- 理解这背后发生了什么 → [什么是 Agent](../learn/01-what-is-an-agent.md)
