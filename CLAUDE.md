# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 入门对话 Agent。Agent 是任务编排层,通过 Function Calling 调用应用层工具;路线 CLI 先行(V0)→ Web 浏览器版(V1)→ 与 Pi Agent 框架双轨对照(V2)
- **架构红线**:依赖单向 `scratch/cli/ → scratch/core/ → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **验收清单**:`contracts/scenarios.md`(两阶段共跑)
- **测试**:`python -m pytest scratch/tests/ -v`(假 LLM,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m scratch.cli [--verbose]`(项目根目录)
- **新增工具**:`tools/` 新文件(函数 + `TOOL = ToolSpec(...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import
- **换框架命题**:整层替换编排层 + 网关级适配一次;客观验收 = tools/ 零改动 + CLI 零改动 + 契约双跑全绿
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文

## Project Overview

HelloAgent 是一个入门级对话 Agent 工程:LLM(DeepSeek)作为编排层,通过 FC 调用应用层算法工具;
当前工具为加减乘除占位,用于演示 Function Calling、智能体循环与工具调用;本工程定位为学习和入门 Agent。

双轨路线:阶段一(scratch/)从零手写、零框架依赖;阶段二(framework/)用 Pi Agent 重写同样功能,
通过同一批验收契约,产出对照报告。

当前进度:V0.1 地基 ✅、V0.2 对话闭环 ✅、V0.3 会话工程化进行中。
版本规划与当前进度见 docs/project/roadmap.md;架构原理与决策记录见 specs/architecture.md;学习与使用文档见 docs/。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、Agent facade——两阶段实现共同满足
- modules/(HOW):LLM 客户端、Agent 循环的模块契约与依赖方向红线
- architecture.md(Why):总体定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本规划、验收节点) | docs/project/roadmap.md |
| 怎么学、怎么用 | docs/(learn/、guide/) |
| 怎么验收(场景清单) | contracts/scenarios.md |

CLAUDE.md 不重复定义契约,只引用;发现重复时以 specs/ 为准并删掉此处副本。

## Architecture

依赖方向(单一事实源在 specs/modules/index.md):

```
scratch/cli/ → scratch/core/ → tools/__init__.py(网关) → 各工具文件
```

硬约束:

1. **依赖单向,禁止反向**:tools/ 内算法文件不 import 编排层;编排层不 import 具体算法文件
2. **tools/ 零框架依赖**:算法 = 纯函数 + ToolSpec 元数据,对 LLM 无感知
3. **core 前端无关**:CLI / Web 都是它的皮肤,只消费 Agent facade(interfaces/spec_agent_facade.md)
4. **换框架 = 整层替换编排层 + 网关级适配(一次)**:验收 = tools/ 零改动、CLI 零改动、契约双跑全绿

数据流:用户消息入历史 → 循环(LLM 决策 → 网关调度工具 → 结果回传)→ 最终文本答复;详见 docs/learn/03-agent-loop.md 与 specs/modules/spec_agent_loop.md。

## Critical Implementation Details

1. **Agent 循环**(scratch/core/agent.py):`chat()` 内 `for _ in range(MAX_TOOL_ROUNDS)`;有 tool_calls 则逐个执行回传后 `continue`,无则返回 AgentResponse。> **Related gotchas**: [编排循环](#编排循环)
2. **LLM 失败回滚**(scratch/core/agent.py):LLM 非瞬时错误时 `del self._history[start:]` 删除本轮消息,返回错误文本而非抛异常——防止悬挂 tool_call 脏状态。> **Related gotchas**: [会话历史](#会话历史)
3. **网关兜底**(tools/registry.py):`call()` 捕获 TypeError(参数缺失/多余/类型错)→ "参数错误:";未知工具 → "未知工具:";其余异常 → "工具执行失败:"。一律 ToolResult(ok=False),不抛异常。
4. **模型非法 JSON 降级**(scratch/core/llm.py):tool_calls 参数解析失败时降级 `arguments={}`,由工具"参数错误"兜底。
5. **工具结果序列化**(scratch/core/agent.py `_serialize`):成功 → JSON(失败退化为 str);失败 → `"错误: {error}"`。

## Development Commands

| Command | What It Does |
|---------|-------------|
| `python -m pytest scratch/tests/ -v` | 全量单测(假 LLM,不调真实 API) |
| `python -m pytest scratch/tests/test_tools.py -v` | 仅工具层单测 |
| `python -m scratch.cli` | 启动 CLI 对话 |
| `python -m scratch.cli --verbose` | 启动并显示工具调用过程 |

全部检查:`python -m pytest scratch/tests/ -v`

注意:以上命令必须在项目根目录执行(`python -m` 把当前目录加入 sys.path,绝对导入依赖它)。

### 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest
cp .env.example .env              # 填入 DEEPSEEK_API_KEY(必需;.env 不入库)
```

## Maestro Configuration

{{AI_MODEL_NAME}} = deepseek-flash[1m]
{{AI_MODEL_EMAIL}} = noreply@deepseek.com
{{REPO_URL}} = https://github.com/zjykzj/HelloAgent
{{PACKAGE_NAME}} = none

### Version Bump Locations

| # | File | Field |
|---|------|-------|
| 1 | `CHANGELOG.md` | `## [X.Y.Z] - YYYY-MM-DD` section header |

## Known Gotchas

### [!] 运行方式

1. **必须在项目根目录运行**:`python -m scratch.cli` 与 `python -m pytest` 依赖根目录在 sys.path;从 scratch/cli/ 内直接运行会 ImportError。

### [!] 工具注册

2. **显式登记**:新增工具文件后必须在 tools/__init__.py 中 import,否则 get_schemas() 不含该工具,模型永远不会调用它。工具名全工程唯一,重名注册抛 ValueError(启动期暴露)。

### [!] 配置

3. **API key 缺失即失败**:.env 不存在或 DEEPSEEK_API_KEY 为空时,LLMClient 构造抛 ValueError,CLI 捕获后打印"[配置错误]"。CI / 测试不需要 key(单测用假 LLM)。

### [*] 依赖方向

4. **禁止反向 import**:tools/ 不得 import scratch/ 或任何编排层内容;core 不得 import cli。违反会破坏"换框架只改编排层"命题。

### [*] 会话历史

5. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,下一次 LLM 调用报错。对策:LLM 失败时回滚本轮历史(已实现,勿移除)。

### [*] 编排循环

6. **MAX_TOOL_ROUNDS 护栏**:单请求最多 10 轮工具调用,超限抛 AgentError;CLI 已捕获,但 AgentError 不携带部分结果。
7. **工具错误不抛异常**:除零等以 ToolResult(ok=False) 返回,错误消息回传 LLM 由它组织解释;网关 call() 是最后的兜底。

### [*] 思考模式

8. **DEEPSEEK_DISABLE_THINKING 默认关闭思考**:保证工具调用以结构化形式输出;需要看推理过程时设 0,但可能影响 FC 结构。

### [*] 测试

9. **单测不调真实 API**:test_agent.py 用 ScriptedLLM 按脚本回放 LLMReply;新增编排行为测试照此模式,不新增真实 API 测试。

## Test Structure

```
scratch/tests/
├── test_tools.py    # 工具纯函数 + 网关(除零 / 非法参数 / 未知工具 / 边界值)
└── test_agent.py    # 编排循环(假 LLM):单步 / 多步 / 多轮 / 错误回传 / 回滚 / 护栏 / 重置
```

契约场景清单:contracts/scenarios.md(与测试的对应关系见其状态列)。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
