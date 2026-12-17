# HelloAgent

> 🧭 **Agent = 任务编排层,工具 = 应用层。**
>
> 入门对话 Agent 工程:通过 Function Calling 调用应用层工具 —— 先从零手写,再用框架重写以验证架构可替换。

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

一个先于框架、从零开始的对话 Agent:LLM(DeepSeek)做编排,Function Calling 调度应用层工具,命令行是它的前端。
当前工具为加减乘除占位,逐步扩展(时间/天气/联网搜索),最终接入 CV 算法(COCO 检测 / ImageNet 分类 / COCO 分割)。

---

## 📦 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # 然后填入 DEEPSEEK_API_KEY=sk-xxxx
```

API Key 必填 —— 缺失时 CLI 打印配置错误;单测不需要 key。

---

## 🚀 快速开始

### 💬 命令行对话

必须在项目根目录运行(`python -m` 依赖根目录在 sys.path):

```bash
python -m scratch.cli            # 普通模式
python -m scratch.cli --verbose  # 显示工具调用过程
```

当前 Agent 用中文回复。示例会话:

```
你> 3加5等于多少
Agent> 3 + 5 = 8
      [结果] 8

你> 那再乘以2呢        ← 多轮:指代前文结果
你> 算一下 (3+5)×2     ← 单请求多步:先 add 后 multiply
你> 5除以0             ← 错误路径:模型友好解释"除数不能为零"
你> 今天天气怎么样      ← 拒答:模型说明自己只会计算
你> 清空               ← 清空对话历史
你> 退出               ← 结束
```

### 🛠️ 新增一个工具

1. 在 `tools/` 新建 `mytool.py`:实现函数 + `TOOL = ToolSpec(name, description, parameters)` + `register(TOOL, fn)`
2. 在 `tools/__init__.py` 中 import 该模块(显式登记)

将来接入 COCO 检测等 CV 算法,步骤完全相同。

### 🗺️ 当前进度

- ✅ V0.1 地基:三层结构、契约、网关、单测
- ✅ V0.2 对话闭环:FC、多轮、多步、错误兜底
- ⏳ V0.3 会话工程化:多会话、持久化、参数校验(见 [roadmap.md](docs/roadmap.md))

---

## 🔧 开发

### 🧪 测试

**20 个由脚本化假 LLM 驱动的单测 —— 不调真实 API。**

```bash
python -m pytest scratch/tests/ -v               # 全量单测(项目根目录执行)
python -m pytest scratch/tests/test_tools.py -v  # 仅工具层单测
```