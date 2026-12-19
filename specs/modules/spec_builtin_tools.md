# Module Spec: 内置工具契约（v1.0 工具集）

> **Version:** v1.0 | **Last Updated:** 2026-12-19

## 1. 范围

v1.0 的内置工具位于 `tools/`，全部为只读工具：

| 工具 | 用途 |
|---|---|
| `Read` | 读取文件内容（带行号） |
| `Glob` | 按模式查找文件 |
| `Grep` | 在文件中按正则表达式搜索内容 |

通用约定：

- 路径参数相对**当前工作目录**解析，支持 `~` 展开；
- 所有失败（参数缺失、文件不存在、IO 错误、正则非法等）以 `ToolResult.failure(...)` 返回，不抛异常；
- 文本输出超过 `MAX_OUTPUT_CHARS`（默认 12000 字符）时截断，并附加截断标记
  `...[已截断]`，同时在结果中返回 `truncated=True`；
- 工具函数不 import `helloagent/`，可独立调用与测试；
- 三个工具在 `tools/__init__.py` 中显式 import，导入即注册。

## 2. Read

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| file_path | str | 是 | 文件路径 |
| offset | integer | 否 | 起始行号（从 1 开始），默认 1；小于 1 按 1 处理 |
| limit | integer | 否 | 读取行数，默认 2000，取值范围 1～2000 |

行为：

- 文件不存在 / 不是文件 / 读取失败 → 失败结果；
- 以 UTF-8 读取（非法字节替换为替换符），在每行前加 `行号\t`；
- 返回 data：`{"file_path", "total_lines", "start_line", "end_line", "content", "truncated"}`；
- `content` 过长时按通用截断规则处理，`truncated` 为对应布尔值。

## 3. Glob

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| pattern | str | 是 | glob 模式（支持 `**`） |
| path | str | 否 | 搜索根目录，默认当前工作目录 |

行为：

- 路径不存在 / 不是目录 / 模式非法 → 失败结果；
- 只返回文件（不返回目录）的相对 POSIX 路径，按字典序排序；
- 最多返回 200 条，超出时 `truncated=True`；
- 返回 data：`{"matches": list[str], "truncated": bool}`。

## 4. Grep

参数：

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| pattern | str | 是 | 正则表达式 |
| path | str | 否 | 搜索根目录，默认当前工作目录 |
| glob | str | 否 | 文件名过滤 glob，默认 `**/*` |

行为：

- 正则非法 → 失败结果；
- 路径不存在 / 不是目录 / glob 非法 → 失败结果；
- 递归搜索匹配文件，跳过无法以 UTF-8 解码的文件与读取失败的文件；
- 最多返回 100 条匹配，超出时 `truncated=True`；
- 每条匹配为 `{"file": str, "line": int, "text": str}`；
  `file` 为相对搜索根目录的 POSIX 路径，`line` 从 1 开始，
  `text` 为去掉首尾空白后的该行内容（最多 200 字符）；
- 返回 data：`{"matches": list[dict], "truncated": bool}`。
