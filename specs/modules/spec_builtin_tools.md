# Module Spec: 内置工具契约（v1.0 工具集）

> **Version:** v2.0 | **Last Updated:** 2026-12-26

## 1. 范围

v1.0 的内置工具位于 `tools/`，只有一个程序内的纯计算工具：

| 工具 | 用途 |
|---|---|
| `count_words` | 统计给定文本中的单词数量 |

通用约定：

- 工具函数不读写文件、不访问网络、不启动进程；
- 所有失败（参数缺失、类型不符等）以 `ToolResult.failure(...)` 返回，不抛异常；
- 工具结果过长时由工具网关按 `specs/interfaces/spec_tool_contract.md` 统一截断并标记；
- 工具函数不 import `helloagent/`，可独立调用与测试；
- `count_words` 在 `tools/__init__.py` 中显式 import，导入即注册。

## 2. count_words

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| text | str | 是 | 待统计的文本 |

行为：

- 按空白分词统计单词数量，等价于 `len(text.split())`；
- 成功返回 `data={"count": int}`、`truncated=False`；
- 空字符串或仅空白文本返回 `count=0`；
- 参数缺失由网关返回参数错误；`text` 不是字符串时由工具实现返回失败结果，
  `error` 以 `"参数错误:"` 开头；
- 结果确定、无副作用，适合确定性测试。
