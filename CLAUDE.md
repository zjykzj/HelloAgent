# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 用 Python 从零实现的迷你 Claude Code CLI,按 Claude Code 的可观察行为逐个复刻基础 Agent 能力
- **架构红线**:依赖单向 `helloagent/cli/ → helloagent/ → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关;不预留未实现阶段的空壳目录
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/、Why:architecture.md)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **验收清单**:`contracts/scenarios.md`
- **测试**:`python -m pytest tests/ -v`(假 LLM,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m helloagent [--verbose] [-p PROMPT] [--continue|--resume ID]`(项目根目录)
- **新增工具**:`tools/` 新文件(函数 + `TOOL = ToolSpec(..., read_only=...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文;详见 `/maestro:commit`

## Project Overview

HelloAgent 是一个学习型 Agent 工程:LLM(DeepSeek,OpenAI 兼容协议)作为编排层,
通过 Function Calling 调用应用层工具;按 Claude Code 的基础行为复刻 CLI 交互、工具、权限、流式、会话与上下文管理。

当前能力(v1.0～v3.0 基础闭环):

- CLI 本地斜杠命令 `/help /clear /status /compact /exit`,非交互 `-p`,流式输出与中断;
- 基础工具 `Bash / Read / Write / Edit / Glob / Grep`,只读与副作用工具权限确认;
- JSONL 会话持久化、`--continue` / `--resume`,项目记忆 `CLAUDE.md` 注入系统提示词;
- `LLMError` 分类错误、输入编码校验、回滚与护栏;假 LLM 单测。

当前进度与后续计划见 docs/project/roadmap.md;架构原理与决策记录见 specs/architecture.md;学习与使用文档见 docs/。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、Agent facade(事件 / 权限 / 异常)
- modules/(HOW):LLM 客户端与配置、Agent 循环与会话、CLI 交互层、内置工具行为
- architecture.md(Why):定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本规划、验收节点) | docs/project/roadmap.md |
| 怎么学、怎么用 | docs/(learn/ 原理书、practice/ 动手书、guide/ 使用说明) |
| 怎么验收(场景清单) | contracts/scenarios.md |

CLAUDE.md 不重复定义契约,只引用;发现重复时以 specs/ 为准并删掉此处副本。

## Architecture

依赖方向(单一事实源在 specs/modules/index.md):

```
helloagent/cli/ → helloagent/ → tools/__init__.py(网关) → 各工具文件
```

硬约束:

1. **依赖单向,禁止反向**:tools/ 内工具文件不 import helloagent/;编排层不 import 具体工具文件
2. **tools/ 零框架依赖**:工具 = 纯函数 + ToolSpec 元数据,对 LLM 无感知
3. **core 前端无关**:CLI 只消费 Agent facade(specs/interfaces/spec_agent_facade.md),核心不依赖任何前端
4. **不预支未来结构**:不做 Pi Agent / Web 等未实现阶段的目录或空壳;功能成熟后再评估
5. **权限策略在编排层/CLI**:工具只通过 `read_only` 声明元数据,不内部询问权限

数据流:用户消息入历史 → 循环(LLM 流式决策 → 事件转发 → 权限判断 → 网关调度工具 → 结果回传)
→ 最终文本答复;详见 docs/learn/03-control-patterns/react.md 与 specs/modules/spec_agent_loop.md。

## Critical Implementation Details

1. **Agent 循环**(helloagent/agent.py):`chat()` 内 `for _ in range(config.MAX_TOOL_ROUNDS)`;
   有 tool_calls 则逐个处理权限并执行回传后 `continue`,无则返回 `AgentResponse(text, steps)`。
2. **流式与事件**:`LLMClient.complete()` 内部以 `stream=True` 消费流,通过 `on_text_delta` 回调文本增量;
   Agent 转发为 `TextDelta` / `ToolStart` / `ToolEnd` 事件给 `on_event`;CLI Renderer 消费事件渲染。
3. **权限**(helloagent/agent.py):`get_spec(name).read_only` 为 True 自动执行;
   False 时调用 `permission_handler`(缺省 DENY),支持 ALLOW_ONCE / ALLOW_ALWAYS(按工具名记住)/ DENY;
   拒绝生成失败 ToolResult 回传模型。
4. **LLM 失败回滚**:`LLMError` 或 `ChatAborted`(KeyboardInterrupt)时 `del self._history[start:]`,
   回滚本轮新增消息,防止悬挂 tool_call 脏状态。
5. **网关兜底**(tools/registry.py):`call()` 捕获 TypeError(参数缺失/多余/类型错)→ "参数错误:";
   未知工具 → "未知工具:";其余异常 → "工具执行失败:"。一律 ToolResult(ok=False),不抛异常。
6. **模型非法 JSON 降级**(helloagent/llm.py):tool_calls 参数解析失败时降级 `arguments={}`,
   由工具"参数错误"兜底。
7. **工具结果序列化**(helloagent/agent.py `_serialize`):成功 → JSON(失败退化为 str);失败 → `"错误: {error}"`。
8. **会话**(helloagent/session.py):每会话一个 JSONL,每行一条非 system 消息;成功对话/reset/compact 后原子保存。
9. **上下文压缩**(helloagent/agent.py `compact()`):用 LLM 把非 system 历史总结为摘要,
   替换为 system + 一条 `[对话摘要]` assistant 消息;失败保持原历史。
10. **系统提示词**(helloagent/agent.py `build_system_prompt`):角色 + cwd + 平台 + 工具规则;
    注入工作目录的 `CLAUDE.md`(可经 `HELLOAGENT_MEMORY_FILE` 修改,>20000 字符截断)。
11. **CLI 本地命令**(helloagent/cli/commands.py):斜杠命令全部本地处理,绝不发送给 LLM;
    输入边界校验 UTF-8 可编码性。

## Development Commands

| Command | What It Does |
|---------|--------------|
| `python -m pytest tests/ -v` | 全量单测(假 LLM,不调真实 API) |
| `python -m pytest tests/test_tools.py -v` | 仅工具层单测 |
| `python -m pytest tests/test_agent.py -v` | 仅编排循环单测 |
| `python -m helloagent` | 启动 CLI 对话 |
| `python -m helloagent --verbose` | 启动并显示完整工具调用过程 |
| `python -m helloagent -p "..."` | 非交互模式 |
| `python -m helloagent --continue` | 恢复最近会话 |

全部检查:`python -m pytest tests/ -v`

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

1. **必须在项目根目录运行**:`python -m helloagent` 与 `python -m pytest` 依赖根目录在 sys.path;
   换目录会 `ModuleNotFoundError`。

### [!] 工具注册

2. **显式登记**:新增工具文件后必须在 tools/__init__.py 中 import,否则 get_schemas() 不含该工具;
   工具名全工程唯一,重名注册抛 ValueError。新增工具后还需更新测试中精确断言工具集合的用例。

### [!] 配置

3. **API key 缺失即失败**:.env 不存在或 DEEPSEEK_API_KEY 为空时,LLMClient 构造抛
   `LLMError(kind="config")`,CLI 打印配置错误并退出。CI / 测试不需要 key(单测用假 LLM)。
4. **环境变量优先于 .env**;配置在启动时读取,修改后需重启。
5. **项目记忆**:Agent 默认读取当前工作目录的 `CLAUDE.md` 并注入系统提示词;
   测试用 `memory_file=""` 或 `HELLOAGENT_MEMORY_FILE=""` 隔离。

### [*] 依赖方向

6. **禁止反向 import**:tools/ 不得 import helloagent/;helloagent/ 不得 import 具体工具文件。
7. **CLI 只依赖 facade**:helloagent/cli/ 不直接访问 Agent 内部历史或 LLM 客户端。

### [*] 会话历史

8. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,
   下一次 LLM 调用报错。对策:LLM 失败或用户中断时回滚本轮历史(已实现,勿移除)。

### [*] 编排循环

9. **MAX_TOOL_ROUNDS 护栏**:单请求最多 10 轮工具调用,超限抛 AgentError;历史保留已配对的调用/结果。
10. **工具错误不抛异常**:工具业务失败以 ToolResult(ok=False) 返回;网关 call() 是最后的兜底。
11. **权限拒绝也是结果**:拒绝时不执行工具,返回 `用户拒绝了工具调用` 给模型,不中断对话。
12. **流式事件**:`TextDelta` 仅文本增量;`ToolStart` 在权限允许后执行前;`ToolEnd` 包含被拒绝的情况。

### [*] 思考模式

13. **DEEPSEEK_DISABLE_THINKING 默认关闭思考**:保证工具调用以结构化形式输出;
    需要看推理过程时设 0,但可能影响 FC 结构。

### [*] 测试

14. **单测不调真实 API**:用 ScriptedLLM 按脚本回放 LLMReply、假权限处理器与临时目录;
    新增编排/CLI 行为照此模式,不新增真实 API 测试。
15. **测试隔离**:tests/conftest.py 自动隔离 SESSION_DIR / MEMORY_FILE,避免污染仓库。

## Test Structure

```
tests/
├── conftest.py      # 隔离配置:会话目录 / 项目记忆 / 模型名
├── test_tools.py    # 工具纯函数 + 网关(未知工具 / 参数错误 / 兜底 / 边界)
├── test_agent.py    # 编排循环(假 LLM):流式 / 多步 / 权限 / 回滚 / 护栏 / 会话 / 压缩
├── test_session.py  # JSONL 会话创建 / 加载 / 恢复 / 错误
├── test_llm.py      # 流式解析 / 非法 JSON 降级 / 错误包装
└── test_cli.py      # 本地命令 / 渲染 / 参数 / 打印模式 / 权限
```

契约场景清单:contracts/scenarios.md。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
