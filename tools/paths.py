"""工作区路径解析与边界校验（纯工具层，不依赖 helloagent）。"""
from __future__ import annotations

from pathlib import Path


class WorkspacePathError(ValueError):
    """路径参数非法、无法解析或超出工作区。"""


def resolve_workspace_path(
    workspace_root: Path,
    requested_path: object,
    *,
    require_absolute: bool = False,
) -> Path:
    """解析路径并确保最终真实路径位于工作区根目录内。"""
    if not isinstance(requested_path, str) or not requested_path.strip():
        raise WorkspacePathError("参数错误: path 必须是非空字符串")

    root = Path(workspace_root).resolve()
    candidate = Path(requested_path)
    if require_absolute and not candidate.is_absolute():
        raise WorkspacePathError("参数错误: file_path 必须是绝对路径")
    if not candidate.is_absolute():
        candidate = root / candidate

    try:
        target = candidate.resolve(strict=False)
    except (OSError, RuntimeError, ValueError) as exc:
        raise WorkspacePathError(f"路径解析失败: {exc}") from exc

    if target != root and root not in target.parents:
        raise WorkspacePathError(f"路径超出工作区: {requested_path}")
    return target


def is_within_workspace(workspace_root: Path, candidate: Path) -> bool:
    """判断候选路径解析后是否位于工作区根目录内。"""
    root = Path(workspace_root).resolve()
    try:
        target = Path(candidate).resolve(strict=False)
    except (OSError, RuntimeError, ValueError):
        return False
    return target == root or root in target.parents
