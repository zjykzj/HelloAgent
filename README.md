# HelloAgent

> 🧭 **Agent = orchestration layer; tools = application layer.**
>
> An entry-level conversational agent that calls application tools via function calling — scratch-built first, then rewritten on a framework to prove the architecture holds.

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.12+-blue.svg" alt="Python 3.12+"></a>
  <a href="https://api-docs.deepseek.com/"><img src="https://img.shields.io/badge/LLM-DeepSeek-4D6BFE" alt="DeepSeek"></a>
  <a href="requirements.txt"><img src="https://img.shields.io/badge/SDK-openai%20compatible-00a67e" alt="OpenAI compatible"></a>
  <br>
  <img src="https://img.shields.io/badge/interface-CLI-333333" alt="CLI">
  <img src="https://img.shields.io/badge/tools-function%20calling-6f42c1" alt="Function Calling">
  <img src="https://img.shields.io/badge/specs-SDD-orange" alt="SDD">
</p>

A conversational agent built from scratch before any framework: the LLM (DeepSeek) orchestrates, function calling dispatches application-layer tools, and a plain CLI is the front end. The current toolset is arithmetic placeholders; it will grow to time / weather / web search and finally CV algorithms (COCO detection / ImageNet classification / COCO segmentation).

---

## 📦 Installation

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest

cp .env.example .env              # then set DEEPSEEK_API_KEY=sk-xxxx
```

The API key is required — the CLI reports a configuration error if it is missing. Tests do not need a key.

---

## 🚀 Quick Start

### 💬 Chat from the CLI

Run from the project root (`python -m` relies on it):

```bash
python -m scratch.cli            # normal mode
python -m scratch.cli --verbose  # show tool-call steps
```

The agent currently replies in Chinese. Sample session:

```
你> 3加5等于多少
Agent> 3 + 5 = 8
      [结果] 8

你> 那再乘以2呢        ← multi-turn: refers to the previous result
你> 算一下 (3+5)×2     ← multi-step in one request: add then multiply
你> 5除以0             ← error path: model explains "division by zero"
你> 今天天气怎么样      ← out-of-scope: model politely declines
你> 清空               ← clear conversation history
你> 退出               ← exit
```

### 🛠️ Add a New Tool

1. Create `tools/mytool.py`: implement the function + `TOOL = ToolSpec(name, description, parameters)` + `register(TOOL, fn)`
2. Import the module in `tools/__init__.py` (explicit registration)

Adding CV algorithms such as COCO detection later follows exactly the same steps.

### 🗺️ Current Status

- ✅ V0.1 Foundation: layers, contracts, gateway, unit tests
- ✅ V0.2 Chat loop: FC, multi-turn, multi-step, error handling
- ⏳ V0.3 Sessions: multi-session, persistence, schema validation (see [roadmap.md](docs/roadmap.md))

---

## 🔧 Development

### 🧪 Testing

**20 unit tests driven by a scripted fake LLM — no real API calls.**

```bash
python -m pytest scratch/tests/ -v               # all tests (run from project root)
python -m pytest scratch/tests/test_tools.py -v  # tool layer only
```