"""工作区只读文件工具单测：列表、读取、搜索与边界失败结果。"""
import pytest

from tools.registry import call, schemas
from tools.workspace_tools import (
    MAX_READ_LINES,
    MAX_SEARCH_MATCHES,
    list_files,
    read_file,
    register_workspace_tools,
    search_text,
)


@pytest.fixture
def workspace(tmp_path):
    register_workspace_tools(tmp_path)
    return tmp_path


def _outside_file(tmp_path):
    outside = tmp_path.parent / "outside-secret.txt"
    outside.write_text("secret", encoding="utf-8")
    return outside


class TestToolMetadata:
    def test_read_only_tools_registered(self, workspace):
        names = {schema["function"]["name"] for schema in schemas()}
        assert {"count_words", "list_files", "read_file", "search_text"} <= names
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


class TestListFiles:
    def test_lists_entries_sorted_with_types(self, workspace):
        (workspace / "notes").mkdir()
        (workspace / "b.txt").write_text("b", encoding="utf-8")
        (workspace / "a.txt").write_text("a", encoding="utf-8")

        result = call("list_files", {})

        assert result.ok
        assert result.data == {
            "entries": [
                {"name": "a.txt", "type": "file"},
                {"name": "b.txt", "type": "file"},
                {"name": "notes", "type": "directory"},
            ]
        }

    def test_list_subdirectory(self, workspace):
        (workspace / "notes").mkdir()
        (workspace / "notes" / "todo.md").write_text("x", encoding="utf-8")
        result = list_files(workspace, "notes")
        assert result.ok
        assert result.data["entries"] == [{"name": "todo.md", "type": "file"}]

    def test_missing_or_non_directory_failure(self, workspace):
        missing = list_files(workspace, "missing")
        assert not missing.ok and missing.error.startswith("列出失败: 路径不存在:")
        (workspace / "a.txt").write_text("a", encoding="utf-8")
        not_dir = list_files(workspace, "a.txt")
        assert not not_dir.ok and not_dir.error.startswith("列出失败: 不是目录:")

    def test_outside_path_rejected(self, workspace, tmp_path):
        result = list_files(workspace, str(tmp_path.parent))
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

    def test_symlink_outside_is_skipped(self, workspace):
        outside = _outside_file(workspace)
        link = workspace / "link.txt"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation is not supported")
        result = search_text(workspace, "secret")
        assert result.ok
        assert result.data["matches"] == []
