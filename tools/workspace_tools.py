"""工作区文件工具：Claude Code 风格只读工具与需要确认的写入工具。"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
import stat
from pathlib import Path
from typing import Callable

from tools.paths import WorkspacePathError, resolve_workspace_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

DEFAULT_READ_OFFSET = 1
DEFAULT_READ_LIMIT = 2000
DEFAULT_GREP_HEAD_LIMIT = 250
GLOB_MAX_RESULTS = 100

_GREP_TYPE_EXTENSIONS: dict[str, set[str]] = {
    "py": {".py", ".pyi", ".pyw", ".pyx"},
    "js": {".js", ".jsx", ".mjs", ".cjs"},
    "ts": {".ts", ".tsx", ".mts", ".cts"},
    "tsx": {".tsx"},
    "jsx": {".jsx"},
    "json": {".json", ".jsonc"},
    "md": {".md", ".markdown"},
    "txt": {".txt"},
    "yaml": {".yaml", ".yml"},
    "yml": {".yaml", ".yml"},
    "toml": {".toml"},
    "go": {".go"},
    "rs": {".rs"},
    "java": {".java"},
    "c": {".c", ".h"},
    "cpp": {".cpp", ".cc", ".cxx", ".hpp", ".hh", ".hxx", ".h"},
    "h": {".h", ".hpp", ".hh", ".hxx"},
    "hpp": {".hpp", ".hh", ".hxx"},
    "rb": {".rb"},
    "php": {".php"},
    "sh": {".sh"},
    "bash": {".bash"},
    "html": {".html", ".htm"},
    "css": {".css"},
    "scss": {".scss"},
    "xml": {".xml"},
    "sql": {".sql"},
}

GLOB_SPEC = ToolSpec(
    name="Glob",
    description=(
        "按 glob 模式递归查找工作区内的文件路径，结果按修改时间从新到旧排列，"
        "最多返回 100 条。需要按名称或路径模式查找文件时使用；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "要匹配的 glob 模式，支持 *、?、**、[...] 与 {a,b}",
            },
            "path": {
                "type": "string",
                "description": (
                    "搜索目录；绝对路径或工作区相对路径，默认为工作区根目录"
                ),
            },
        },
        "required": ["pattern"],
    },
)

GREP_SPEC = ToolSpec(
    name="Grep",
    description=(
        "使用正则表达式搜索工作区文件内容，支持按文件 glob / 类型过滤、"
        "输出匹配内容或文件列表/计数、上下文行与结果上限。"
        "需要查找文本出现在哪些文件或行中时使用；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "要搜索的正则表达式",
            },
            "path": {
                "type": "string",
                "description": (
                    "搜索的文件或目录；绝对路径或工作区相对路径，"
                    "默认为工作区根目录"
                ),
            },
            "glob": {
                "type": "string",
                "description": "按工作区相对路径匹配的 glob 过滤（如 *.py）",
            },
            "output_mode": {
                "type": "string",
                "enum": ["content", "files_with_matches", "count"],
                "description": (
                    "输出模式：content 显示匹配行，files_with_matches 只列文件，"
                    "count 显示每文件匹配数；默认 files_with_matches"
                ),
            },
            "-B": {
                "type": "integer",
                "description": "匹配行之前显示的上下文行数（仅 content 模式）",
            },
            "-A": {
                "type": "integer",
                "description": "匹配行之后显示的上下文行数（仅 content 模式）",
            },
            "-C": {
                "type": "integer",
                "description": "匹配行前后各显示的上下文行数（仅 content 模式）",
            },
            "context": {
                "type": "integer",
                "description": "匹配行前后各显示的上下文行数（仅 content 模式）",
            },
            "-n": {
                "type": "boolean",
                "description": "是否在 content 模式中显示行号，默认 true",
            },
            "-i": {
                "type": "boolean",
                "description": "是否忽略大小写，默认 false",
            },
            "-o": {
                "type": "boolean",
                "description": "是否只显示匹配到的非空文本，默认 false（仅 content 模式）",
            },
            "type": {
                "type": "string",
                "description": "按文件类型过滤（如 py、js、ts、md、json）",
            },
            "head_limit": {
                "type": "integer",
                "description": "最多返回的输出条目数，默认 250；0 表示不限制",
            },
            "offset": {
                "type": "integer",
                "description": "应用 head_limit 前跳过的条目数，默认 0",
            },
            "multiline": {
                "type": "boolean",
                "description": "是否允许正则跨行匹配，默认 false",
            },
        },
        "required": ["pattern"],
    },
)

READ_SPEC = ToolSpec(
    name="Read",
    description=(
        "读取工作区内某个文本文件的指定行范围，并按行号输出内容。"
        "修改已存在文件前需要先读取；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "工作区内的目标文件绝对路径",
            },
            "offset": {
                "type": "integer",
                "description": "起始行号（从 1 开始），默认 1",
            },
            "limit": {
                "type": "integer",
                "description": f"最多读取的行数，默认 {DEFAULT_READ_LIMIT}",
            },
        },
        "required": ["file_path"],
    },
)

WRITE_SPEC = ToolSpec(
    name="Write",
    description=(
        "在工作区内创建或覆盖文件。覆盖已存在文件前必须先通过 Read 读取；"
        "执行前会请求用户确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "工作区内的目标文件绝对路径",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整文本",
            },
        },
        "required": ["file_path", "content"],
    },
    requires_approval=True,
)

EDIT_SPEC = ToolSpec(
    name="Edit",
    description=(
        "在工作区内按精确原文替换文件中的文本。默认要求原文唯一匹配，"
        "replace_all=true 时替换全部匹配；执行前会请求用户确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "file_path": {
                "type": "string",
                "description": "工作区内的目标文件绝对路径",
            },
            "old_string": {
                "type": "string",
                "description": "要匹配的原文，必须是非空字符串",
            },
            "new_string": {
                "type": "string",
                "description": "替换后的文本，必须与 old_string 不同",
            },
            "replace_all": {
                "type": "boolean",
                "description": "是否替换全部匹配，默认 false",
            },
        },
        "required": ["file_path", "old_string", "new_string"],
    },
    requires_approval=True,
)


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _display_path(root: Path, target: Path) -> str:
    try:
        relative = target.relative_to(root)
    except ValueError:
        return str(target)
    return relative.as_posix() or "."


def _resolve_tool_path(
    root: Path,
    value: object,
    *,
    arg_name: str,
    require_absolute: bool,
) -> tuple[Path | None, ToolResult | None]:
    if not isinstance(value, str) or not value.strip():
        return None, ToolResult.failure(
            f"参数错误: {arg_name} 必须是非空字符串"
        )
    if require_absolute and not Path(value).is_absolute():
        return None, ToolResult.failure(
            f"参数错误: {arg_name} 必须是绝对路径"
        )
    try:
        resolved = resolve_workspace_path(
            root, value, require_absolute=require_absolute
        )
    except WorkspacePathError as exc:
        return None, ToolResult.failure(str(exc))
    return resolved, None


def _split_top_level(text: str, separator: str) -> list[str]:
    parts: list[str] = []
    buffer: list[str] = []
    depth = 0
    for char in text:
        if char == "{":
            depth += 1
        elif char == "}":
            depth = max(0, depth - 1)
        if char == separator and depth == 0:
            parts.append("".join(buffer))
            buffer = []
        else:
            buffer.append(char)
    parts.append("".join(buffer))
    return parts


def _expand_braces(pattern: str) -> list[str]:
    start = -1
    depth = 0
    for index, char in enumerate(pattern):
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}" and depth:
            depth -= 1
            if depth == 0:
                inner = pattern[start + 1 : index]
                options = _split_top_level(inner, ",")
                if len(options) == 1:
                    return [pattern]
                results: list[str] = []
                prefix = pattern[:start]
                suffix = pattern[index + 1 :]
                for option in options:
                    results.extend(
                        _expand_braces(prefix + option + suffix)
                    )
                return results
    return [pattern]


def _glob_to_regex(pattern: str) -> str:
    parts: list[str] = []
    index = 0
    length = len(pattern)
    while index < length:
        char = pattern[index]
        if char == "*":
            if index + 1 < length and pattern[index + 1] == "*":
                while index + 1 < length and pattern[index + 1] == "*":
                    index += 1
                if index + 1 < length and pattern[index + 1] == "/":
                    parts.append("(?:.*/)?")
                    index += 2
                    continue
                parts.append(".*")
                index += 1
                continue
            parts.append("[^/]*")
            index += 1
            continue
        if char == "?":
            parts.append("[^/]")
            index += 1
            continue
        if char == "[":
            end = index + 1
            if end < length and pattern[end] in {"!", "^"}:
                end += 1
            if end < length and pattern[end] == "]":
                end += 1
            while end < length and pattern[end] != "]":
                end += 1
            if end >= length:
                parts.append(r"\[")
            else:
                content = pattern[index + 1 : end]
                if content.startswith("!"):
                    content = "^" + content[1:]
                parts.append("[" + content.replace("\\", "\\\\") + "]")
                index = end
            index += 1
            continue
        parts.append(re.escape(char))
        index += 1
    return "^" + "".join(parts) + "$"


def _glob_matches(pattern: str, relative_path: str, name: str) -> bool:
    normalized_pattern = pattern.replace("\\", "/")
    if normalized_pattern.startswith("./"):
        normalized_pattern = normalized_pattern[2:]
    for expanded in _expand_braces(normalized_pattern):
        regex = _glob_to_regex(expanded)
        if "/" in expanded:
            if re.fullmatch(regex, relative_path):
                return True
        elif re.fullmatch(regex, name):
            return True
    return False


class FileSnapshotTracker:
    """记录当前进程中读取或写入过的文件内容哈希，供修改前检查。"""

    def __init__(self) -> None:
        self._hashes: dict[Path, str] = {}

    @staticmethod
    def _hash(data: bytes) -> str:
        return hashlib.sha256(data).hexdigest()

    def remember(self, path: Path, data: bytes) -> None:
        self._hashes[path.resolve()] = self._hash(data)

    def has(self, path: Path) -> bool:
        return path.resolve() in self._hashes

    def matches(self, path: Path, data: bytes) -> bool:
        recorded = self._hashes.get(path.resolve())
        return recorded is not None and recorded == self._hash(data)


def _atomic_write_text(target: Path, content: str) -> None:
    """同目录临时文件 + os.replace 原子写回，失败时清理临时文件。"""
    temp_path: Path | None = None
    fd = -1
    for _ in range(10):
        candidate = target.parent / f".{target.name}.{secrets.token_hex(8)}.tmp"
        try:
            fd = os.open(
                candidate, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666
            )
            temp_path = candidate
            break
        except FileExistsError:
            continue
    if temp_path is None:
        raise OSError("无法创建临时文件")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
        if target.exists():
            os.chmod(temp_path, stat.S_IMODE(target.stat().st_mode))
        os.replace(temp_path, target)
    except BaseException:
        try:
            temp_path.unlink()
        except OSError:
            pass
        raise


def glob(
    workspace_root: Path,
    pattern: str,
    path: str | None = None,
) -> ToolResult:
    """按 glob 模式递归查找工作区内的常规文件。"""
    root = Path(workspace_root).resolve()
    if not isinstance(pattern, str) or not pattern:
        return ToolResult.failure("参数错误: pattern 必须是非空字符串")
    if path is None:
        target = root
        path_label = "."
    else:
        target, error = _resolve_tool_path(
            root, path, arg_name="path", require_absolute=False
        )
        if error is not None:
            return error
        assert target is not None
        path_label = path

    if not target.exists():
        return ToolResult.failure(f"搜索失败: 路径不存在: {path_label}")
    if not target.is_dir():
        return ToolResult.failure(f"搜索失败: 不是目录: {path_label}")

    matches: list[tuple[float, str]] = []
    seen: set[str] = set()
    walk_error: OSError | None = None

    def on_error(error: OSError) -> None:
        nonlocal walk_error
        if walk_error is None:
            walk_error = error

    try:
        for dirpath, dirnames, filenames in os.walk(
            target, followlinks=False, onerror=on_error
        ):
            dirnames.sort()
            for filename in sorted(filenames):
                candidate = Path(dirpath) / filename
                try:
                    resolved = resolve_workspace_path(root, str(candidate))
                except WorkspacePathError:
                    continue
                try:
                    if not resolved.is_file():
                        continue
                    relative = candidate.relative_to(target).as_posix()
                    if not _glob_matches(pattern, relative, filename):
                        continue
                    mtime = resolved.stat().st_mtime
                except (OSError, ValueError):
                    continue
                absolute = resolved.as_posix()
                if absolute in seen:
                    continue
                seen.add(absolute)
                matches.append((mtime, absolute))
    except OSError as exc:
        return ToolResult.failure(f"搜索失败: {exc}")
    if walk_error is not None:
        return ToolResult.failure(f"搜索失败: {walk_error}")

    matches.sort(key=lambda item: (-item[0], item[1]))
    truncated = len(matches) > GLOB_MAX_RESULTS
    filenames = [absolute for _, absolute in matches[:GLOB_MAX_RESULTS]]
    return ToolResult.success(
        {"filenames": filenames, "truncated": truncated}
    )


def read(
    workspace_root: Path,
    file_path: str,
    offset: int = DEFAULT_READ_OFFSET,
    limit: int = DEFAULT_READ_LIMIT,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """按行范围读取工作区内的文本文件，并记录文件内容快照。"""
    root = Path(workspace_root).resolve()
    target, error = _resolve_tool_path(
        root, file_path, arg_name="file_path", require_absolute=True
    )
    if error is not None:
        return error
    assert target is not None

    if not _is_int(offset) or offset < 1:
        return ToolResult.failure("参数错误: offset 必须是正整数")
    if not _is_int(limit) or limit < 1:
        return ToolResult.failure("参数错误: limit 必须是正整数")

    if not target.exists():
        return ToolResult.failure(f"读取失败: 路径不存在: {file_path}")
    if not target.is_file():
        return ToolResult.failure(f"读取失败: 不是文件: {file_path}")

    try:
        raw = target.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult.failure("读取失败: 文件不是 UTF-8 文本")
    except OSError as exc:
        return ToolResult.failure(f"读取失败: {exc}")
    if text == "":
        return ToolResult.failure(f"读取失败: 文件为空: {file_path}")

    lines = text.splitlines()
    total_lines = len(lines)
    if offset > total_lines:
        return ToolResult.failure(
            f"读取失败: 起始行超出文件范围（共 {total_lines} 行）"
        )

    start_index = offset - 1
    end_index = min(total_lines, start_index + limit)
    selected = lines[start_index:end_index]
    end_line = offset + len(selected) - 1
    if tracker is not None:
        tracker.remember(target, raw)
    numbered = "\n".join(
        f"{line_number}\t{line}"
        for line_number, line in enumerate(selected, start=offset)
    )
    return ToolResult.success(
        {
            "file_path": str(target),
            "path": _display_path(root, target),
            "content": numbered,
            "start_line": offset,
            "end_line": end_line,
            "num_lines": len(selected),
            "total_lines": total_lines,
            "has_more": end_line < total_lines,
        }
    )


def _parse_nonnegative_int(
    value: object, name: str
) -> tuple[int | None, ToolResult | None]:
    if value is None:
        return None, None
    if not _is_int(value) or value < 0:
        return None, ToolResult.failure(
            f"参数错误: {name} 必须是非负整数"
        )
    return value, None


def _parse_bool_alias(
    value: object, name: str, default: bool
) -> tuple[bool | None, ToolResult | None]:
    if value is None:
        return default, None
    if not isinstance(value, bool):
        return None, ToolResult.failure(f"参数错误: {name} 必须是布尔值")
    return value, None


def _type_extensions(type_name: str) -> set[str] | None:
    return _GREP_TYPE_EXTENSIONS.get(type_name.lower())


def _format_grep_line(
    path: str,
    line_number: int,
    text: str,
    *,
    show_numbers: bool,
    context: bool,
) -> str:
    separator = "-" if context else ":"
    if show_numbers:
        return f"{path}{separator}{line_number}{separator}{text}"
    return f"{path}{separator}{text}"


def _collect_search_files(
    root: Path,
    target: Path,
    *,
    glob_pattern: str | None,
    type_extensions: set[str] | None,
) -> list[tuple[Path, str]]:
    candidates: list[Path]
    if target.is_file():
        candidates = [target]
    else:
        candidates = []
        for dirpath, dirnames, filenames in os.walk(
            target, followlinks=False
        ):
            dirnames[:] = sorted(
                name for name in dirnames if name != ".git"
            )
            for filename in sorted(filenames):
                candidate = Path(dirpath) / filename
                try:
                    resolved = resolve_workspace_path(
                        root, str(candidate)
                    )
                except WorkspacePathError:
                    continue
                if resolved.is_file():
                    candidates.append(resolved)
    results: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for resolved in candidates:
        absolute = resolved.as_posix()
        if absolute in seen:
            continue
        seen.add(absolute)
        relative = _display_path(root, resolved)
        if glob_pattern is not None and not _glob_matches(
            glob_pattern, relative, resolved.name
        ):
            continue
        if (
            type_extensions is not None
            and resolved.suffix.lower() not in type_extensions
        ):
            continue
        results.append((resolved, relative))
    results.sort(key=lambda item: item[0].as_posix())
    return results


def grep(
    workspace_root: Path,
    pattern: str,
    path: str | None = None,
    glob: str | None = None,
    output_mode: str = "files_with_matches",
    context: int | None = None,
    type: str | None = None,
    head_limit: int = DEFAULT_GREP_HEAD_LIMIT,
    offset: int = 0,
    multiline: bool = False,
    **options,
) -> ToolResult:
    """在工作区文件内按 Python 正则搜索内容。"""
    root = Path(workspace_root).resolve()
    if not isinstance(pattern, str) or not pattern:
        return ToolResult.failure("参数错误: pattern 必须是非空字符串")
    if not isinstance(output_mode, str) or output_mode not in {
        "content",
        "files_with_matches",
        "count",
    }:
        return ToolResult.failure(
            "参数错误: output_mode 必须是 content、files_with_matches 或 count"
        )
    if glob is not None and (not isinstance(glob, str) or not glob):
        return ToolResult.failure("参数错误: glob 必须是非空字符串")
    if type is not None and not isinstance(type, str):
        return ToolResult.failure("参数错误: type 必须是字符串")
    type_extensions: set[str] | None = None
    if type is not None:
        type_extensions = _type_extensions(type)
        if type_extensions is None:
            return ToolResult.failure(f"参数错误: 不支持的 type: {type}")

    before_context = options.pop("-B", None)
    if "before_context" in options:
        before_context = options.pop("before_context")
    after_context = options.pop("-A", None)
    if "after_context" in options:
        after_context = options.pop("after_context")
    minus_c = options.pop("-C", None)
    if "context_lines" in options:
        minus_c = options.pop("context_lines")
    show_numbers = options.pop("-n", True)
    if "show_line_numbers" in options:
        show_numbers = options.pop("show_line_numbers")
    ignore_case = options.pop("-i", False)
    if "ignore_case" in options:
        ignore_case = options.pop("ignore_case")
    only_matching = options.pop("-o", False)
    if "only_matching" in options:
        only_matching = options.pop("only_matching")
    if options:
        unknown = ", ".join(sorted(options))
        return ToolResult.failure(f"参数错误: 未知参数: {unknown}")

    before_context, error = _parse_nonnegative_int(
        before_context, "-B"
    )
    if error is not None:
        return error
    after_context, error = _parse_nonnegative_int(after_context, "-A")
    if error is not None:
        return error
    minus_c, error = _parse_nonnegative_int(minus_c, "-C")
    if error is not None:
        return error
    context, error = _parse_nonnegative_int(context, "context")
    if error is not None:
        return error
    show_numbers, error = _parse_bool_alias(show_numbers, "-n", True)
    if error is not None:
        return error
    ignore_case, error = _parse_bool_alias(ignore_case, "-i", False)
    if error is not None:
        return error
    only_matching, error = _parse_bool_alias(only_matching, "-o", False)
    if error is not None:
        return error
    if not isinstance(multiline, bool):
        return ToolResult.failure("参数错误: multiline 必须是布尔值")
    if not _is_int(head_limit) or head_limit < 0:
        return ToolResult.failure("参数错误: head_limit 必须是非负整数")
    if not _is_int(offset) or offset < 0:
        return ToolResult.failure("参数错误: offset 必须是非负整数")

    flags = 0
    if ignore_case:
        flags |= re.IGNORECASE
    if multiline:
        flags |= re.DOTALL
    try:
        compiled = re.compile(pattern, flags)
    except re.error as exc:
        return ToolResult.failure(f"参数错误: 无效的正则表达式: {exc}")

    if path is None:
        target = root
        path_label = "."
    else:
        target, error = _resolve_tool_path(
            root, path, arg_name="path", require_absolute=False
        )
        if error is not None:
            return error
        assert target is not None
        path_label = path

    if not target.exists():
        return ToolResult.failure(f"搜索失败: 路径不存在: {path_label}")
    if not (target.is_file() or target.is_dir()):
        return ToolResult.failure(
            f"搜索失败: 路径不是文件或目录: {path_label}"
        )

    base_context = context if context is not None else (minus_c or 0)
    before = before_context if before_context is not None else base_context
    after = after_context if after_context is not None else base_context

    files = _collect_search_files(
        root,
        target,
        glob_pattern=glob,
        type_extensions=type_extensions,
    )

    file_match_counts: list[tuple[str, int]] = []
    content_entries: list[tuple[str, str]] = []
    total_matches = 0

    for file_path, _relative in files:
        absolute = file_path.as_posix()
        try:
            text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        lines = text.splitlines()
        match_count = 0
        entry_texts: list[str] = []

        if multiline:
            matches = list(compiled.finditer(text))
            match_count = len(matches)
            if match_count == 0:
                continue
            if output_mode == "content":
                if only_matching:
                    only_entries: list[tuple[int, str]] = []
                    for match in matches:
                        value = match.group(0)
                        if not value:
                            continue
                        line_number = (
                            text.count("\n", 0, match.start()) + 1
                        )
                        for piece in value.splitlines():
                            if piece:
                                only_entries.append(
                                    (line_number, piece)
                                )
                    for line_number, value in only_entries:
                        entry_texts.append(
                            _format_grep_line(
                                absolute,
                                line_number,
                                value,
                                show_numbers=bool(show_numbers),
                                context=False,
                            )
                        )
                else:
                    matched_lines: set[int] = set()
                    for match in matches:
                        start_line = (
                            text.count("\n", 0, match.start()) + 1
                        )
                        end_position = max(
                            match.end() - 1, match.start()
                        )
                        end_line = (
                            text.count("\n", 0, end_position) + 1
                        )
                        if match.start() == match.end():
                            end_line = start_line
                        for line_number in range(
                            start_line,
                            min(end_line, len(lines)) + 1,
                        ):
                            matched_lines.add(line_number)
                    if matched_lines:
                        selected_lines: set[int] = set()
                        for line_number in matched_lines:
                            for candidate_line in range(
                                max(1, line_number - before),
                                min(len(lines), line_number + after) + 1,
                            ):
                                selected_lines.add(candidate_line)
                        for line_number in sorted(selected_lines):
                            is_match = line_number in matched_lines
                            entry_texts.append(
                                _format_grep_line(
                                    absolute,
                                    line_number,
                                    lines[line_number - 1],
                                    show_numbers=bool(show_numbers),
                                    context=not is_match,
                                )
                            )
        else:
            matched_lines = set()
            only_entries = []
            for line_number, line in enumerate(lines, start=1):
                matches = list(compiled.finditer(line))
                if not matches:
                    continue
                match_count += len(matches)
                if output_mode != "content":
                    continue
                if only_matching:
                    for match in matches:
                        value = match.group(0)
                        if value:
                            only_entries.append((line_number, value))
                else:
                    matched_lines.add(line_number)
            if match_count == 0:
                continue
            if output_mode == "content":
                if only_matching:
                    for line_number, value in only_entries:
                        entry_texts.append(
                            _format_grep_line(
                                absolute,
                                line_number,
                                value,
                                show_numbers=bool(show_numbers),
                                context=False,
                            )
                        )
                elif matched_lines:
                    selected_lines = set()
                    for line_number in matched_lines:
                        for candidate_line in range(
                            max(1, line_number - before),
                            min(len(lines), line_number + after) + 1,
                        ):
                            selected_lines.add(candidate_line)
                    for line_number in sorted(selected_lines):
                        is_match = line_number in matched_lines
                        entry_texts.append(
                            _format_grep_line(
                                absolute,
                                line_number,
                                lines[line_number - 1],
                                show_numbers=bool(show_numbers),
                                context=not is_match,
                            )
                        )

        if match_count == 0:
            continue
        total_matches += match_count
        file_match_counts.append((absolute, match_count))
        for entry in entry_texts:
            content_entries.append((absolute, entry))

    limit = None if head_limit == 0 else head_limit

    def _slice(items: list) -> tuple[list, bool]:
        start = offset
        if limit is None:
            selected = items[start:]
            truncated = False
        else:
            selected = items[start : start + limit]
            truncated = len(items) > start + limit
        return selected, truncated

    if output_mode == "files_with_matches":
        all_files = [item[0] for item in file_match_counts]
        selected_files, truncated = _slice(all_files)
        return ToolResult.success(
            {
                "mode": output_mode,
                "filenames": selected_files,
                "num_files": len(selected_files),
                "content": None,
                "num_lines": None,
                "num_matches": None,
                "truncated": truncated,
            }
        )

    if output_mode == "count":
        selected_counts, truncated = _slice(file_match_counts)
        filenames = [path for path, _ in selected_counts]
        content = "\n".join(
            f"{path}:{count}" for path, count in selected_counts
        )
        return ToolResult.success(
            {
                "mode": output_mode,
                "filenames": filenames,
                "num_files": len(filenames),
                "content": content,
                "num_lines": len(selected_counts),
                "num_matches": total_matches,
                "truncated": truncated,
            }
        )

    selected_entries, truncated = _slice(content_entries)
    filenames: list[str] = []
    for path, _entry in selected_entries:
        if path not in filenames:
            filenames.append(path)
    content = "\n".join(entry for _path, entry in selected_entries)
    return ToolResult.success(
        {
            "mode": output_mode,
            "filenames": filenames,
            "num_files": len(filenames),
            "content": content,
            "num_lines": len(selected_entries),
            "num_matches": total_matches,
            "truncated": truncated,
        }
    )


def write(
    workspace_root: Path,
    file_path: str,
    content: str,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """在工作区内创建或覆盖文件（执行前由核心取得确认）。"""
    root = Path(workspace_root).resolve()
    target, error = _resolve_tool_path(
        root, file_path, arg_name="file_path", require_absolute=True
    )
    if error is not None:
        return error
    assert target is not None
    if not isinstance(content, str):
        return ToolResult.failure("参数错误: content 必须是字符串")

    existed = target.exists()
    if existed and target.is_dir():
        return ToolResult.failure(f"写入失败: 不是文件: {file_path}")
    before_text: str | None = None
    display_path = _display_path(root, target)
    if existed:
        try:
            current = target.read_bytes()
        except OSError as exc:
            return ToolResult.failure(f"写入失败: {exc}")
        if tracker is None or not tracker.has(target):
            return ToolResult.failure(f"写入失败: 请先读取文件: {file_path}")
        if not tracker.matches(target, current):
            return ToolResult.failure(
                f"写入失败: 文件已被外部修改，请重新读取: {file_path}"
            )
        before_text = current.decode("utf-8", errors="replace")

    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        _atomic_write_text(target, content)
    except OSError as exc:
        return ToolResult.failure(f"写入失败: {exc}")
    if tracker is not None:
        tracker.remember(target, content.encode("utf-8"))
    metadata = {
        "diff": {
            "path": display_path,
            "before": before_text,
            "after": content,
        }
    }
    return ToolResult.success(
        {
            "file_path": str(target),
            "path": display_path,
            "type": "update" if existed else "create",
            "bytes": len(content.encode("utf-8")),
        },
        metadata=metadata,
    )


def edit(
    workspace_root: Path,
    file_path: str,
    old_string: str,
    new_string: str,
    replace_all: bool = False,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """按精确原文替换工作区内文件中的文本（执行前由核心取得确认）。"""
    root = Path(workspace_root).resolve()
    target, error = _resolve_tool_path(
        root, file_path, arg_name="file_path", require_absolute=True
    )
    if error is not None:
        return error
    assert target is not None
    if not isinstance(old_string, str) or not old_string:
        return ToolResult.failure("参数错误: old_string 必须是非空字符串")
    if not isinstance(new_string, str):
        return ToolResult.failure("参数错误: new_string 必须是字符串")
    if new_string == old_string:
        return ToolResult.failure(
            "参数错误: new_string 必须与 old_string 不同"
        )
    if not isinstance(replace_all, bool):
        return ToolResult.failure("参数错误: replace_all 必须是布尔值")

    if not target.exists():
        return ToolResult.failure(f"替换失败: 路径不存在: {file_path}")
    if not target.is_file():
        return ToolResult.failure(f"替换失败: 不是文件: {file_path}")

    try:
        raw = target.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult.failure("替换失败: 文件不是 UTF-8 文本")
    except OSError as exc:
        return ToolResult.failure(f"替换失败: {exc}")
    if tracker is None or not tracker.has(target):
        return ToolResult.failure(f"替换失败: 请先读取文件: {file_path}")
    if not tracker.matches(target, raw):
        return ToolResult.failure(
            f"替换失败: 文件已被外部修改，请重新读取: {file_path}"
        )

    occurrences = text.count(old_string)
    if occurrences == 0:
        return ToolResult.failure("替换失败: 未找到匹配的原文")
    if occurrences > 1 and not replace_all:
        return ToolResult.failure(
            "替换失败: 原文匹配到多处，请提供更精确的原文或设置 replace_all=true"
        )

    replaced = occurrences if replace_all else 1
    updated = (
        text.replace(old_string, new_string)
        if replace_all
        else text.replace(old_string, new_string, 1)
    )
    try:
        _atomic_write_text(target, updated)
    except OSError as exc:
        return ToolResult.failure(f"替换失败: {exc}")
    if tracker is not None:
        tracker.remember(target, updated.encode("utf-8"))
    display_path = _display_path(root, target)
    metadata = {
        "diff": {
            "path": display_path,
            "before": text,
            "after": updated,
        }
    }
    return ToolResult.success(
        {
            "file_path": str(target),
            "path": display_path,
            "replaced": replaced,
            "replace_all": replace_all,
        },
        metadata=metadata,
    )


def _bind_with_tracker(
    fn: Callable[..., ToolResult],
    workspace_root: Path,
    tracker: FileSnapshotTracker,
) -> Callable[..., ToolResult]:
    def bound(**arguments) -> ToolResult:
        return fn(workspace_root, tracker=tracker, **arguments)

    return bound


def workspace_tools(
    workspace_root: Path,
) -> list[tuple[ToolSpec, Callable[..., ToolResult]]]:
    """创建工作区文件工具：绑定固定根目录与共享读取状态，返回 (spec, fn) 列表。"""
    root = Path(workspace_root)
    tracker = FileSnapshotTracker()
    return [
        (GLOB_SPEC, lambda **arguments: glob(root, **arguments)),
        (GREP_SPEC, lambda **arguments: grep(root, **arguments)),
        (READ_SPEC, _bind_with_tracker(read, root, tracker)),
        (WRITE_SPEC, _bind_with_tracker(write, root, tracker)),
        (EDIT_SPEC, _bind_with_tracker(edit, root, tracker)),
    ]


def register_workspace_tools(workspace_root: Path) -> None:
    """在启动时按工作区根目录注册全部文件工具。"""
    for spec, fn in workspace_tools(workspace_root):
        register(spec, fn)
