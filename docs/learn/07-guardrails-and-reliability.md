# 07 护栏与可靠性

> **你将学到**:Agent 的典型失败模式,以及本工程用哪些机制兜住它们。
> **前置知识**:读完 [04 编排循环](04-agent-loop.md) 与 [06 工具与错误](06-tools-and-errors.md)。**预计阅读**:12 分钟。

## Agent 会怎样出错

Agent 把决策交给概率模型,又要在真实环境中执行动作(甚至修改文件、执行命令),因此失败模式比普通程序多。
按层次可以分成几类:

| 层次 | 失败模式 | 后果 |
|---|---|---|
| 模型 | 反复调用工具不结束 | 无限消耗 token / 时间 |
| 模型 | 输出非法 JSON 参数 | 工具调用解析失败 |
| 模型 | 请求不存在的工具或参数不全 | 执行失败 |
| 模型 | 不遵守系统提示词 | 回答越界或编造结果 |
| 模型 | 请求有副作用的操作 | 可能误改文件或执行危险命令 |
| 模型服务 | 瞬时网络错误 | 本次调用失败 |
| 模型服务 | 鉴权失败、限流、额度不足 | 调用持续失败 |
| 工具 | 业务失败(文件不存在、匹配多处) | 需要向模型/用户解释 |
| 工具 | 代码异常 / 依赖崩溃 | 可能中断整个请求 |
| 用户 | 生成过程中中断(Ctrl+C) | 本轮状态可能不完整 |
| 会话 | 历史中存在悬挂 `tool_call` | 后续模型调用报错 |
| 会话 | 历史无限增长 | 成本、延迟与上下文超限 |
| 输入 | 终端编码异常产生无法编码字符 | 请求序列化失败 |

## 本工程的防护措施

这些措施按"出错在哪一层就在哪一层兜底"来设计:

| 失败场景 | 防护措施 | 效果 |
|---|---|---|
| 模型陷入工具循环 | `MAX_TOOL_ROUNDS` 上限(默认 10) | 超限中止本次请求并报错 |
| 模型请求副作用工具 | 执行前权限确认,支持一次/总是/拒绝 | 用户可控;拒绝结果回传模型 |
| 模型输出非法 JSON 参数 | 解析失败降级为空参数 | 交给网关返回"参数错误" |
| 未知工具 / 参数错误 | 网关捕获并返回失败结果 | 错误消息回传给模型解释 |
| 工具内部异常 | 网关兜底捕获 | 转成失败结果,不崩溃 |
| 业务失败 | 工具返回失败结果 | 模型据此解释或换方案 |
| LLM 瞬时错误 | SDK 自动重试(`max_retries=2`) | 多数网络抖动自动恢复 |
| LLM 非瞬时错误 | 分类包装为 `LLMError`,回滚本轮历史 | 友好提示,可继续对话 |
| 用户中断 | `ChatAborted`,回滚本轮历史 | 不留下悬挂 `tool_call` |
| 历史出现半截状态 | 回滚本轮新增消息 | 历史始终保持完整可继续 |
| 输入无法 UTF-8 编码 | 输入边界校验并本地拒绝 | 不发起请求,提示重输 |
| 历史过长 | `/compact` 摘要压缩 | 减少上下文占用 |
| 思考过程干扰结构化输出 | 默认关闭思考模式 | 工具调用以结构化形式输出 |
| 模型不守规则 | 系统提示词约束 | 降低越界概率(不保证 100%) |

可以把它们理解成几道防线:

1. **提示词防线**:告诉模型该怎么做;
2. **权限防线**:有副作用的操作必须先经用户同意;
3. **协议与校验防线**:保证模型不按规则做时,程序仍能安全处理;
4. **循环界线**:限制轮数,防止失控;
5. **状态一致性防线**:失败或中断时回滚,保证可继续对话;
6. **可观测性**:流式事件与工具过程展示,便于定位是哪一层出了问题。

## 可观测性同样重要

可靠性不只是在出错时兜住,还包括"出事时能看见发生了什么"。
编排层通过事件把 `TextDelta`、`ToolStart`、`ToolEnd` 交给交互层;
每次工具调用记录工具名、参数、结果与耗时,CLI 默认展示简要过程,`--verbose` 展示完整细节。
排查时可以据此判断:

- 模型选错了工具,还是参数给错了?
- 工具本身失败了,还是结果没回传?
- 耗时花在模型调用还是工具执行?
- 是哪一层拒绝了操作(权限、参数校验还是业务规则)?

## 常见误区

- **"加了护栏就不会出错"**:护栏只保证系统不失控,不保证模型答对;
- **"错误都抛异常最省事"**:对话场景中,把工具错误作为结果交回模型通常体验更好;
- **"重试能解决所有失败"**:鉴权失败、参数错误、额度不足重试也没用,需要上抛并回滚;
- **"系统提示词写清楚了就够"**:提示词是软约束,硬约束(权限、护栏、校验)必须落在代码里。

## 在本工程中的对应

- 循环、回滚、权限、压缩的契约:[specs/modules/spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md)
- LLM 流式、重试、错误包装与配置:[specs/modules/spec_llm.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_llm.md)
- 网关兜底与只读元数据:[specs/interfaces/spec_tool_contract.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_tool_contract.md)
- 实现:[helloagent/agent.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/agent.py)、[helloagent/llm.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/llm.py)、[tools/registry.py](https://github.com/zjykzj/HelloAgent/blob/main/tools/registry.py)
- 故障与权限测试:[tests/test_agent.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_agent.py)、[tests/test_tools.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_tools.py)、[tests/test_llm.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_llm.py)

## 自测与练习

1. 模型反复请求工具却从不回答时,哪一层负责让请求停下来?
2. 为什么 LLM 调用失败或用户中断时要回滚历史,而不是只返回错误文本?
3. 哪些失败值得重试,哪些不值得?
4. **练习**:阅读 `tests/test_agent.py`,找出"权限拒绝""回滚""护栏"分别由哪个测试覆盖。

下一课:[08 动手:添加与破坏](08-build-and-break.md)
