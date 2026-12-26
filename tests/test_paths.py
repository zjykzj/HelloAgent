"""工作区路径解析与边界校验单测。"""
from pathlib import Path

import pytest

from tools.paths import (
    WorkspacePathError,
    is_within_workspace,
    resolve_workspace_path,
)


def test_relative_path_resolves_inside_workspace(tmp_path):
    (tmp_path / "sub").mkdir()
    resolved = resolve_workspace_path(tmp_path, "sub/file.txt")
    assert resolved == (tmp_path / "sub" / "file.txt").resolve()


def test_dot_segments_normalized(tmp_path):
    (tmp_path / "sub").mkdir()
    resolved = resolve_workspace_path(tmp_path, "sub/../sub")
    assert resolved == (tmp_path / "sub").resolve()


def test_root_itself_allowed(tmp_path):
    assert resolve_workspace_path(tmp_path, ".") == tmp_path.resolve()


def test_absolute_path_inside_allowed(tmp_path):
    inside = tmp_path / "a.txt"
    inside.write_text("x", encoding="utf-8")
    assert resolve_workspace_path(tmp_path, str(inside)) == inside.resolve()


def test_relative_escape_rejected(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (tmp_path / "outside.txt").write_text("x", encoding="utf-8")
    with pytest.raises(WorkspacePathError, match="路径超出工作区"):
        resolve_workspace_path(root, "../outside.txt")


def test_absolute_outside_rejected(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("x", encoding="utf-8")
    with pytest.raises(WorkspacePathError, match="路径超出工作区"):
        resolve_workspace_path(root, str(outside))


def test_sibling_with_same_prefix_rejected(tmp_path):
    root = tmp_path / "work"
    sibling = tmp_path / "work-other"
    root.mkdir()
    sibling.mkdir()
    (sibling / "x.txt").write_text("x", encoding="utf-8")
    with pytest.raises(WorkspacePathError, match="路径超出工作区"):
        resolve_workspace_path(root, str(sibling / "x.txt"))


def test_symlink_escape_rejected(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = root / "escape.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlink creation is not supported")
    with pytest.raises(WorkspacePathError, match="路径超出工作区"):
        resolve_workspace_path(root, "escape.txt")


def test_symlink_inside_workspace_allowed(tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("x", encoding="utf-8")
    link = tmp_path / "link.txt"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("symlink creation is not supported")
    assert resolve_workspace_path(tmp_path, "link.txt") == target.resolve()


@pytest.mark.parametrize("value", ["", "   ", 123, None])
def test_invalid_path_type_or_empty_is_parameter_error(tmp_path, value):
    with pytest.raises(WorkspacePathError, match="参数错误"):
        resolve_workspace_path(tmp_path, value)


def test_is_within_workspace_helper(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (tmp_path / "outside").write_text("x", encoding="utf-8")
    assert is_within_workspace(root, root / "a" / "b")
    assert not is_within_workspace(root, tmp_path / "outside")
