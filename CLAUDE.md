# CLAUDE.md

## Quick Reference(Read First)

- **工程定位**:HelloAgent —— 按《构建 Agent》课程主题 02 实现的工作区 Agent CLI,用 Python 从零实现
- **架构红线**:依赖单向 `helloagent/cli/ → helloagent/(含 approval / startup) → tools/__init__.py(网关) → 各工具文件`,禁止反向;tools/ 零框架依赖;core 前端无关;确认器通过接口注入;不预留未实现阶段的目录或空壳
- **契约权威**:`specs/`(WHAT:interfaces/、HOW:modules/、Why:architecture.md)——改动契约走 SDD(spec 先行,见 §Spec Maintenance)
- **验收清单**:`docs/02-workspace-agent/09-assembly-and-testing.md`
- **测试**:`python -m pytest tests/ -v`(假 LLM / 假确认器,不调真实 API;必须在项目根目录执行)
- **启动**:`python -m helloagent [--workspace DIR]`(项目根目录;工作区也可由 `HELLOAGENT_WORKSPACE` 指定)
- **新增工具**:普通纯计算工具在 `tools/` 新文件(函数 + `TOOL = ToolSpec(...)` + `register(TOOL, fn)`),并在 `tools/__init__.py` 中 import;工作区文件工具在 `tools/workspace_tools.py` 中通过 `register_workspace_tools(workspace_root)` 在启动时注册;写入类工具设置 `requires_approval=True`
- **文档修改先对齐**:修改任何文档(`docs/`、`README*`、`CLAUDE.md`、`specs/` 等)前,必须先与用户对齐修改思路,等用户确认后再实施
- **提交语言**:git commit message 与 CHANGELOG.md 一律使用英文;详见 `/maestro:commit`
- **标签与发布**:功能/修复检查点完成后创建 annotated tag(当前规划 `v2.0.0-alpha.N`),推送代码和 tag(不创建 GitHub Release)并更新 ROADMAP issue #3;仅 `v2.0.0` 在人工确认后发布 GitHub Release;详见 §Tagging & Release Workflow

## Project Overview

HelloAgent 是一个学习型 Agent 工程:LLM(DeepSeek,OpenAI 兼容协议)作为编排层,
通过 Function Calling 调用应用层工具;v2.0 在 v1.0 最小 Agent 之上增加受控的本地文件工作区能力,
是一个完整、独立、可运行的工作区 Agent 程序。

当前能力(v2.0):

- 配置读取与校验:`.env` / 环境变量 / `--workspace`,工作区根目录解析为绝对路径并在启动时检查存在且为目录;缺失或非法值抛 `ConfigError`;
- 非流式 LLM 客户端:解析文本与 `tool_calls`,非法参数 JSON 降级为 `{}`,失败包装为 `LLMError`;
- 工具契约与网关:`ToolSpec`(含 `requires_approval` 程序侧标记)/ `ToolResult`、注册、Schema 汇总、确认要求查询、按名调度、统一失败兜底与结果截断;
- 内置工具:工作区文件工具 `list_files` / `read_file` / `search_text`(只读)与 `write_file` / `edit_file`(需要确认);保留纯计算工具 `count_words`;
- 权限与审批:确认请求 / 确认结果 / 确认器接口,默认拒绝;无确认器、EOF、中断、异常或回答不明确一律拒绝;
- Agent 循环:系统提示词、进程内消息历史、多步工具调用、写入前确认、拒绝结果配对写回、最大轮数护栏、失败回滚;
- 启动装配:`helloagent/startup.py` 注册工作区工具、创建客户端与 Agent、注入确认器;
- CLI:`python -m helloagent [--workspace DIR]`,输入循环、终端确认器、`exit` / `quit` / EOF、最终回复与错误恢复;
- 假 LLM / 假确认器单元测试。

当前进度见 GitHub issue #3（ROADMAP v2.0.0）:https://github.com/zjykzj/HelloAgent/issues/3;v1.0 历史见 issue #1;架构原理与决策记录见 specs/architecture.md;学习与使用文档见 docs/。

## Specifications

`specs/` 是契约的权威定义(单一事实源):

- interfaces/(WHAT):工具契约 + 网关协议、审批契约、Agent facade
- modules/(HOW):配置、启动装配、LLM 客户端、权限与审批、Agent 循环、CLI 交互层、内置工具行为
- architecture.md(Why):定位、架构原则与关键设计决策

| 内容 | 位置 |
|---|---|
| 每次改动都要读:红线、命令、坑 | CLAUDE.md(本文件) |
| 契约权威定义(签名 / 协议 / 语义) | specs/(interfaces/ WHAT、modules/ HOW) |
| 为什么(架构原理、决策记录) | specs/architecture.md |
| 什么时候做(版本范围、开发检查点) | GitHub issue #3（ROADMAP v2.0.0） |
| 怎么学、怎么用 | docs/(《构建 Agent》课程，当前主题为 02-workspace-agent/) |
| 怎么验收(场景清单) | docs/02-workspace-agent/09-assembly-and-testing.md |

CLAUDE.md 不重复定义契约,只引用;发现重复时以 specs/ 为准并删掉此处副本。

## Architecture

依赖方向(单一事实源在 specs/modules/index.md):

```
helloagent/cli/ → helloagent/(agent / approval / startup) → tools/__init__.py(网关) → 各工具文件
```

硬约束:

1. **依赖单向,禁止反向**:tools/ 内工具文件不 import helloagent/;编排层不 import 具体工具文件(通过 `tools` 包公开的网关/注册接口)
2. **tools/ 零框架依赖**:工具 = 函数 + ToolSpec 元数据,对 LLM 无感知
3. **core 前端无关**:CLI 只消费 Agent facade(specs/interfaces/spec_agent_facade.md)与审批契约(specs/interfaces/spec_approval_contract.md),核心不依赖任何前端
4. **权限与审批独立**:`helloagent/approval.py` 不依赖 CLI、模型客户端或具体工具
5. **工作区固定**:文件工具只接受启动时注入的工作区根目录,不接受模型传入的根目录
6. **不预支未来结构**:不创建未实现功能的目录或空壳
7. **v2.0 边界**:无系统命令执行(`run_command`)、无网络访问、无文件删除、无流式输出、无会话持久化、无会话级授权

数据流:用户消息入历史 → 循环(LLM 请求 → tool_calls 解析 → 需要确认则请求确认 → 网关调度工具 → 结果回传)
→ 最终文本答复;拒绝执行则生成失败工具结果写回历史后继续循环。详见 docs/02-workspace-agent/ 与 specs/modules/spec_agent_loop.md。

## Critical Implementation Details

1. **Agent 循环**(helloagent/agent.py):`Agent(llm, *, max_rounds=10, workspace_root=None, system_prompt=None, approver=None)`;
   `chat()` 校验消息可 UTF-8 编码后记录起点并追加 user 消息;
   循环最多 `max_rounds` 轮调用 `llm.complete(history, schemas())`;
   追加 `reply.raw`;有 `tool_calls` 则逐个处理:
   查询 `tools.registry.requires_approval(name)`;需要确认时调用 `helloagent.approval.request_approval(...)`,
   允许则调用网关并记录 `approval="approved"`,拒绝则生成 `ToolResult.failure("用户拒绝执行")` 并记录 `approval="denied"`;
   不需要确认则直接调用网关,`approval="not_required"`;
   每个调用记录 `ToolCallRecord(call_id, ..., approval)` 并追加 `role=tool` 消息;无工具调用返回 `AgentResponse(text, steps)`。
2. **失败回滚**:循环内任何系统级异常执行 `del self._history[start:]` 回滚本轮新增消息后上抛;
   超过最大轮数在循环外抛 `AgentError`,已写入的调用与结果保持配对;使用者拒绝属于工具业务失败,不回滚。
3. **LLM 客户端**(helloagent/llm.py):非流式调用;请求字段为 `model`、`messages`;
   工具列表非空时附加 `tools` 与 `tool_choice="auto"`;`tool_calls` 参数非法 JSON 或非对象时降级为 `{}`,
   并规范化 `raw` 中的 arguments。
4. **配置**(helloagent/config.py):`Settings` 为不可变数据类，字段为 `api_key`、`base_url`、`model`、`max_rounds`、`workspace_root`;
   `load_settings(env=None, *, workspace=None)` 无参时加载 `.env` 后读环境变量,传入 `env` 时只读该映射;
   `workspace` 参数优先于 `HELLOAGENT_WORKSPACE`,再默认当前目录;工作区必须存在且为目录,解析为绝对路径;
   缺失 API Key、非法格式或无效工作区抛 `ConfigError`。
5. **网关兜底**(tools/registry.py):`call()` 处理未知工具 → `未知工具:`;
   非 dict 参数或 TypeError → `参数错误:`;其余异常或非 `ToolResult` 返回值 → `工具执行失败:`;
   一律返回 `ToolResult(ok=False)`,不抛异常；合法结果超过 `MAX_RESULT_CHARS` 时截断并置 `truncated=True`;
   `requires_approval(name)` 返回工具说明中的确认要求(未知工具返回 False);`schemas()` 不暴露该程序侧标记。
6. **工具结果序列化**(helloagent/agent.py `_serialize`):成功 → JSON(失败退化为 str);失败 → `"错误: {error}"`;
   若 `result.truncated` 为真，追加截断标记 `...[已截断]`。
7. **系统提示词**(helloagent/agent.py `build_system_prompt`):角色 + 工作区根目录 + 平台 + 工具使用规则
   (`list_files`/`read_file`/`search_text`/`write_file`/`edit_file`/`count_words`);不读取 `CLAUDE.md` 或项目记忆文件。
8. **权限与审批**(helloagent/approval.py):定义 `ApprovalRequest` / `ApprovalDecision` / `Approver` 协议;
   `build_approval_request` 为 `write_file` / `edit_file` 生成操作摘要并解析展示用目标路径;
   `request_approval` 在无确认器、EOF/KeyboardInterrupt、异常、无效结果或 `allowed=False` 时一律返回拒绝;
   每次调用独立确认,不缓存决定。
9. **工作区文件工具**(tools/workspace_tools.py、tools/paths.py):
   `resolve_workspace_path(root, requested)` 校验非空字符串路径、解析符号链接、按路径层级确认位于根目录内;
   越界抛 `WorkspacePathError`,工具返回失败结果;
   `list_files` / `read_file` / `search_text` 只读(`requires_approval=False`);
   `write_file` / `edit_file` 写入(`requires_approval=True`),`edit_file` 仅在原文唯一匹配时替换;
   文件工具不询问用户、不依赖 helloagent,通过 `register_workspace_tools(root)` 在启动时以固定根目录注册。
10. **启动装配**(helloagent/startup.py):`build_agent(settings, *, llm=None, approver=None)` 注册工作区文件工具,
    缺省创建 `LLMClient(settings)`,创建 `Agent(max_rounds=..., workspace_root=..., approver=...)`;
    同一进程重复装配会因工具重名抛 `ValueError`。
11. **CLI**(helloagent/cli/main.py):`main(argv=None)` 解析可选 `--workspace DIR`,调用 `load_settings(workspace=...)`,
    创建 `TerminalApprover`,调用 `build_agent`,并输出 `HelloAgent · <model> · <workspace_root>` 启动信息;
    `helloagent/cli/terminal_approver.py` 展示确认提示(工具名、操作摘要、目标路径、`允许执行？[y/N] `),
    仅 `y`/`yes` 允许,默认拒绝,EOF/Ctrl-C 返回拒绝;
    CLI 启动时条件导入 GNU `readline` 启用终端行编辑(不可用时降级);
    默认路径将提示符 `› ` 交给 `input()` 以保留提示符宽度,TTY 下使用 ANSI 提示符样式并清理空输入的提示符行;
    注入 `input_fn` 或自定义输出时由 `run_chat()` 写入指定流并保持纯文本;`run_chat()` 负责空行忽略、
    `exit`/`quit`/EOF 退出、输出最终回复(回复后追加空行);
    捕获 `LLMError` / `AgentError` / `ValueError` 输出 `错误: ...` 后继续;配置错误输出 `配置错误: ...` 并返回 1。
12. **内置工具登记**:`tools/__init__.py` 显式 import `count_words` 完成导入即注册,并导出 `register_workspace_tools`;
    启动装配注册 5 个文件工具;内置工具集合为 `count_words` + 5 个文件工具。

## Development Commands

| Command | What It Does |
|---------|--------------|
| `python -m pytest tests/ -v` | 全量单测(假 LLM / 假确认器,不调真实 API) |
| `python -m pytest tests/test_config.py -v` | 配置与工作区校验单测 |
| `python -m pytest tests/test_llm.py -v` | LLM 客户端单测 |
| `python -m pytest tests/test_tools.py -v` | 工具契约、网关与 `count_words` 单测 |
| `python -m pytest tests/test_workspace_tools.py -v` | 工作区文件工具与路径边界单测 |
| `python -m pytest tests/test_approval.py -v` | 权限与审批单测 |
| `python -m pytest tests/test_agent.py -v` | Agent 循环与确认流程单测 |
| `python -m pytest tests/test_startup.py -v` | 启动装配单测 |
| `python -m pytest tests/test_cli.py -v` | CLI 与终端确认器单测 |
| `python -m helloagent --workspace /path/to/workspace` | 启动交互式工作区 CLI |

全部检查:`python -m pytest tests/ -v`

注意:以上命令必须在项目根目录执行(`python -m` 把当前目录加入 sys.path,绝对导入依赖它)。

### 安装

```bash
pip install -r requirements.txt   # openai / python-dotenv / pytest
cp .env.example .env              # 填入 DEEPSEEK_API_KEY(必需;.env 不入库)
```

## Tagging & Release Workflow

1. **检查点标签**:功能或修复达到检查点且测试通过后,按“短分支提交 → ff 合并到 `main` → 删除分支”完成 commit;随后创建 annotated tag(阶段初始检查点 `v2.0.0-alpha.1` 起,阶段内补丁沿用对应的 alpha 子标签)。
2. **推送与记录**:推送 `main` 和对应 tag;子标签不创建 GitHub Release;更新 GitHub issue #3（ROADMAP v2.0.0）中的标签列表、状态表与检查项。
3. **v2.0.0 例外**:只有用户明确完成人工验收并确认后,才允许创建 `v2.0.0` tag 与 GitHub Release;实现完成后不得自行发布 v2.0.0。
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

2. **显式登记**:普通工具新增后必须在 `tools/__init__.py` 中 import;工作区文件工具由启动装配调用
   `register_workspace_tools(workspace_root)` 注册;工具名全工程唯一,重名注册抛 `ValueError`。
   测试通过 `tests/conftest.py` 自动隔离工具注册表。新增工具后更新测试中精确断言工具集合的用例。
3. **根目录不接受模型参数**:文件工具通过闭包绑定启动时传入的 `workspace_root`;模型只能在 `path` 参数中给出工作区内路径。

### [!] 配置

4. **API key 缺失即失败**:`.env` 不存在或 `DEEPSEEK_API_KEY` 为空时,`load_settings()` 抛
   `ConfigError`,CLI 打印 `配置错误: ...` 并返回 1。CI / 测试不需要 key(单测用假 LLM)。
5. **工作区校验**:工作区必须存在且为目录;显式 `workspace` 参数优先于 `HELLOAGENT_WORKSPACE`,
   再默认当前目录;解析为绝对路径后固定。
6. **环境变量优先于 .env**;配置在启动时读取,修改后需重启;
   测试可直接调用 `load_settings({...})` 注入配置。
7. **v2.0 不读取项目记忆**:不包含 `HELLOAGENT_MEMORY_FILE` 或 `CLAUDE.md` 注入逻辑。

### [*] 依赖方向

8. **禁止反向 import**:tools/ 不得 import helloagent/;helloagent/ 不得 import 具体工具文件(通过 tools 包公开接口)。
9. **CLI 只依赖 facade 与审批契约**:helloagent/cli/ 不直接访问 Agent 内部历史或 LLM 客户端实现;
   终端确认器实现 `Approver` 接口并通过启动装配注入 Agent。

### [*] 权限与路径边界

10. **默认拒绝**:无确认器、EOF、KeyboardInterrupt、确认器异常或返回无效结果时一律拒绝;
    每次需要确认的调用单独确认,无会话级授权。
11. **拒绝不是异常**:拒绝执行由 Agent 核心生成 `ToolResult.failure("用户拒绝执行")`,使用原调用 ID 写回历史,
    循环继续,不触发回滚。
12. **路径边界由代码强制**:每次文件访问前调用 `resolve_workspace_path`;`..`、越界绝对路径与符号链接逃逸都拒绝;
    使用者确认不能绕过路径校验;路径校验失败不产生任何文件改动。
13. **编辑匹配规则**:`edit_file` 只在 `old_text` 非空且精确出现一次时替换;0 次或多次返回失败且文件不变。

### [*] 编排循环

14. **悬挂 tool_call**:LLM 请求工具调用后、结果回传前若发生异常,历史中会留下无结果的 tool_call,
    下一次 LLM 调用报错。对策:循环内系统级异常时回滚本轮历史(已实现,勿移除);
    被拒绝的调用仍须写回配对失败结果。
15. **MAX_ROUNDS 护栏**:单请求最多 `max_rounds` 轮模型调用,超限抛 AgentError("达到最大轮数(N)，已中止");
    历史保留已配对的调用/结果;被拒绝的调用仍产生工具结果并计入轮数。
16. **工具错误不抛异常**:工具业务失败(含路径越界、文件错误、匹配失败)以 ToolResult(ok=False) 返回;
    网关 call() 是最后的兜底。

### [*] 测试

17. **单测不调真实 API**:用 ScriptedLLM 按脚本回放 ModelReply、FakeOpenAI 模拟 SDK 响应、假确认器回放允许/拒绝,
    文件测试使用 `tmp_path`;不新增真实 API 或真实终端测试。
18. **测试隔离**:`tests/conftest.py` 自动保存/恢复工具注册表,避免工作区文件工具跨测试污染;
    配置测试直接传 env 映射;确认流程测试注入假确认器。

## Test Structure

```
tests/
├── conftest.py            # 工具注册表隔离夹具
├── test_config.py         # 配置默认值 / 覆盖 / 工作区校验 / ConfigError
├── test_llm.py            # 非流式请求 / 文本与工具调用解析 / 非法 JSON / 错误包装
├── test_tools.py          # 工具契约 / 网关兜底 / 截断 / requires_approval / count_words
├── test_workspace_tools.py # 文件工具 / 路径边界 / 搜索 / 编辑 / 失败结果
├── test_approval.py       # 确认请求 / 默认拒绝 / 确认器接口
├── test_agent.py          # 编排循环与确认流程(假 LLM / 假确认器)
├── test_startup.py        # 启动装配(工具注册 / 客户端 / 确认器注入)
└── test_cli.py            # 输入循环 / 终端确认器 / 错误恢复 / 配置错误 / 集成
```

契约场景清单:docs/02-workspace-agent/09-assembly-and-testing.md。

## Spec Maintenance

**SDD hard rules:**

1. **Invoke `/maestro:spec` before any edit to `specs/` files** — the methodology must be loaded before touching spec content.
2. **Spec-first ordering**: any feat/fix that affects a contract documented in `specs/` must (a) update the affected spec to the target state **before** implementing, (b) verify the implementation against the spec **after** coding (conformance check), and (c) list the affected spec files in the commit body.
