# HelloAgent 设计文档

- 版本:v0.2(第二阶段已决策,代码已实现)
- 日期:2026-12-16(2026-12-17 更新:工程更名 HelloAgent,目录迁至双轨结构)
- 状态:已审阅通过;第二阶段决策见 §10
- 双轨路线与版本规划:[roadmap.md](roadmap.md)
- 契约权威定义:[specs/](../specs/)(WHAT:interfaces / HOW:modules)

---

## 1. 项目定位与目标

**定位**:Agent 作为**任务编排层**,通过 FC(Function Calling)调用**应用层**的算法实现,用户以自然语言多轮对话的方式驱动算法解决问题。

**当前阶段**:应用层先用加减乘除四个函数占位;未来接入真实 CV 算法(COCO 目标检测、ImageNet 分类、COCO 实例分割等),架构与代码路径不变。

**已确认决策**:

| 决策项 | 结论 |
|---|---|
| LLM 服务商 | DeepSeek(API 走 OpenAI 兼容协议) |
| 开发语言 | Python |
| v1 交互载体 | CLI 命令行 |
| 工具调用方式 | v1 进程内函数直调;MCP 作为后续网关后端适配器 |

**第二阶段待定**(本文档不涉及,开发前讨论):具体 SDK 库(openai SDK / 原生 HTTP 等)、模型名、runtime 与依赖管理、配置方案。

---

## 2. 术语

| 术语 | 含义 |
|---|---|
| Agent / 智能体 | LLM + 工具 + 循环(感知 → 决策 → 行动) |
| ReAct 范式 | 智能体的概念框架:LLM 作为大脑,交替进行推理(Thought)、行动(Action)、观察(Observation),根据观察动态调整下一步。**本工程即此范式的实现**;Action/Observation 走原生函数调用协议(而非 2022 论文的文本提示词实现),Thought 默认隐式(可经 `DEEPSEEK_DISABLE_THINKING=0` 显式输出) |
| FC(Function Calling) | LLM ↔ Agent 运行时之间的协议:模型在回复中请求调用某工具并给出参数 |
| MCP | Agent 运行时 ↔ 工具提供方之间的协议(工具服务化);本工程 v2 扩展方向 |
| 任务编排层 | Agent 层:决定"做什么、按什么顺序做" |
| 应用层 | 算法层:具体"怎么做",对 LLM 无感知 |
| 工具契约 | 应用层对编排层暴露的唯一接口:{ 实现函数, name, description, 参数 JSON Schema } |
| 多轮操作 | 两层含义:① 会话多轮(历史保留、可指代前文);② 单次请求内多步工具调用(如 (3+5)×2) |

---

## 3. 总体架构

```
┌─────────────────────────────────────────────────────┐
│  交互层 Interface:CLI / Web / HTTP API              │  ← 用户的入口,可替换
├─────────────────────────────────────────────────────┤
│  任务编排层 Agent Orchestration                      │
│  ┌─────────────┐   ┌──────────────────────┐        │
│  │ LLM(DeepSeek)│ ↔ │ Agent 循环 + 会话状态 │        │
│  └─────────────┘   └──────────┬───────────┘        │
│                               │ FC(函数调用协议)     │
├───────────────────────────────┼─────────────────────┤
│  工具网关层 Tool Gateway:注册表 + 调度器             │  ← 唯一耦合点
│  (本地函数后端 / 未来 MCP 后端)                      │
├───────────────────────────────┼─────────────────────┤
│  应用层 Algorithms(无 LLM 依赖)                      │
│  ┌─────┐ ┌─────┐ ┌─────┐ ┌─────┐ ┌──────────┐     │
│  │ add │ │ sub │ │ mul │ │ div │ │ COCO检测  │ ... │
│  └─────┘ └─────┘ └─────┘ └─────┘ │ ImageNet  │     │
│                                   │ COCO分割  │     │
└───────────────────────────────────┴───────────┴─────┘
```

**五条设计原则**:

1. **应用层完全无感知**:算法是纯 Python 函数 + 元数据,不知道 LLM 的存在。可独立单测、独立发布、被非 Agent 程序直接调用。CV 算法与加减乘除平级接入。
2. **编排层不认识具体算法**:只认识工具 schema(名字、描述、参数 JSON Schema),不认识实现。新增算法编排层零改动。
3. **契约就是"对外接口"**:每个工具文件必须提供工具契约(见 §4.3),注册表只认契约。
4. **面向 CV 预留结果形态**:工具返回值分三种——文本/数字(v1)、富结果(指标 JSON,如 mAP/acc/mIoU)、产物(文件路径/输出图片)。v1 只实现文本/数字,网关接口现在留好字段。
5. **框架是可替换件**:换框架 = 整层替换编排层 + 一条网关适配桥;应用层、交互层、契约不动。适配只做在网关级(一次),不做在工具级(N 次);框架若要求工具 async/有状态,回 tools/ 扩展一次契约,不逐工具改。客观验收:tools/ 零改动、CLI 零改动、contracts 双跑全绿。

---

## 4. 分层设计

### 4.1 交互层 Interface

职责:接收用户输入,展示 Agent 回复;不包含任何业务逻辑。

v1 形态:CLI REPL(`scratch/cli/`,运行 `python -m scratch.cli`),支持 `退出`/`quit` 命令和 `清空`/`clear` 命令。

```python
# 交互层只依赖这一个接口
response: AgentResponse = agent.chat(user_input: str)
```

将来替换为 Web UI / HTTP API 时,编排层一行不动。

### 4.2 任务编排层 Agent Orchestration

职责:维护会话历史;驱动 agent 循环(LLM 决策 ↔ 工具执行);对用户暴露 `chat()`。

```python
class Agent:
    def chat(self, message: str) -> AgentResponse: ...
    def reset(self) -> None: ...          # 清空会话历史
    def history(self) -> list[dict]: ...  # 调试用,观察当前上下文
```

**Agent 循环**(核心逻辑,伪代码):

```python
def chat(self, message):
    history.append(user_message(message))
    steps = []
    for _ in range(MAX_TOOL_ROUNDS):        # 防死循环护栏,默认 10
        reply = llm.complete(history, tool_schemas)   # 一次 LLM 调用
        if reply.tool_calls:                # 模型请求调工具
            history.append(reply)
            for tc in reply.tool_calls:
                result = gateway.call(tc.name, tc.arguments)
                steps.append(ToolCallRecord(name, arguments, result, elapsed))
                history.append(tool_result_message(tc, result))  # 结果回传
            continue                        # 回到循环:让模型看到结果再决策
        else:                               # 模型给出最终答复
            history.append(reply)
            return AgentResponse(text=reply.text, result=steps[-1].data, steps=steps)
    raise AgentError("达到最大工具调用轮数")  # 异常兜底
```

要点:

- **一次请求内多步调用**是循环的自然结果:(3+5)×2 → 先 add 后 multiply。
- **澄清提问零成本**:模型不调工具、直接输出问题文本时,循环返回,问题交给用户,回答后继续。
- **会话多轮**:`history` 跨 `chat()` 调用保留,支持指代前文("再减 2")。
- **错误路径**:工具返回错误(除零)→ 错误消息作为工具结果回传 → 模型向用户友好解释。
- **护栏**:`MAX_TOOL_ROUNDS` 防模型陷入无限调用;LLM 调用失败重试一次,仍失败则返回错误文本(不抛异常给用户)。

**LLM 客户端封装**(`scratch/core/llm.py`):编排层不直接依赖任何 SDK,通过内部接口调用:

```python
class LLMClient:
    def complete(self, messages: list[dict], tools: list[dict]) -> LLMReply: ...
```

`LLMReply` = { 文本 or 工具调用列表 }。换模型/换 SDK 只改此文件。

### 4.3 工具网关层 Tool Gateway(对外接口)

职责:工具注册、schema 汇总(喂给 LLM)、按名调度执行。是编排层与应用层之间**唯一的耦合点**。

```python
# tools/__init__.py —— 对外接口
def register(spec: ToolSpec, fn: Callable) -> None       # 工具文件启动时自注册
def get_schemas() -> list[dict]                          # 转成 FC 协议格式给 LLM
def call(name: str, arguments: dict) -> ToolResult       # 调度执行;未知工具返回错误
```

网关内部预留后端抽象:v1 只有 `LocalBackend`(进程内函数直调);v2 增加 `MCPBackend`(连接 MCP server),二者实现同一 `call()` 语义,上层无感知。

换 Agent 框架同理:框架侧只接触网关,适配在网关级做一次,不做工具级适配;权威定义见 [specs/interfaces/spec_tool_contract.md](../specs/interfaces/spec_tool_contract.md)。

### 4.4 应用层 Algorithms(工具契约)

每个算法一个文件,必须提供一份**工具契约**。以 `tools/add.py` 为例:

```python
# tools/add.py —— 契约:实现函数 + 元数据
def add(a: float, b: float) -> ToolResult:
    """计算两个数的和"""
    return ToolResult.ok(data=a + b)

TOOL = ToolSpec(
    name="add",
    description="计算两个数的和。当用户要求两个数相加时使用。",
    parameters={                      # JSON Schema,LLM 据此生成调用参数
        "type": "object",
        "properties": {
            "a": {"type": "number", "description": "第一个加数"},
            "b": {"type": "number", "description": "第二个加数"},
        },
        "required": ["a", "b"],
    },
)

register(TOOL, add)   # 启动时自注册
```

契约数据类型(`tools/spec.py`):

```python
@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict            # JSON Schema(object)

@dataclass
class ToolResult:
    ok: bool
    data: Any = None            # ok=True:结果数据(数字 / 将来指标 JSON / 产物路径)
    error: str = ""             # ok=False:错误消息,回传给 LLM 由其向用户解释
    # v2 预留字段:artifact_paths: list[str] | None = None
```

要点:

- **契约与实现同文件**:加减乘除、将来 CV 算法,都在各自文件内定义契约并自注册;`tools/__init__.py` 不 import 任何具体算法(自动发现或显式登记,第二阶段定)。
- **错误不抛异常**:除零等以 `ToolResult(ok=False, error="除数不能为零")` 返回——错误信息成为 LLM 的上下文,由它组织自然语言解释。
- **参数校验**:工具函数内校验参数合法性,非法时同样返回 `ok=False`。

---

## 5. 交互协议

### 5.1 用户 → Agent

| 模式 | 形态 | 版本 |
|---|---|---|
| A. 自然语言对话 | "3加5等于多少";将来"用 YOLOv8 在 COCO 验证集上做检测评估" | **v1 核心** |
| B. 结构化任务单 | `{"task":"detection","dataset":"coco","split":"val","model":...}` | v2,格式本阶段只留草案 |
| C. 混合 | 对话开场 → Agent 提问补全缺失参数 → 执行 | 由循环天然支持,不额外开发 |

### 5.2 Agent → 用户(回复协议)

```python
@dataclass
class AgentResponse:
    text: str                          # 文本答复(必有):自然语言总结 / 澄清提问
    result: Any | None = None          # 结果块(可选):结构化数据,来自最后一轮工具调用的 ToolResult.data
    steps: list[ToolCallRecord] = []   # 过程记录(可选开关):本轮调用了哪些工具、参数、耗时、结果
```

设计说明:

- **文本与结构分离**:自然语言由 LLM 负责(`text`),结构化数据由工具负责(`result`),互不代替。
- 澄清提问表现为 `text`(该轮无工具调用),由循环自然产生,不设独立字段。
- CLI 打印 `text` + 可选 `result`;`steps` 做成开关(如 `--verbose`),开发时观察 agent 行为,演示时关闭。

---

## 6. 数据流

### 6.1 v1 验收流:单请求多步 + 多轮指代

```
用户:"算一下 (3+5)×2"
  → 编排层发 DeepSeek(系统提示词 + 历史 + 工具 schema)
  → 模型 FC: add(a=3, b=5)         ┐
  → 网关调度 add → ToolResult(8)    │ 循环:一次请求内两步调用
  → 模型 FC: multiply(a=8, b=2)     ┘
  → 网关调度 multiply → ToolResult(16)
  → 模型输出文本:"结果是 16"
  → AgentResponse(text="结果是 16", result=16, steps=[add, multiply])

用户:"再减 3"                        ← 多轮:history 中已有 16
  → FC: subtract(16, 3) → 13
  → AgentResponse(text="13", result=13, steps=[subtract])
```

### 6.2 v2 展望流:CV 算法(架构同构)

```
用户:"用 YOLOv8 在 COCO 验证集上做检测评估"
  → FC: detection_eval(dataset="coco", split="val", model="yolov8")
  → 网关调度(长任务,可能异步轮询)
  → ToolResult(data={"mAP": 0.52, ...})   ← 富结果
  → 模型总结:"检测评估完成,mAP 为 0.52……"
  → AgentResponse(text=总结, result={指标 JSON})
```

---

## 7. 目录结构(双轨)

```
HelloAgent/
├── docs/
│   ├── design.md          # 本文档(架构与设计)
│   └── roadmap.md         # 版本路线图(功能清单、版本规划、验收节点)
├── tools/                 # 应用层 + 工具网关(共享,框架无关)
│   ├── __init__.py        # 对外接口门面:register / get_schemas / call;导入即注册
│   ├── spec.py            # ToolSpec / ToolResult 契约定义
│   ├── registry.py        # 注册表与调度
│   ├── add.py             # 每个算法一个文件(含契约,自注册)
│   ├── subtract.py
│   ├── multiply.py
│   └── divide.py
├── contracts/             # 验收场景契约:两阶段(scratch/framework)共跑
│   └── scenarios.md       # 权威验收清单(与本文档 §8.2 同步)
├── scratch/               # 阶段一:从零手写(零框架依赖)
│   ├── core/              #   Agent 核心库(前端无关)
│   │   ├── __init__.py    #   对外接口:Agent / LLMClient / ...
│   │   ├── llm.py         #   LLM 客户端封装(换模型/换 SDK 只改此文件)
│   │   ├── agent.py       #   Agent 循环 + 会话历史(原 agent/core.py)
│   │   └── config.py      #   配置(环境变量 / .env)
│   ├── cli/               #   交互层:CLI REPL(退出 / 清空 / --verbose)
│   │   ├── __init__.py
│   │   └── __main__.py    #   入口:python -m scratch.cli
│   └── tests/             #   单测(假 LLM,不调真实 API)
├── web/                   # Web 前端(V1.1 起)
├── framework/             # 阶段二:Pi Agent 重写(V2.0 起)
├── requirements.txt
└── .env.example
```

依赖方向(单向,禁止反向):

```
scratch/cli/ → scratch/core/ → tools/__init__.py(网关) → 各工具文件
```

`tools/` 内的算法文件不 import `agent/`;`agent/` 不 import 具体算法文件。

---

## 8. v1 范围与验收场景

### 8.1 v1 范围

- [ ] 四层目录结构 + 工具契约(spec.py)+ 注册表(对外接口)
- [ ] 加减乘除四个工具,各占一个文件,含契约并自注册
- [ ] Agent 循环:多轮历史 + 单请求内多步工具调用 + MAX_TOOL_ROUNDS 护栏
- [ ] 系统提示词(角色定义、工具使用约定、无法回答时的行为)
- [ ] CLI REPL:对话、退出、清空历史、--verbose 过程日志
- [ ] 错误路径:除零、非法参数、与计算无关的问题礼貌拒答、LLM 调用失败兜底
- [ ] tools/ 纯函数单测(pytest)
- [ ] 配置分离:API key / base_url / 模型名走环境变量

### 8.2 验收场景

> 本表为跨阶段验收契约的权威清单,同步维护于 [contracts/scenarios.md](../contracts/scenarios.md)。

| # | 场景 | 输入 | 预期 |
|---|---|---|---|
| 1 | 简单计算 | "3加5等于多少" | 调 add,回答 8 |
| 2 | 单请求多步 | "算一下 (3+5)×2" | 先 add 后 multiply,回答 16 |
| 3 | 多轮指代 | "3+5" → "再减2" | 第二轮调 subtract,回答 6 |
| 4 | 错误处理 | "5除以0" | 工具返回错误,模型友好解释"除数不能为零" |
| 5 | 拒答 | "今天天气怎么样" | 模型说明自己只会计算,不调工具 |
| 6 | 退出/清空 | "退出" / "清空" | 结束程序 / 清空历史 |
| 7 | 单测 | pytest scratch/tests/ | 全部通过,覆盖除零、非法参数、边界值 |

---

## 9. v2 预留与扩展路线

| 扩展 | 说明 | 触发条件 |
|---|---|---|
| MCP 后端 | 网关增加 MCPBackend,工具服务化,任何支持 MCP 的客户端可用 | 需要跨进程/跨客户端复用工具时 |
| CV 算法接入 | COCO 检测 / ImageNet 分类 / COCO 分割按契约平级接入;涉及异步长任务(任务状态查询)、富结果(指标 JSON)、产物(图片/文件路径)、复杂参数(以文件路径引用而非内联传参) | 应用层就绪后 |
| 结构化任务单 | 用户提交 JSON 任务单,Agent 负责编排执行、进度汇报、结果汇总;格式草案见 §5.1 | 需要可复现、可审计的正式工作流时 |
| 上下文管理 | 历史超长时的裁剪/摘要策略(v1 全量保留在内存) | 长会话或 CV 长任务时 |
| Web / HTTP API | 交互层替换为 Gradio/Streamlit 或 REST;编排层不动 | 需要图形界面或服务化时 |
| 流式输出 | LLM 回复逐 token 输出,改善长等待体验 | 体验优化阶段 |

---

## 10. 第二阶段决策记录(2026-12-16 已决)

| # | 待定项 | 决策 | 理由 |
|---|---|---|---|
| 1 | 具体库 | **openai SDK**(OpenAI 兼容协议) | DeepSeek 官方推荐方式;内建重试;封装在 `scratch/core/llm.py`,换 SDK 只改此文件 |
| 1 | 模型与 base_url | 模型 `deepseek-flash`,base_url `https://api.deepseek.com` | `deepseek-chat` 已于 2026/07/24 弃用,新项目使用 v4 系列模型名(默认 flash 版本) |
| 1 | 思考模式 | 默认关闭(`extra_body={"thinking":{"type":"disabled"}}`) | 保证工具调用以结构化形式输出;可用 `DEEPSEEK_DISABLE_THINKING=0` 打开 |
| 2 | runtime 与依赖管理 | Python 3.12 + pip + requirements.txt | 当前 conda py312 环境已就绪,不引入 uv |
| 3 | 配置方案 | `.env` + python-dotenv + `config.py` | key 走环境变量,`.env` 不入库(.gitignore) |
| 4 | 工具注册方式 | **显式登记**:`tools/__init__.py` 导入即注册 | 4 个工具,显式最透明;工具多了再换目录自动发现 |
| 5 | LLM 采样参数 | temperature=0.7,max_tokens=2048 | 可经环境变量覆盖 |
| 5 | 失败重试 | SDK `max_retries=2`(瞬时错误);非瞬时错误回滚本轮历史并返回错误文本 | 满足"重试一次"要求,且不向用户抛异常 |

实现说明:

- 网关逻辑位于 `tools/registry.py`,`tools/__init__.py` 作为对外接口门面(再导出 + 导入即注册)
- 编排层单测(`scratch/tests/test_agent.py`)用脚本化假 LLM 驱动 Agent 循环,不调真实 API,覆盖验收场景 2/3/4 与护栏、回滚
- 验收场景 1~7 中,除真实对话外均已由测试覆盖;真实对话待配置 API key 后人工验收
