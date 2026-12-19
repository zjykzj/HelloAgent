# Module:内置工具契约(helloagent 工具集)

> **Version:** v1.0 | **Last Updated:** 2026-12-19

## 1. 范围

本工程内置 Claude Code 风格的基础 coding 工具,位于 `tools/`:

| 工具 | read_only | 用途 |
|---|---|---|
| `Bash` | False | 执行 shell 命令 |
| `Read` | True | 读取文件(带行号) |
| `Write` | False | 创建或覆盖文件 |
| `Edit` | False | 按字符串替换修改文件 |
| `Glob` | True | 按模式查找文件 |
| `Grep` | True | 在文件中按正则搜索内容 |

通用约定:

- 路径参数相对**当前工作目录**解析;
- 所有失败(参数缺失、文件不存在、权限/IO/超时错误等)以 `ToolResult.failure(...)` 返回,不抛异常;
- 输出文本超过 `MAX_OUTPUT_CHARS`(常量,默认 12000 字符)时截断,并附加截断标记
  `...[已截断]`(成功结果中相应 `truncated` 字段为 True;Bash 对 stdout/stderr 分别截断);
- 工具函数不 import `helloagent/`,可独立测试。

## 2. Bash

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| command | str | 是 | 通过系统 shell 执行的命令 |
| timeout | number | 否 | 超时秒数,默认 30,超过 120 按 120 处理 |

行为:

- 在进程当前工作目录执行命令,捕获 stdout / stderr 与退出码;
- 超时 → 失败结果 `命令执行超时(...秒)`;
- 执行异常 → 失败结果 `命令执行失败: ...`;
- 成功执行(包括退出码非 0)返回 data:
  `{"exit_code": int, "stdout": str, "stderr": str, "truncated": bool}`。

## 3. Read

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| file_path | str | 是 | 文件路径 |
| offset | integer | 否 | 起始行号(1-based),默认 1,小于 1 按 1 处理 |
| limit | integer | 否 | 读取行数,默认 2000,取值范围 1～2000 |

行为:

- 文件不存在/不是文件/读取失败 → 失败结果;
- 以 UTF-8 读取(非法字节替换为替换符),在每行前加 `行号\t`;
- 返回 data: `{"file_path", "total_lines", "start_line", "end_line", "content", "truncated"}`。

## 4. Write

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| file_path | str | 是 | 目标文件路径 |
| content | str | 是 | 写入的完整文本 |

行为:

- 自动创建缺失的父目录;覆盖已有文件;
- IO 失败 → 失败结果;
- 返回 data: `{"file_path", "bytes_written"}`。

## 5. Edit

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| file_path | str | 是 | 目标文件路径 |
| old_string | str | 是 | 要替换的原文 |
| new_string | str | 是 | 替换后的文本 |
| replace_all | bool | 否 | 是否替换全部匹配,默认 False |

行为:

- 文件不存在/读取失败 → 失败结果;
- `old_string` 为空、`old_string == new_string` → 失败结果;
- 匹配数为 0 → 失败结果;匹配数大于 1 且 `replace_all=False` → 失败结果(提示需要更精确或使用 replace_all);
- 成功返回 data: `{"file_path", "replacements": int}`。

## 6. Glob

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| pattern | str | 是 | glob 模式(支持 `**`) |
| path | str | 否 | 搜索根目录,默认当前工作目录 |

行为:

- 只返回文件(不返回目录)的相对 POSIX 路径,按字典序排序;
- 最多返回 200 条,超出时 `truncated=True`;
- 返回 data: `{"matches": list[str], "truncated": bool}`。

## 7. Grep

参数:

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| pattern | str | 是 | 正则表达式 |
| path | str | 否 | 搜索根目录,默认当前工作目录 |
| glob | str | 否 | 文件名过滤 glob,默认 `**/*` |

行为:

- 正则非法 → 失败结果;
- 递归搜索匹配文件,跳过无法以 UTF-8 解码的文件与目录;
- 最多返回 100 条匹配,超出时 `truncated=True`;
- 每条匹配为 `{"file": str, "line": int, "text": str}`(text 为去首尾空白的该行内容,最多 200 字符);
- 返回 data: `{"matches": list[dict], "truncated": bool}`。
