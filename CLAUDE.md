# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 按《构建 Agent》课程主题 01 实现的最小 Agent CLI,用 Python 从零实现
- **架构红线**:依赖单向 `helloagent/cli/ → helloagent/ → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关;不预留未实现阶段的目录或空壳
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/、Why:architecture.md)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **验收清单**:`docs/01-minimal-agent/08-assembly-and-testing.md`
- **测试**:`python -m pytest tests/ -v`(假 LLM,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m helloagent`(项目根目录;v1.0 无命令行参数)
- **新增工具**:`tools/` 新文件(函数 + `TOOL = ToolSpec(name=..., description=..., parameters=...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import
- **文档修改先对齐**:修改任何文档(`docs/`、`README*`、`CLAUDE.md`、`specs/` 等)前,必须先与用户对齐修改思路,等用户确认后再实施
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文;详见 `/maestro:commit`
- **标签与发布**:功能/修复检查点完成后创建 annotated tag(阶段初始检查点 `v0.N.0`,阶段内补丁 `v0.7.x`),推送代码和 tag(不创建 GitHub Release)并更新 ROADMAP issue #1;仅 `v1.0.0` 在人工确认后发布 GitHub Release;详见 §Tagging & Release Workflow

## Project Overview

HelloAgent 是一个学习型 Agent 工程:LLM(DeepSeek,OpenAI 兼容协议)作为编排层,
通过 Function Calling 调用应用层纯计算工具;v1.0 是一个完整、独立、可运行的最小 Agent 程序。

当前能力(v1.0):

- 配置读取与校验:`.env` / 环境变量、默认值、缺失或非法值抛 `ConfigError`;
- 非流式 LLM 客户端:解析文本与 `tool_calls`,非法参数 JSON 降级为 `{}`,失败包装为 `LLMError`;
- 工具契约与网关:`ToolSpec` / `ToolResult`、注册、Schema 汇总、按名调度、统一失败兜底与结果截断;
- 内置纯计算工具:`count_words`,带参数校验;结果超长时由网关截断并标记;
- Agent 循环:系统提示词、进程内消息历史、多步工具调用、最大轮数护栏、失败回滚;
- 最小 CLI:`python -m helloagent`,输入循环、`exit` / `quit` / EOF、最终回复与错误恢复;
- 假 LLM 单元测试。

当前进度见 GitHub issue #1（ROADMAP v1.0.0）:https://github.com/zjykzj/HelloAgent/issues/1;架构原理与决策记录见 specs/architecture.md;学习与使用文档见 docs/。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、Agent facade
- modules/(HOW):配置、LLM 客户端、Agent 循环、CLI 交互层、内置纯计算工具行为
- architecture.md(Why):定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本范围、开发检查点) | GitHub issue #1（ROADMAP v1.0.0） |
| 怎么学、怎么用 | docs/(《构建 Agent》课程，当前为 01-minimal-agent/) |
| 怎么验收(场景清单) | docs/01-minimal-agent/08-assembly-and-testing.md |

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
4. **不预支未来结构**:不创建未实现功能的目录或空壳
5. **v1.0 只有纯计算工具**:无权限确认、文件访问、副作用工具、流式、会话持久化

数据流:用户消息入历史 → 循环(LLM 请求 → tool_calls 解析 → 网关调度工具 → 结果回传)
→ 最终文本答复;详见 docs/01-minimal-agent/05-agent-core.md 与 specs/modules/spec_agent_loop.md。

## Critical Implementation Details

1. **Agent 循环**(helloagent/agent.py):`chat()` 校验消息可 UTF-8 编码后记录起点并追加 user 消息;
   循环最多 `max_rounds` 轮调用 `llm.complete(history, schemas())`;
   追加 `reply.raw`;有 `tool_calls` 则逐个调用网关、记录 `ToolCallRecord(call_id, ...)` 并追加 `role=tool` 消息后继续;
   无工具调用返回 `AgentResponse(text, steps)`。
2. **失败回滚**:循环内任何异常执行 `del self._history[start:]` 回滚本轮新增消息后上抛;
   超过最大轮数在循环外抛 `AgentError`,已写入的调用与结果保持配对。
3. **LLM 客户端**(helloagent/llm.py):非流式调用;请求字段为 `model`、`messages`;
   工具列表非空时附加 `tools` 与 `tool_choice="auto"`;`tool_calls` 参数非法 JSON 或非对象时降级为 `{}`,
   并规范化 `raw` 中的 arguments。
4. **配置**(helloagent/config.py):`Settings` 为不可变数据类，字段为 `api_key`、`base_url`、`model`、`max_rounds`;
   `load_settings(env=None)` 无参时加载 `.env` 后读环境变量,传入 `env` 时只读该映射;
   缺失 API Key 或非法格式抛 `ConfigError`。
5. **网关兜底**(tools/registry.py):`call()` 处理未知工具 → `未知工具:`;
   非 dict 参数或 TypeError → `参数错误:`;其余异常或非 `ToolResult` 返回值 → `工具执行失败:`;
   一律返回 `ToolResult(ok=False)`,不抛异常；合法结果超过 `MAX_RESULT_CHARS` 时截断并置 `truncated=True`。
6. **工具结果序列化**(helloagent/agent.py `_serialize`):成功 → JSON(失败退化为 str);失败 → `"错误: {error}"`;
   若 `result.truncated` 为真，追加截断标记 `...[已截断]`。
7. **系统提示词**(helloagent/agent.py `build_system_prompt`):角色 + cwd + 平台 + `count_words` 工具规则;
   不读取 `CLAUDE.md` 或项目记忆文件。
8. **CLI**(helloagent/cli/main.py):`main()` 加载配置、创建 `LLMClient` 与 `Agent(max_rounds=...)`,并输出
   `HelloAgent · <model> · <cwd>` 启动信息;CLI 启动时条件导入 GNU `readline` 启用终端行编辑(不可用时降级);
   默认路径将提示符 `› ` 交给 `input()` 以保留提示符宽度,TTY 下使用 ANSI 提示符样式并清理空输入的提示符行;
   注入 `input_fn` 或自定义输出时由 `run_chat()` 写入指定流并保持纯文本;`run_chat()` 负责空行忽略、
   `exit`/`quit`/EOF 退出、输出最终回复(回复后追加空行);
   捕获 `LLMError` / `AgentError` / `ValueError` 输出 `错误: ...` 后继续;配置错误输出 `配置错误: ...` 并返回 1。
9. **内置工具**:`tools/__init__.py` 显式 import `count_words` 完成导入即注册;
   工具集合为 `count_words`。

## Development Commands

| Command | What It Does |
|---------|--------------|
| `python -m pytest tests/ -v` | 全量单测(假 LLM,不调真实 API) |
| `python -m pytest tests/test_config.py -v` | 配置单测 |
| `python -m pytest tests/test_llm.py -v` | LLM 客户端单测 |
| `python -m pytest tests/test_tools.py -v` | 工具契约、网关与内置工具单测 |
| `python -m pytest tests/test_agent.py -v` | Agent 循环单测 |
| `python -m pytest tests/test_cli.py -v` | CLI 单测 |
| `python -m helloagent` | 启动交互式 CLI |

全部检查:`python -m pytest tests/ -v`

注意:以上命令必须在项目根目录执行(`python -m` 把当前目录加入 sys.path,绝对导入依赖它)。

### 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest
cp .env.example .env              # 填入 DEEPSEEK_API_KEY(必需;.env 不入库)
```

## Tagging & Release Workflow

1. **检查点标签**:功能或修复达到检查点且测试通过后,按“短分支提交 → ff 合并到 `main` → 删除分支”完成 commit;随后创建 annotated tag(阶段初始检查点用 `v0.N.0`,阶段内补丁用 `v0.7.x` 这类 patch tag)。
2. **推送与记录**:推送 `main` 和对应 tag;子标签不创建 GitHub Release;更新 GitHub issue #1(ROADMAP v1.0.0)中的标签列表、状态表与检查项。
3. **v1.0.0 例外**:只有用户明确完成人工验收并确认后,才允许创建 `v1.0.0` tag 与 GitHub Release。
4. **完成前验证**:报告推送完成前,必须确认 `git tag --points-at HEAD` 指向本次提交,且 `git ls-remote --tags origin` 中能看到该 tag。
5. **docs-only 提交**:除非用户明确要求单独打 tag,否则随下一个检查点 tag 一并发布。

## Maestro Configuration

{{AI_MODEL_NAME}} = deepseek-flash[1m]
{{AI_MODEL_EMAIL}} = noreply@deepseek.com
{{REPO_URL}} = https://github.com/zjykzj/HelloAgent
{{PACKAGE_NAME}} = none

### Version Bump Locations

| # | File | Field |
|---|------|-------|
| 1 | `CHANGELOG.md` | `## [X.Y.Z] - YYYY-MM-DD` section header |
| 2 | `helloagent/__init__.py` | `__version__` |

## Known Gotchas

### [!] 运行方式

1. **必须在项目根目录运行**:`python -m helloagent` 与 `python -m pytest` 依赖根目录在 sys.path;
   换目录会 `ModuleNotFoundError`。

### [!] 工具注册

2. **显式登记**:新增工具文件后必须在 tools/__init__.py 中 import,否则 schemas() 不含该工具;
   工具名全工程唯一,重名注册抛 ValueError。新增工具后还需更新测试中精确断言工具集合的用例。

### [!] 配置

3. **API key 缺失即失败**:`.env` 不存在或 `DEEPSEEK_API_KEY` 为空时,`load_settings()` 抛
   `ConfigError`,CLI 打印 `配置错误: ...` 并返回 1。CI / 测试不需要 key(单测用假 LLM)。
4. **环境变量优先于 .env**;配置在启动时读取,修改后需重启;
   测试可直接调用 `load_settings({...})` 注入配置。
5. **v1.0 不读取项目记忆**:不包含 `HELLOAGENT_MEMORY_FILE` 或 `CLAUDE.md` 注入逻辑。

### [*] 依赖方向

6. **禁止反向 import**:tools/ 不得 import helloagent/;helloagent/ 不得 import 具体工具文件。
7. **CLI 只依赖 facade**:helloagent/cli/ 不直接访问 Agent 内部历史或 LLM 客户端实现。

### [*] 编排循环

8. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,
   下一次 LLM 调用报错。对策:循环内异常时回滚本轮历史(已实现,勿移除)。
9. **MAX_ROUNDS 护栏**:单请求最多 `max_rounds` 轮模型调用,超限抛 AgentError("达到最大轮数(N)，已中止");
   历史保留已配对的调用/结果。
10. **工具错误不抛异常**:工具业务失败以 ToolResult(ok=False) 返回;网关 call() 是最后的兜底。
11. **无权限层**:v1.0 只提供纯计算工具,工具契约中不含 read_only 或权限字段。

### [*] 测试

13. **单测不调真实 API**:用 ScriptedLLM 按脚本回放 ModelReply、FakeOpenAI 模拟 SDK 响应与临时目录;
    新增编排/CLI 行为照此模式,不新增真实 API 测试。
14. **测试隔离**:涉及路径的测试使用 `tmp_path`;配置测试直接传 env 映射。

## Test Structure

```
tests/
├── test_config.py   # 配置默认值 / 覆盖 / 校验与 ConfigError
├── test_llm.py      # 非流式请求 / 文本与工具调用解析 / 非法 JSON / 错误包装
├── test_tools.py    # 工具契约 / 网关兜底 / 截断 / count_words
├── test_agent.py    # 编排循环(假 LLM):多步 / 多调用 / 回滚 / 护栏 / 历史
└── test_cli.py      # 输入循环 / 退出 / 错误恢复 / 配置错误 / 集成
```

契约场景清单:docs/01-minimal-agent/08-assembly-and-testing.md。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
