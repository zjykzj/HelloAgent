"""工作区文件工具：只读工具与需要确认的写入工具。"""
from __future__ import annotations

import fnmatch
import hashlib
import os
import re
import secrets
import stat
from functools import partial
from pathlib import Path, PurePosixPath
from typing import Callable

from tools.paths import WorkspacePathError, resolve_workspace_path
from tools.registry import register
from tools.spec import ToolResult, ToolSpec

DEFAULT_READ_LINES = 200
MAX_READ_LINES = 500
DEFAULT_SEARCH_MATCHES = 50
MAX_SEARCH_MATCHES = 200
MAX_SEARCH_LINE_CHARS = 200

LIST_FILES_SPEC = ToolSpec(
    name="list_files",
    description=(
        "列出工作区内某个目录的内容，可按通配符过滤并可选递归子目录。"
        "需要查看工作区里有哪些文件或子目录时使用；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "工作区内的目录路径，默认为当前工作区根目录（.）",
            },
            "recursive": {
                "type": "boolean",
                "description": "是否递归列出子目录中的条目，默认 false",
            },
            "pattern": {
                "type": "string",
                "description": "可选 glob 通配符，按名称或相对工作区路径匹配条目",
            },
        },
        "required": [],
    },
)

READ_FILE_SPEC = ToolSpec(
    name="read_file",
    description=(
        "读取工作区内某个文件的指定行范围并返回行号信息。"
        "需要查看文件内容时使用；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "工作区内的文件路径",
            },
            "start_line": {
                "type": "integer",
                "description": "起始行号（从 1 开始），默认 1",
            },
            "max_lines": {
                "type": "integer",
                "description": (
                    f"最多读取的行数，默认 {DEFAULT_READ_LINES}，"
                    f"不超过 {MAX_READ_LINES}"
                ),
            },
        },
        "required": ["path"],
    },
)

SEARCH_TEXT_SPEC = ToolSpec(
    name="search_text",
    description=(
        "在工作区内的文件或目录中搜索文本，支持字面或正则匹配以及按路径通配符过滤。"
        "需要查找某个词或模式出现在哪里时使用；只读操作，无需确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "pattern": {
                "type": "string",
                "description": "要搜索的文字或正则表达式（regex=true 时）",
            },
            "path": {
                "type": "string",
                "description": "工作区内的文件或目录路径，默认为工作区根目录（.）",
            },
            "max_matches": {
                "type": "integer",
                "description": (
                    f"最多返回的匹配数量，默认 {DEFAULT_SEARCH_MATCHES}，"
                    f"不超过 {MAX_SEARCH_MATCHES}"
                ),
            },
            "regex": {
                "type": "boolean",
                "description": "是否按 Python 正则表达式匹配，默认 false（字面匹配）",
            },
            "path_pattern": {
                "type": "string",
                "description": "可选 glob 通配符，只搜索名称或相对路径匹配的文件",
            },
        },
        "required": ["pattern"],
    },
)

WRITE_FILE_SPEC = ToolSpec(
    name="write_file",
    description=(
        "在工作区内创建或覆盖文件。需要写入或整体更新文件内容时使用；"
        "执行前会请求用户确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "工作区内的目标文件路径",
            },
            "content": {
                "type": "string",
                "description": "要写入的完整文本",
            },
        },
        "required": ["path", "content"],
    },
    requires_approval=True,
)

EDIT_FILE_SPEC = ToolSpec(
    name="edit_file",
    description=(
        "在工作区内按精确原文替换文件中的文本。需要修改文件中的一小段内容时使用；"
        "原文必须唯一匹配；执行前会请求用户确认。"
    ),
    parameters={
        "type": "object",
        "properties": {
            "path": {
                "type": "string",
                "description": "工作区内的目标文件路径",
            },
            "old_text": {
                "type": "string",
                "description": "要匹配的原文，必须是非空字符串",
            },
            "new_text": {
                "type": "string",
                "description": "替换后的文本，可为空字符串",
            },
        },
        "required": ["path", "old_text", "new_text"],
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


def _matches_pattern(pattern: str, name: str, relative_path: str) -> bool:
    if fnmatch.fnmatchcase(name, pattern):
        return True
    try:
        return PurePosixPath(relative_path).match(pattern)
    except ValueError:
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


def list_files(
    workspace_root: Path,
    path: str = ".",
    recursive: bool = False,
    pattern: str | None = None,
) -> ToolResult:
    """列出工作区内某个目录的内容（可选递归与通配符过滤）。"""
    root = Path(workspace_root).resolve()
    if not isinstance(recursive, bool):
        return ToolResult.failure("参数错误: recursive 必须是布尔值")
    if pattern is not None and (
        not isinstance(pattern, str) or not pattern
    ):
        return ToolResult.failure("参数错误: pattern 必须是非空字符串")
    try:
        target = resolve_workspace_path(root, path)
    except WorkspacePathError as exc:
        return ToolResult.failure(str(exc))

    if not target.exists():
        return ToolResult.failure(f"列出失败: 路径不存在: {path}")
    if not target.is_dir():
        return ToolResult.failure(f"列出失败: 不是目录: {path}")

    items: list[dict] = []
    try:
        if recursive:
            candidates: list[Path] = []
            for dirpath, dirnames, filenames in os.walk(
                target, followlinks=False
            ):
                dirnames.sort()
                for name in sorted([*dirnames, *filenames]):
                    candidates.append(Path(dirpath) / name)
        else:
            candidates = sorted(
                target.iterdir(), key=lambda entry: entry.name
            )
        for candidate in candidates:
            try:
                resolved = resolve_workspace_path(root, str(candidate))
            except WorkspacePathError:
                continue
            relative = _display_path(root, resolved)
            if pattern is not None and not _matches_pattern(
                pattern, candidate.name, relative
            ):
                continue
            items.append(
                {
                    "name": candidate.name,
                    "path": relative,
                    "type": "directory" if resolved.is_dir() else "file",
                }
            )
        items.sort(key=lambda item: item["path"])
    except OSError as exc:
        return ToolResult.failure(f"列出失败: {exc}")
    return ToolResult.success({"entries": items})


def read_file(
    workspace_root: Path,
    path: str,
    start_line: int = 1,
    max_lines: int = DEFAULT_READ_LINES,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """按行范围读取工作区内的文件，并记录文件内容快照。"""
    root = Path(workspace_root).resolve()
    try:
        target = resolve_workspace_path(root, path)
    except WorkspacePathError as exc:
        return ToolResult.failure(str(exc))

    if not _is_int(start_line) or start_line < 1:
        return ToolResult.failure("参数错误: start_line 必须是正整数")
    if not _is_int(max_lines) or not 1 <= max_lines <= MAX_READ_LINES:
        return ToolResult.failure(
            f"参数错误: max_lines 必须是 1 到 {MAX_READ_LINES} 之间的整数"
        )

    if not target.exists():
        return ToolResult.failure(f"读取失败: 路径不存在: {path}")
    if not target.is_file():
        return ToolResult.failure(f"读取失败: 不是文件: {path}")

    try:
        raw = target.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult.failure("读取失败: 文件不是 UTF-8 文本")
    except OSError as exc:
        return ToolResult.failure(f"读取失败: {exc}")
    if tracker is not None:
        tracker.remember(target, raw)

    lines = text.splitlines()
    total_lines = len(lines)
    if total_lines == 0 and start_line == 1:
        return ToolResult.success(
            {
                "path": _display_path(root, target),
                "start_line": 1,
                "end_line": 0,
                "total_lines": 0,
                "has_more": False,
                "content": "",
                "lines": [],
            }
        )
    if start_line > total_lines:
        return ToolResult.failure(
            f"读取失败: 起始行超出文件范围（共 {total_lines} 行）"
        )

    start_index = start_line - 1
    end_index = min(total_lines, start_index + max_lines)
    selected = lines[start_index:end_index]
    return ToolResult.success(
        {
            "path": _display_path(root, target),
            "start_line": start_line,
            "end_line": end_index,
            "total_lines": total_lines,
            "has_more": end_index < total_lines,
            "content": "\n".join(selected),
            "lines": [
                {"line": start_line + offset, "text": line}
                for offset, line in enumerate(selected)
            ],
        }
    )


def search_text(
    workspace_root: Path,
    pattern: str,
    path: str = ".",
    max_matches: int = DEFAULT_SEARCH_MATCHES,
    regex: bool = False,
    path_pattern: str | None = None,
) -> ToolResult:
    """在工作区文件内按字面或正则搜索匹配行（支持路径通配符过滤）。"""
    root = Path(workspace_root).resolve()
    if not isinstance(pattern, str) or not pattern:
        return ToolResult.failure("参数错误: pattern 必须是非空字符串")
    if not _is_int(max_matches) or not 1 <= max_matches <= MAX_SEARCH_MATCHES:
        return ToolResult.failure(
            f"参数错误: max_matches 必须是 1 到 {MAX_SEARCH_MATCHES} 之间的整数"
        )
    if not isinstance(regex, bool):
        return ToolResult.failure("参数错误: regex 必须是布尔值")
    if path_pattern is not None and (
        not isinstance(path_pattern, str) or not path_pattern
    ):
        return ToolResult.failure("参数错误: path_pattern 必须是非空字符串")
    compiled = None
    if regex:
        try:
            compiled = re.compile(pattern)
        except re.error as exc:
            return ToolResult.failure(f"参数错误: 无效的正则表达式: {exc}")
    try:
        target = resolve_workspace_path(root, path)
    except WorkspacePathError as exc:
        return ToolResult.failure(str(exc))

    if not target.exists():
        return ToolResult.failure(f"搜索失败: 路径不存在: {path}")
    if target.is_file():
        files = [target]
    elif target.is_dir():
        files = []
        for dirpath, dirnames, filenames in os.walk(target, followlinks=False):
            dirnames.sort()
            for filename in sorted(filenames):
                candidate = Path(dirpath) / filename
                try:
                    resolved = resolve_workspace_path(root, str(candidate))
                except WorkspacePathError:
                    continue
                if resolved.is_file():
                    files.append(resolved)
        files.sort(key=lambda item: _display_path(root, item))
    else:
        return ToolResult.failure(f"搜索失败: 路径不是文件或目录: {path}")

    matches: list[dict] = []
    has_more = False
    for file_path in files:
        relative = _display_path(root, file_path)
        if path_pattern is not None and not _matches_pattern(
            path_pattern, file_path.name, relative
        ):
            continue
        try:
            text = file_path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, line in enumerate(text.splitlines(), start=1):
            matched = (
                compiled.search(line) is not None
                if compiled is not None
                else pattern in line
            )
            if matched:
                matches.append(
                    {
                        "path": relative,
                        "line": line_no,
                        "text": line[:MAX_SEARCH_LINE_CHARS],
                    }
                )
                if len(matches) >= max_matches:
                    has_more = True
                    break
        if has_more:
            break
    return ToolResult.success({"matches": matches, "has_more": has_more})


def write_file(
    workspace_root: Path,
    path: str,
    content: str,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """在工作区内创建或覆盖文件（执行前由核心取得确认）。"""
    root = Path(workspace_root).resolve()
    try:
        target = resolve_workspace_path(root, path)
    except WorkspacePathError as exc:
        return ToolResult.failure(str(exc))

    if not isinstance(content, str):
        return ToolResult.failure("参数错误: content 必须是字符串")
    if target.exists() and target.is_dir():
        return ToolResult.failure(f"写入失败: 不是文件: {path}")
    before_text: str | None = None
    display_path = _display_path(root, target)
    if target.exists():
        try:
            current = target.read_bytes()
        except OSError as exc:
            return ToolResult.failure(f"写入失败: {exc}")
        if tracker is None or not tracker.has(target):
            return ToolResult.failure(f"写入失败: 请先读取文件: {path}")
        if not tracker.matches(target, current):
            return ToolResult.failure(
                f"写入失败: 文件已被外部修改，请重新读取: {path}"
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
            "path": display_path,
            "bytes": len(content.encode("utf-8")),
        },
        metadata=metadata,
    )


def edit_file(
    workspace_root: Path,
    path: str,
    old_text: str,
    new_text: str,
    *,
    tracker: FileSnapshotTracker | None = None,
) -> ToolResult:
    """按精确原文替换工作区内文件中的文本（执行前由核心取得确认）。"""
    root = Path(workspace_root).resolve()
    try:
        target = resolve_workspace_path(root, path)
    except WorkspacePathError as exc:
        return ToolResult.failure(str(exc))

    if not isinstance(old_text, str) or not old_text:
        return ToolResult.failure("参数错误: old_text 必须是非空字符串")
    if not isinstance(new_text, str):
        return ToolResult.failure("参数错误: new_text 必须是字符串")
    if not target.exists():
        return ToolResult.failure(f"替换失败: 路径不存在: {path}")
    if not target.is_file():
        return ToolResult.failure(f"替换失败: 不是文件: {path}")

    try:
        raw = target.read_bytes()
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        return ToolResult.failure("替换失败: 文件不是 UTF-8 文本")
    except OSError as exc:
        return ToolResult.failure(f"替换失败: {exc}")
    if tracker is None or not tracker.has(target):
        return ToolResult.failure(f"替换失败: 请先读取文件: {path}")
    if not tracker.matches(target, raw):
        return ToolResult.failure(
            f"替换失败: 文件已被外部修改，请重新读取: {path}"
        )

    occurrences = text.count(old_text)
    if occurrences == 0:
        return ToolResult.failure("替换失败: 未找到匹配的原文")
    if occurrences > 1:
        return ToolResult.failure("替换失败: 原文匹配到多处，请提供更精确的原文")

    updated = text.replace(old_text, new_text, 1)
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
        {"path": display_path, "replaced": 1},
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


def workspace_tools(workspace_root: Path) -> list[tuple[ToolSpec, Callable[..., ToolResult]]]:
    """创建工作区文件工具：绑定固定根目录与共享读取状态，返回 (spec, fn) 列表。"""
    root = Path(workspace_root)
    tracker = FileSnapshotTracker()
    return [
        (LIST_FILES_SPEC, partial(list_files, root)),
        (READ_FILE_SPEC, _bind_with_tracker(read_file, root, tracker)),
        (SEARCH_TEXT_SPEC, partial(search_text, root)),
        (WRITE_FILE_SPEC, _bind_with_tracker(write_file, root, tracker)),
        (EDIT_FILE_SPEC, _bind_with_tracker(edit_file, root, tracker)),
    ]


def register_workspace_tools(workspace_root: Path) -> None:
    """在启动时按工作区根目录注册全部文件工具。"""
    for spec, fn in workspace_tools(workspace_root):
        register(spec, fn)
