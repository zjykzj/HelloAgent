# HelloAgent

An entry-level conversational agent project: the agent acts as the **orchestration layer** and calls tools in the **application layer** via function calling. The toolset currently uses arithmetic as placeholders, will expand to time / weather / web search, and will eventually include CV algorithms (COCO detection / ImageNet classification / COCO segmentation).

Roadmap: **CLI first (V0) → web version (V1) → dual-track comparison with the Pi Agent framework (V2)**. Phase 1 (`scratch/`) is written entirely from scratch with zero framework dependencies; phase 2 (`framework/`) reimplements the same functionality with a mature framework.

- Architecture & design: [docs/design.md](docs/design.md) (Chinese)
- Roadmap: [docs/roadmap.md](docs/roadmap.md) (Chinese)
- Acceptance contract: [contracts/scenarios.md](contracts/scenarios.md) (Chinese)
- 中文说明:[README.zh-CN.md](README.zh-CN.md)

## Quick Start

```bash
pip install -r requirements.txt

# 1. Configure the API key
cp .env.example .env
#    Edit .env and set DEEPSEEK_API_KEY=sk-xxxx

# 2. Run tests (scripted fake LLM, no real API calls)
python -m pytest scratch/tests/ -v

# 3. Start chatting (from the project root)
python -m scratch.cli            # normal mode
python -m scratch.cli --verbose  # show tool-call steps
```

## Usage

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

## Project Structure

```
HelloAgent/
├── CLAUDE.md           # must-read for AI collaborators: red lines, commands, gotchas
├── docs/               # design.md + roadmap.md
├── specs/              # authoritative contracts (WHAT: interfaces/; HOW: modules/)
├── tools/              # application layer + tool gateway (shared, framework-agnostic)
│   ├── spec.py         #   ToolSpec / ToolResult contract types
│   ├── registry.py     #   tool gateway: register / get_schemas / call
│   └── add.py ...      #   arithmetic tools (one file per algorithm, self-registering)
├── contracts/          # acceptance scenarios: shared by both tracks
├── scratch/            # phase 1: written from scratch (zero framework deps)
│   ├── core/           #   agent core library: llm.py + agent.py + config.py
│   ├── cli/            #   CLI frontend: python -m scratch.cli
│   └── tests/          #   unit tests (fake LLM, no real API calls)
├── web/                # web frontend (from V1.1)
└── framework/          # phase 2: Pi Agent rewrite (from V2.0)
```

## Adding a New Tool

1. Create `tools/mytool.py`: implement the function + `TOOL = ToolSpec(name, description, parameters)` + `register(TOOL, fn)`
2. Import the module in `tools/__init__.py`

Adding CV algorithms such as COCO detection later follows exactly the same steps.

## Current Status

- ✅ V0.1 Foundation: layers, contracts, gateway, unit tests
- ✅ V0.2 Chat loop: FC, multi-turn, multi-step, error handling
- ⏳ V0.3 Sessions: multi-session, persistence, schema validation (see [roadmap.md](docs/roadmap.md))
