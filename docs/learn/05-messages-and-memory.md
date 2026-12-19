# 05 消息与记忆

> **你将学到**:消息角色如何组织对话、会话历史如何支撑多轮,以及为什么出错要回滚历史。
> **前置知识**:读完 [04 编排循环](04-agent-loop.md)。**预计阅读**:12 分钟。

## LLM 本身没有记忆

每次调用大语言模型都是独立的:模型不会记住上一次请求说过什么。
所谓"多轮对话",本质是**每次都把完整的历史消息重新发一遍**。

所以 Agent 的"记忆"就是一份消息列表:

- 第 1 轮:发 `[system, user1]` → 得到回答,追加进列表;
- 第 2 轮:发 `[system, user1, assistant1, user2]` → 模型才能理解"把里面的 old 改成 new"指的是什么。

## 四种消息角色

| 角色 | 谁写的 | 内容 | 作用 |
|---|---|---|---|
| `system` | 开发者 | 角色设定、环境信息、行为规则 | 放在首位,约束模型行为 |
| `user` | 用户 | 用户输入 | 当前要处理的问题 |
| `assistant` | 模型 | 文本,或 `tool_calls` 请求 | 模型的回复或行动请求 |
| `tool` | 程序 | 工具执行结果 + `tool_call_id` | 把观察结果交回模型 |

关键在于 `assistant` 的 `tool_calls` 消息和 `tool` 消息必须**成对出现**:
工具请求带一个 `id`,工具结果用 `tool_call_id` 指向它。模型靠这个配对知道"这个结果是哪次调用的返回"。

一次工具调用后的消息列表大致如下(概念示意):

```json
[
  {"role": "system", "content": "你是 HelloAgent,一个运行在命令行里的编程助手..."},
  {"role": "user", "content": "看一下 notes.txt"},
  {"role": "assistant", "tool_calls": [
    {"id": "call_1", "type": "function",
     "function": {"name": "Read", "arguments": "{\"file_path\": \"notes.txt\"}"}}
  ]},
  {"role": "tool", "tool_call_id": "call_1", "content": "{\"file_path\": \"notes.txt\", \"content\": \"1\\thello\"}"},
  {"role": "assistant", "content": "notes.txt 的内容是 hello。"}
]
```

## 系统提示词与历史长度

**系统提示词**决定模型的角色和边界:它是命令行编程助手、工作目录在哪里、如何选择工具、如何对待权限。
本工程还会把当前工作目录的 `CLAUDE.md` 作为项目约定注入系统提示词。
它和循环规则分工不同:提示词影响模型"愿不愿意这么做",循环与网关保证"即使它不这么做,系统也不会坏"。

**上下文窗口**是单次调用能接收的最大 token 数。历史里的每条消息、工具 Schema 都会占用窗口。
历史不是免费增长的:

- 越长,单次请求成本越高、响应越慢;
- 超过窗口会直接报错;
- 但随意删除历史又会让模型丢失上下文。

本工程把历史保存在内存中,并持久化为 JSONL 会话文件;`/compact` 可以让模型把旧历史压缩成摘要。
`/clear` 会把历史恢复到只有系统提示词的状态,相当于开启一段新对话。

## 悬挂的 tool_call 与回滚

假如历史里有这样一条 `assistant` 消息:

```json
{"role": "assistant", "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "Read", ...}}]}
```

却没有对应的 `tool_call_id: "call_1"` 的 `tool` 消息,下一次调用模型时 API 会拒绝这个历史。
这种状态叫**悬挂的 tool_call**。

什么时候会出现?比如模型请求了工具,但随后一次 LLM 调用失败、或者用户中断,
历史里可能留下半截记录。所以本工程在 LLM 调用失败或用户中断时**回滚本轮新增的全部消息**,
让历史始终停留在"完整、可继续对话"的状态。

## 在本工程中的对应

- 历史、回滚、压缩、`reset` 的契约:[specs/modules/spec_agent_loop.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/modules/spec_agent_loop.md) §3～§6
- 对外接口:`history()` / `reset()` / `compact()`:[specs/interfaces/spec_agent_facade.md](https://github.com/zjykzj/HelloAgent/blob/main/specs/interfaces/spec_agent_facade.md)
- 实现:[helloagent/agent.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/agent.py)、[helloagent/session.py](https://github.com/zjykzj/HelloAgent/blob/main/helloagent/session.py)
- 相关测试:[tests/test_agent.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_agent.py)、[tests/test_session.py](https://github.com/zjykzj/HelloAgent/blob/main/tests/test_session.py)
- 对话中执行 `/status`、`/compact`、`/clear` 观察历史与上下文变化。

## 自测与练习

1. 为什么说"LLM 本身没有记忆"?多轮对话靠什么实现?
2. `assistant` 的 `tool_calls` 和 `tool` 消息通过什么字段配对?
3. 什么是悬挂的 tool_call?什么情况下会产生,如何避免?
4. **思考题**:如果历史无限增长,会带来哪三类问题?`/compact` 如何缓解?

下一课:[06 工具与错误](06-tools-and-errors.md)
