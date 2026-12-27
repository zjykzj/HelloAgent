"""工作区文件工具单测：路径边界、读写语义、搜索与失败结果。"""
from pathlib import Path

import pytest

from tools.paths import WorkspacePathError, resolve_workspace_path
from tools.registry import call, requires_approval, schemas
from tools.workspace_tools import (
    MAX_READ_LINES,
    MAX_SEARCH_MATCHES,
    FileSnapshotTracker,
    edit_file,
    list_files,
    read_file,
    register_workspace_tools,
    search_text,
    write_file,
)


@pytest.fixture
def workspace(tmp_path):
    register_workspace_tools(tmp_path)
    return tmp_path


def _tracked_read(workspace, path):
    tracker = FileSnapshotTracker()
    result = read_file(workspace, path, tracker=tracker)
    assert result.ok
    return tracker


def _outside_file(tmp_path):
    outside = tmp_path.parent / "outside-secret.txt"
    outside.write_text("secret", encoding="utf-8")
    return outside


class TestToolMetadata:
    def test_file_tools_registered_with_approval_flags(self, workspace):
        names = {schema["function"]["name"] for schema in schemas()}
        assert {
            "count_words",
            "list_files",
            "read_file",
            "search_text",
            "write_file",
            "edit_file",
        } <= names
        assert requires_approval("list_files") is False
        assert requires_approval("read_file") is False
        assert requires_approval("search_text") is False
        assert requires_approval("write_file") is True
        assert requires_approval("edit_file") is True
        assert requires_approval("count_words") is False
        for schema in schemas():
            assert "requires_approval" not in schema["function"]


class TestPathBoundary:
    def test_relative_escape_rejected(self, tmp_path):
        root = tmp_path / "ws"
        root.mkdir()
        _outside_file(root)
        result = read_file(root, "../outside-secret.txt")
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_absolute_outside_rejected(self, tmp_path):
        root = tmp_path / "ws"
        root.mkdir()
        outside = _outside_file(root)
        result = read_file(root, str(outside))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_sibling_with_same_prefix_rejected(self, tmp_path):
        root = tmp_path / "work"
        sibling = tmp_path / "work-other"
        root.mkdir()
        sibling.mkdir()
        (sibling / "x.txt").write_text("x", encoding="utf-8")
        result = read_file(root, str(sibling / "x.txt"))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_symlink_escape_rejected(self, tmp_path):
        root = tmp_path / "ws"
        root.mkdir()
        outside = _outside_file(root)
        link = root / "escape.txt"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation is not supported")
        result = read_file(root, "escape.txt")
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_absolute_inside_allowed(self, tmp_path):
        (tmp_path / "inside.txt").write_text("ok", encoding="utf-8")
        result = read_file(tmp_path, str(tmp_path / "inside.txt"))
        assert result.ok
        assert result.data["content"] == "ok"

    def test_empty_or_non_string_path_is_parameter_error(self, tmp_path):
        with pytest.raises(WorkspacePathError, match="参数错误"):
            resolve_workspace_path(tmp_path, "")
        with pytest.raises(WorkspacePathError, match="参数错误"):
            resolve_workspace_path(tmp_path, 123)  # type: ignore[arg-type]

    def test_resolve_returns_canonical_path_inside_root(self, tmp_path):
        (tmp_path / "sub").mkdir()
        resolved = resolve_workspace_path(tmp_path, "sub/../sub")
        assert resolved == (tmp_path / "sub").resolve()


class TestListFiles:
    def test_lists_entries_sorted_with_types(self, workspace):
        (workspace / "notes").mkdir()
        (workspace / "b.txt").write_text("b", encoding="utf-8")
        (workspace / "a.txt").write_text("a", encoding="utf-8")

        result = call("list_files", {})

        assert result.ok
        assert result.data == {
            "entries": [
                {"name": "a.txt", "path": "a.txt", "type": "file"},
                {"name": "b.txt", "path": "b.txt", "type": "file"},
                {"name": "notes", "path": "notes", "type": "directory"},
            ]
        }

    def test_list_subdirectory(self, workspace):
        (workspace / "notes").mkdir()
        (workspace / "notes" / "todo.md").write_text("x", encoding="utf-8")
        result = list_files(workspace, "notes")
        assert result.ok
        assert result.data["entries"] == [
            {"name": "todo.md", "path": "notes/todo.md", "type": "file"}
        ]

    def test_recursive_and_pattern_filtering(self, workspace):
        (workspace / "a.txt").write_text("a", encoding="utf-8")
        (workspace / "sub").mkdir()
        (workspace / "sub" / "b.py").write_text("b", encoding="utf-8")
        (workspace / "sub" / "nested").mkdir()
        (workspace / "sub" / "nested" / "c.py").write_text(
            "c", encoding="utf-8"
        )

        recursive = list_files(workspace, recursive=True)
        assert recursive.ok
        assert [entry["path"] for entry in recursive.data["entries"]] == [
            "a.txt",
            "sub",
            "sub/b.py",
            "sub/nested",
            "sub/nested/c.py",
        ]

        filtered = list_files(workspace, recursive=True, pattern="*.py")
        assert [entry["path"] for entry in filtered.data["entries"]] == [
            "sub/b.py",
            "sub/nested/c.py",
        ]

        nested = list_files(workspace, recursive=True, pattern="sub/*.py")
        assert [entry["path"] for entry in nested.data["entries"]] == [
            "sub/b.py"
        ]

    def test_invalid_recursive_or_pattern(self, workspace):
        assert list_files(workspace, recursive="yes").error.startswith(
            "参数错误:"
        )
        assert list_files(workspace, pattern="").error.startswith("参数错误:")
        assert list_files(workspace, pattern=123).error.startswith("参数错误:")

    def test_missing_or_non_directory_failure(self, workspace):
        missing = list_files(workspace, "missing")
        assert not missing.ok and missing.error.startswith("列出失败: 路径不存在:")
        (workspace / "a.txt").write_text("a", encoding="utf-8")
        not_dir = list_files(workspace, "a.txt")
        assert not not_dir.ok and not_dir.error.startswith("列出失败: 不是目录:")

    def test_outside_path_rejected(self, workspace, tmp_path):
        outside = tmp_path.parent
        result = list_files(workspace, str(outside))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_non_string_path_via_gateway(self, workspace):
        result = call("list_files", {"path": 123})
        assert not result.ok
        assert result.error.startswith("参数错误:")


class TestReadFile:
    def test_reads_line_range_with_has_more(self, workspace):
        (workspace / "doc.txt").write_text(
            "one\ntwo\nthree\nfour\nfive\n", encoding="utf-8"
        )
        result = call(
            "read_file",
            {"path": "doc.txt", "start_line": 2, "max_lines": 2},
        )
        assert result.ok
        assert result.data == {
            "path": "doc.txt",
            "start_line": 2,
            "end_line": 3,
            "total_lines": 5,
            "has_more": True,
            "content": "two\nthree",
            "lines": [
                {"line": 2, "text": "two"},
                {"line": 3, "text": "three"},
            ],
        }

    def test_reads_to_end(self, workspace):
        (workspace / "doc.txt").write_text("a\nb\n", encoding="utf-8")
        result = read_file(workspace, "doc.txt", start_line=1, max_lines=10)
        assert result.ok
        assert result.data["content"] == "a\nb"
        assert result.data["has_more"] is False
        assert result.data["end_line"] == 2

    def test_empty_file(self, workspace):
        (workspace / "empty.txt").write_text("", encoding="utf-8")
        result = read_file(workspace, "empty.txt")
        assert result.ok
        assert result.data["content"] == ""
        assert result.data["total_lines"] == 0
        assert result.data["end_line"] == 0
        assert result.data["has_more"] is False
        assert result.data["lines"] == []
        assert not read_file(workspace, "empty.txt", start_line=2).ok

    def test_start_line_out_of_range(self, workspace):
        (workspace / "doc.txt").write_text("a\nb\n", encoding="utf-8")
        result = read_file(workspace, "doc.txt", start_line=3)
        assert not result.ok
        assert "起始行超出文件范围" in result.error

    @pytest.mark.parametrize(
        ("kwargs", "needle"),
        [
            ({"start_line": 0}, "start_line"),
            ({"start_line": True}, "start_line"),
            ({"max_lines": 0}, "max_lines"),
            ({"max_lines": MAX_READ_LINES + 1}, "max_lines"),
            ({"max_lines": "10"}, "max_lines"),
        ],
    )
    def test_invalid_range_parameters(self, workspace, kwargs, needle):
        (workspace / "doc.txt").write_text("a", encoding="utf-8")
        result = read_file(workspace, "doc.txt", **kwargs)
        assert not result.ok
        assert result.error.startswith("参数错误:")
        assert needle in result.error

    def test_non_file_and_missing(self, workspace):
        (workspace / "sub").mkdir()
        assert not read_file(workspace, "sub").ok
        assert read_file(workspace, "sub").error.startswith("读取失败: 不是文件:")
        result = read_file(workspace, "missing.txt")
        assert result.error.startswith("读取失败: 路径不存在:")

    def test_non_utf8_file_failure(self, workspace):
        (workspace / "bin.dat").write_bytes(b"\xff\xfe\x00")
        result = read_file(workspace, "bin.dat")
        assert not result.ok
        assert result.error == "读取失败: 文件不是 UTF-8 文本"


class TestSearchText:
    def test_recursive_literal_search_sorted(self, workspace):
        (workspace / "b.txt").write_text("needle one\nplain\n", encoding="utf-8")
        (workspace / "sub").mkdir()
        (workspace / "sub" / "a.txt").write_text(
            "plain\nneedle two\n", encoding="utf-8"
        )

        result = call("search_text", {"pattern": "needle"})

        assert result.ok
        assert result.data["matches"] == [
            {"path": "b.txt", "line": 1, "text": "needle one"},
            {"path": "sub/a.txt", "line": 2, "text": "needle two"},
        ]
        assert result.data["has_more"] is False

    def test_literal_not_regex(self, workspace):
        (workspace / "a.txt").write_text("axb\na.b\n", encoding="utf-8")
        result = search_text(workspace, "a.b")
        assert [m["line"] for m in result.data["matches"]] == [2]

    def test_max_matches_sets_has_more(self, workspace):
        (workspace / "a.txt").write_text(
            "match\nmatch\nmatch\n", encoding="utf-8"
        )
        result = search_text(workspace, "match", max_matches=2)
        assert len(result.data["matches"]) == 2
        assert result.data["has_more"] is True

    def test_search_single_file_and_truncate_line(self, workspace):
        long_line = "x" * 300 + "needle"
        (workspace / "a.txt").write_text(long_line, encoding="utf-8")
        result = search_text(workspace, "needle", path="a.txt")
        assert result.ok
        assert len(result.data["matches"][0]["text"]) == 200

    def test_invalid_parameters(self, workspace):
        assert search_text(workspace, "").error.startswith("参数错误:")
        assert search_text(workspace, "x", max_matches=0).error.startswith(
            "参数错误:"
        )
        assert search_text(
            workspace, "x", max_matches=MAX_SEARCH_MATCHES + 1
        ).error.startswith("参数错误:")

    def test_regex_search_and_path_pattern(self, workspace):
        (workspace / "a.py").write_text("foo123\n", encoding="utf-8")
        (workspace / "a.txt").write_text("foo999\n", encoding="utf-8")
        (workspace / "sub").mkdir()
        (workspace / "sub" / "b.py").write_text("no match\n", encoding="utf-8")

        result = search_text(
            workspace, r"foo\d+", regex=True, path_pattern="*.py"
        )

        assert result.ok
        assert result.data["matches"] == [
            {"path": "a.py", "line": 1, "text": "foo123"}
        ]

    def test_invalid_regex_or_flags(self, workspace):
        (workspace / "a.txt").write_text("x", encoding="utf-8")
        invalid = search_text(workspace, "[", regex=True)
        assert not invalid.ok
        assert invalid.error.startswith("参数错误: 无效的正则表达式:")
        assert search_text(workspace, "x", regex="yes").error.startswith(
            "参数错误:"
        )
        assert search_text(workspace, "x", path_pattern="").error.startswith(
            "参数错误:"
        )

    def test_missing_and_non_file_or_dir(self, workspace):
        assert search_text(workspace, "x", path="missing").error.startswith(
            "搜索失败: 路径不存在:"
        )
        (workspace / "empty_dir").mkdir()
        empty = search_text(workspace, "x", path="empty_dir")
        assert empty.ok and empty.data == {"matches": [], "has_more": False}

    def test_outside_path_rejected(self, workspace, tmp_path):
        result = search_text(workspace, "secret", path=str(tmp_path.parent))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_skips_non_utf8_files(self, workspace):
        (workspace / "bin.dat").write_bytes(b"\xff\xfe")
        (workspace / "a.txt").write_text("needle", encoding="utf-8")
        result = search_text(workspace, "needle")
        assert result.ok
        assert len(result.data["matches"]) == 1

    def test_symlink_outside_is_skipped(self, workspace, tmp_path):
        outside = _outside_file(workspace)
        link = workspace / "link.txt"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation is not supported")
        result = search_text(workspace, "secret")
        assert result.ok
        assert result.data["matches"] == []


class TestWriteFile:
    def test_creates_parent_dirs_and_writes_utf8(self, workspace):
        result = call(
            "write_file",
            {"path": "notes/todo.md", "content": "待办"},
        )
        assert result.ok
        assert result.data == {"path": "notes/todo.md", "bytes": 6}
        assert result.metadata == {
            "diff": {
                "path": "notes/todo.md",
                "before": None,
                "after": "待办",
            }
        }
        assert (workspace / "notes" / "todo.md").read_text(
            encoding="utf-8"
        ) == "待办"

    def test_overwrites_existing_file(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        result = write_file(workspace, "a.txt", "new", tracker=tracker)
        assert result.ok
        assert result.metadata == {
            "diff": {
                "path": "a.txt",
                "before": "old",
                "after": "new",
            }
        }
        assert target.read_text(encoding="utf-8") == "new"

    def test_existing_file_requires_prior_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        result = call("write_file", {"path": "a.txt", "content": "new"})
        assert not result.ok
        assert result.error == "写入失败: 请先读取文件: a.txt"
        assert result.metadata is None
        assert target.read_text(encoding="utf-8") == "old"

    def test_rejects_external_change_after_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        target.write_text("external", encoding="utf-8")
        result = write_file(workspace, "a.txt", "new", tracker=tracker)
        assert not result.ok
        assert result.error == "写入失败: 文件已被外部修改，请重新读取: a.txt"
        assert target.read_text(encoding="utf-8") == "external"

    def test_successful_write_updates_snapshot(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        assert write_file(workspace, "a.txt", "new", tracker=tracker).ok
        result = edit_file(workspace, "a.txt", "new", "newer", tracker=tracker)
        assert result.ok
        assert target.read_text(encoding="utf-8") == "newer"

    def test_outside_write_rejected_without_side_effect(self, workspace, tmp_path):
        outside = tmp_path.parent / "escaped.txt"
        if outside.exists():
            outside.unlink()
        result = write_file(workspace, "../escaped.txt", "x")
        assert not result.ok
        assert result.error.startswith("路径超出工作区")
        assert not outside.exists()

    def test_directory_or_non_string_content_failure(self, workspace):
        (workspace / "dir").mkdir()
        dir_result = write_file(workspace, "dir", "x")
        assert not dir_result.ok
        assert dir_result.error.startswith("写入失败: 不是文件:")
        type_result = write_file(workspace, "a.txt", 123)  # type: ignore[arg-type]
        assert not type_result.ok
        assert type_result.error.startswith("参数错误:")

    def test_atomic_write_failure_preserves_existing_file(
        self, workspace, monkeypatch
    ):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")

        def fail_replace(src, dst):
            raise OSError("boom")

        monkeypatch.setattr("tools.workspace_tools.os.replace", fail_replace)
        result = write_file(workspace, "a.txt", "new", tracker=tracker)

        assert not result.ok
        assert result.error.startswith("写入失败:")
        assert target.read_text(encoding="utf-8") == "old"
        assert [path.name for path in workspace.iterdir()] == ["a.txt"]


class TestEditFile:
    def test_replaces_unique_match(self, workspace):
        (workspace / "todo.md").write_text(
            "待办\n其他", encoding="utf-8"
        )
        assert call("read_file", {"path": "todo.md"}).ok
        result = call(
            "edit_file",
            {"path": "todo.md", "old_text": "待办", "new_text": "已完成"},
        )
        assert result.ok
        assert result.data == {"path": "todo.md", "replaced": 1}
        assert (workspace / "todo.md").read_text(
            encoding="utf-8"
        ) == "已完成\n其他"

    def test_edit_requires_prior_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        result = call(
            "edit_file",
            {"path": "a.txt", "old_text": "old", "new_text": "new"},
        )
        assert not result.ok
        assert result.error == "替换失败: 请先读取文件: a.txt"
        assert target.read_text(encoding="utf-8") == "old"

    def test_edit_rejects_external_change_after_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        target.write_text("external", encoding="utf-8")
        result = edit_file(workspace, "a.txt", "old", "new", tracker=tracker)
        assert not result.ok
        assert result.error == "替换失败: 文件已被外部修改，请重新读取: a.txt"
        assert target.read_text(encoding="utf-8") == "external"
        assert read_file(workspace, "a.txt", tracker=tracker).ok
        assert edit_file(workspace, "a.txt", "external", "new", tracker=tracker).ok
        assert target.read_text(encoding="utf-8") == "new"

    def test_successful_edit_updates_snapshot(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        result = edit_file(workspace, "a.txt", "old", "new", tracker=tracker)
        assert result.ok
        assert result.metadata == {
            "diff": {
                "path": "a.txt",
                "before": "old",
                "after": "new",
            }
        }
        assert edit_file(workspace, "a.txt", "new", "newer", tracker=tracker).ok
        assert target.read_text(encoding="utf-8") == "newer"

    def test_missing_or_multiple_matches_fail_unchanged(self, workspace):
        target = workspace / "a.txt"
        target.write_text("x x", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        missing = edit_file(workspace, "a.txt", "y", "z", tracker=tracker)
        assert not missing.ok
        assert missing.error == "替换失败: 未找到匹配的原文"
        multiple = edit_file(workspace, "a.txt", "x", "y", tracker=tracker)
        assert not multiple.ok
        assert multiple.error == "替换失败: 原文匹配到多处，请提供更精确的原文"
        assert target.read_text(encoding="utf-8") == "x x"

    def test_empty_old_text_and_missing_file(self, workspace):
        (workspace / "a.txt").write_text("x", encoding="utf-8")
        empty = edit_file(workspace, "a.txt", "", "y")
        assert not empty.ok
        assert empty.error.startswith("参数错误:")
        missing = edit_file(workspace, "missing.txt", "x", "y")
        assert not missing.ok
        assert missing.error.startswith("替换失败: 路径不存在:")

    def test_non_utf8_failure(self, workspace):
        (workspace / "bin.dat").write_bytes(b"\xff\xfe")
        result = edit_file(workspace, "bin.dat", "a", "b")
        assert not result.ok
        assert result.error == "替换失败: 文件不是 UTF-8 文本"

    def test_outside_path_rejected(self, workspace):
        result = edit_file(workspace, "../outside.txt", "a", "b")
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_atomic_edit_failure_preserves_original_file(
        self, workspace, monkeypatch
    ):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")

        def fail_replace(src, dst):
            raise OSError("boom")

        monkeypatch.setattr("tools.workspace_tools.os.replace", fail_replace)
        result = edit_file(workspace, "a.txt", "old", "new", tracker=tracker)

        assert not result.ok
        assert result.error.startswith("替换失败:")
        assert target.read_text(encoding="utf-8") == "old"
        assert [path.name for path in workspace.iterdir()] == ["a.txt"]
