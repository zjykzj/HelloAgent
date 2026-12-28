"""工作区文件工具单测：Claude Code 对齐名称、路径边界、搜索与写入语义。"""
import os
from pathlib import Path

import pytest

from tools.paths import WorkspacePathError, resolve_workspace_path
from tools.registry import call, requires_approval, schemas
from tools.workspace_tools import (
    FileSnapshotTracker,
    edit,
    glob,
    grep,
    read,
    register_workspace_tools,
    write,
)


@pytest.fixture
def workspace(tmp_path):
    register_workspace_tools(tmp_path)
    return tmp_path


def _tracked_read(workspace, path):
    tracker = FileSnapshotTracker()
    result = read(workspace, str(workspace / path), tracker=tracker)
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
            "Glob",
            "Grep",
            "Read",
            "Write",
            "Edit",
        } <= names
        assert requires_approval("Glob") is False
        assert requires_approval("Grep") is False
        assert requires_approval("Read") is False
        assert requires_approval("Write") is True
        assert requires_approval("Edit") is True
        assert requires_approval("count_words") is False
        for schema in schemas():
            assert "requires_approval" not in schema["function"]

    def test_schema_parameters_match_claude_code_names(self, workspace):
        by_name = {
            schema["function"]["name"]: schema["function"]["parameters"]
            for schema in schemas()
        }
        assert set(by_name["Glob"]["properties"]) == {"pattern", "path"}
        assert by_name["Glob"]["required"] == ["pattern"]
        assert set(by_name["Read"]["properties"]) == {
            "file_path",
            "offset",
            "limit",
        }
        assert by_name["Read"]["required"] == ["file_path"]
        grep_props = set(by_name["Grep"]["properties"])
        assert {
            "pattern",
            "path",
            "glob",
            "output_mode",
            "-B",
            "-A",
            "-C",
            "context",
            "-n",
            "-i",
            "-o",
            "type",
            "head_limit",
            "offset",
            "multiline",
        } <= grep_props
        assert by_name["Write"]["required"] == ["file_path", "content"]
        assert set(by_name["Edit"]["properties"]) == {
            "file_path",
            "old_string",
            "new_string",
            "replace_all",
        }


class TestPathBoundary:
    def test_read_requires_absolute_file_path(self, tmp_path):
        (tmp_path / "a.txt").write_text("x", encoding="utf-8")
        result = read(tmp_path, "a.txt")
        assert not result.ok
        assert result.error == "参数错误: file_path 必须是绝对路径"

    def test_absolute_outside_rejected(self, tmp_path):
        root = tmp_path / "ws"
        root.mkdir()
        outside = _outside_file(root)
        result = read(root, str(outside))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_sibling_with_same_prefix_rejected(self, tmp_path):
        root = tmp_path / "work"
        sibling = tmp_path / "work-other"
        root.mkdir()
        sibling.mkdir()
        (sibling / "x.txt").write_text("x", encoding="utf-8")
        result = read(root, str(sibling / "x.txt"))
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
        result = read(root, str(link))
        assert not result.ok
        assert result.error.startswith("路径超出工作区")

    def test_absolute_inside_allowed(self, tmp_path):
        (tmp_path / "inside.txt").write_text("ok", encoding="utf-8")
        result = read(tmp_path, str(tmp_path / "inside.txt"))
        assert result.ok
        assert result.data["content"] == "1\tok"

    def test_empty_or_non_string_path_is_parameter_error(self, tmp_path):
        with pytest.raises(WorkspacePathError, match="参数错误"):
            resolve_workspace_path(tmp_path, "")
        with pytest.raises(WorkspacePathError, match="参数错误"):
            resolve_workspace_path(tmp_path, 123)  # type: ignore[arg-type]

    def test_require_absolute_rejects_relative(self, tmp_path):
        with pytest.raises(WorkspacePathError, match="绝对路径"):
            resolve_workspace_path(tmp_path, "a.txt", require_absolute=True)

    def test_resolve_returns_canonical_path_inside_root(self, tmp_path):
        (tmp_path / "sub").mkdir()
        resolved = resolve_workspace_path(tmp_path, "sub/../sub")
        assert resolved == (tmp_path / "sub").resolve()


class TestGlob:
    def test_recursive_pattern_and_mtime_order(self, workspace):
        old = workspace / "old.py"
        new = workspace / "sub" / "new.py"
        sub = workspace / "sub"
        sub.mkdir()
        old.write_text("old", encoding="utf-8")
        new.write_text("new", encoding="utf-8")
        (workspace / "notes.txt").write_text("txt", encoding="utf-8")
        os.utime(old, (1000, 1000))
        os.utime(new, (2000, 2000))

        result = glob(workspace, "*.py")

        assert result.ok
        assert result.data == {
            "filenames": [new.resolve().as_posix(), old.resolve().as_posix()],
            "truncated": False,
        }

    def test_supports_double_star_braces_and_subdir_path(self, workspace):
        (workspace / "src" / "deep").mkdir(parents=True)
        target = workspace / "src" / "deep" / "a.ts"
        target.write_text("x", encoding="utf-8")
        (workspace / "src" / "b.md").write_text("y", encoding="utf-8")

        recursive = glob(workspace, "src/**/*.ts")
        assert recursive.ok
        assert recursive.data["filenames"] == [target.resolve().as_posix()]
        braces = glob(workspace, "src/**/*.{ts,md}")
        assert braces.ok
        assert sorted(braces.data["filenames"]) == sorted(
            [
                target.resolve().as_posix(),
                (workspace / "src" / "b.md").resolve().as_posix(),
            ]
        )
        relative = glob(workspace, "*.ts", path="src")
        assert relative.ok
        assert relative.data["filenames"] == [target.resolve().as_posix()]

    def test_limit_100_sets_truncated(self, workspace):
        for index in range(101):
            (workspace / f"f{index}.txt").write_text("x", encoding="utf-8")
        result = glob(workspace, "*.txt")
        assert result.ok
        assert len(result.data["filenames"]) == 100
        assert result.data["truncated"] is True

    def test_invalid_and_missing_paths(self, workspace, tmp_path):
        assert glob(workspace, "").error.startswith("参数错误:")
        assert call("Glob", {"pattern": "x", "path": 123}).error.startswith(
            "参数错误:"
        )
        missing = glob(workspace, "*.py", path="missing")
        assert not missing.ok
        assert missing.error.startswith("搜索失败: 路径不存在:")
        (workspace / "a.txt").write_text("x", encoding="utf-8")
        not_dir = glob(workspace, "*.py", path="a.txt")
        assert not not_dir.ok
        assert not_dir.error.startswith("搜索失败: 不是目录:")
        outside = glob(workspace, "*.py", path=str(tmp_path.parent))
        assert not outside.ok
        assert outside.error.startswith("路径超出工作区")

    def test_symlink_outside_is_skipped(self, workspace):
        outside = _outside_file(workspace)
        link = workspace / "link.py"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation is not supported")
        result = glob(workspace, "*.py")
        assert result.ok
        assert result.data["filenames"] == []


class TestRead:
    def test_reads_line_range_with_numbered_output(self, workspace):
        target = workspace / "doc.txt"
        target.write_text("one\ntwo\nthree\nfour\nfive\n", encoding="utf-8")
        result = call(
            "Read",
            {"file_path": str(target), "offset": 2, "limit": 2},
        )
        assert result.ok
        assert result.data == {
            "file_path": str(target.resolve()),
            "path": "doc.txt",
            "content": "2\ttwo\n3\tthree",
            "start_line": 2,
            "end_line": 3,
            "num_lines": 2,
            "total_lines": 5,
            "has_more": True,
        }

    def test_reads_to_end_and_defaults(self, workspace):
        target = workspace / "doc.txt"
        target.write_text("a\nb\n", encoding="utf-8")
        result = read(workspace, str(target))
        assert result.ok
        assert result.data["content"] == "1\ta\n2\tb"
        assert result.data["has_more"] is False
        assert result.data["end_line"] == 2

    def test_empty_file_is_failure(self, workspace):
        target = workspace / "empty.txt"
        target.write_text("", encoding="utf-8")
        result = read(workspace, str(target))
        assert not result.ok
        assert result.error == f"读取失败: 文件为空: {target}"

    def test_offset_out_of_range(self, workspace):
        target = workspace / "doc.txt"
        target.write_text("a\nb\n", encoding="utf-8")
        result = read(workspace, str(target), offset=3)
        assert not result.ok
        assert "起始行超出文件范围" in result.error

    @pytest.mark.parametrize(
        ("kwargs", "needle"),
        [
            ({"offset": 0}, "offset"),
            ({"offset": True}, "offset"),
            ({"limit": 0}, "limit"),
            ({"limit": "10"}, "limit"),
        ],
    )
    def test_invalid_range_parameters(self, workspace, kwargs, needle):
        target = workspace / "doc.txt"
        target.write_text("a", encoding="utf-8")
        result = read(workspace, str(target), **kwargs)
        assert not result.ok
        assert result.error.startswith("参数错误:")
        assert needle in result.error

    def test_non_file_and_missing(self, workspace):
        (workspace / "sub").mkdir()
        directory = read(workspace, str(workspace / "sub"))
        assert not directory.ok
        assert directory.error.startswith("读取失败: 不是文件:")
        missing = read(workspace, str(workspace / "missing.txt"))
        assert missing.error.startswith("读取失败: 路径不存在:")

    def test_non_utf8_file_failure(self, workspace):
        target = workspace / "bin.dat"
        target.write_bytes(b"\xff\xfe\x00")
        result = read(workspace, str(target))
        assert not result.ok
        assert result.error == "读取失败: 文件不是 UTF-8 文本"

    def test_tracker_records_full_file_hash(self, workspace):
        target = workspace / "a.txt"
        target.write_text("x", encoding="utf-8")
        tracker = FileSnapshotTracker()
        assert read(workspace, str(target), tracker=tracker).ok
        assert tracker.has(target)
        failed_target = workspace / "b.txt"
        failed_target.write_text("y", encoding="utf-8")
        failed = read(
            workspace, str(failed_target), offset=9, tracker=tracker
        )
        assert not failed.ok
        assert not tracker.has(failed_target)


class TestGrep:
    def test_default_files_with_matches_sorted(self, workspace):
        (workspace / "b.txt").write_text("needle one\nplain\n", encoding="utf-8")
        (workspace / "sub").mkdir()
        (workspace / "sub" / "a.txt").write_text(
            "plain\nneedle two\n", encoding="utf-8"
        )
        result = call("Grep", {"pattern": "needle"})
        assert result.ok
        assert result.data == {
            "mode": "files_with_matches",
            "filenames": [
                (workspace / "b.txt").resolve().as_posix(),
                (workspace / "sub" / "a.txt").resolve().as_posix(),
            ],
            "num_files": 2,
            "content": None,
            "num_lines": None,
            "num_matches": None,
            "truncated": False,
        }

    def test_content_mode_with_line_numbers_and_context(self, workspace):
        target = workspace / "a.txt"
        target.write_text("one\ntwo\nmatch\nfour\nfive\n", encoding="utf-8")
        result = grep(
            workspace,
            "match",
            output_mode="content",
            context=1,
        )
        assert result.ok
        path = target.resolve().as_posix()
        assert result.data["content"] == "\n".join(
            [
                f"{path}-2-two",
                f"{path}:3:match",
                f"{path}-4-four",
            ]
        )
        assert result.data["num_lines"] == 3
        assert result.data["num_matches"] == 1
        no_numbers = grep(
            workspace,
            "match",
            output_mode="content",
            **{"-n": False},
        )
        assert no_numbers.data["content"] == f"{path}:match"

    def test_only_matching_ignore_case_and_multiline(self, workspace):
        target = workspace / "a.txt"
        target.write_text("Foo123\nbar\n", encoding="utf-8")
        only = grep(
            workspace,
            r"foo\d+",
            output_mode="content",
            **{"-i": True, "-o": True},
        )
        assert only.ok
        assert only.data["content"] == f"{target.resolve().as_posix()}:1:Foo123"
        multiline_path = workspace / "m.txt"
        multiline_path.write_text("start\nmiddle\nend\n", encoding="utf-8")
        multiline = grep(
            workspace,
            r"start.*end",
            output_mode="content",
            path=str(multiline_path),
            multiline=True,
        )
        assert multiline.ok
        assert multiline.data["num_matches"] == 1
        assert "start" in multiline.data["content"]
        assert "end" in multiline.data["content"]

    def test_glob_and_type_filters(self, workspace):
        (workspace / "a.py").write_text("foo123\n", encoding="utf-8")
        (workspace / "a.txt").write_text("foo999\n", encoding="utf-8")
        by_glob = grep(workspace, r"foo\d+", glob="*.py")
        assert by_glob.ok
        assert by_glob.data["filenames"] == [
            (workspace / "a.py").resolve().as_posix()
        ]
        by_type = grep(workspace, r"foo\d+", type="txt")
        assert by_type.ok
        assert by_type.data["filenames"] == [
            (workspace / "a.txt").resolve().as_posix()
        ]
        assert grep(workspace, "x", type="unknown").error.startswith(
            "参数错误:"
        )

    def test_count_mode_and_head_limit_offset(self, workspace):
        target = workspace / "a.txt"
        target.write_text("match match\nmatch\n", encoding="utf-8")
        count = grep(workspace, "match", output_mode="count")
        assert count.ok
        assert count.data["content"] == f"{target.resolve().as_posix()}:3"
        assert count.data["num_lines"] == 1
        assert count.data["num_matches"] == 3
        limited = grep(
            workspace,
            "match",
            output_mode="content",
            head_limit=1,
        )
        assert limited.ok
        assert limited.data["num_lines"] == 1
        assert limited.data["num_matches"] == 3
        assert limited.data["truncated"] is True
        skipped = grep(
            workspace,
            "match",
            output_mode="content",
            offset=1,
            head_limit=1,
        )
        assert skipped.data["num_lines"] == 1
        assert skipped.data["truncated"] is False

    def test_invalid_parameters(self, workspace):
        (workspace / "a.txt").write_text("x", encoding="utf-8")
        assert grep(workspace, "").error.startswith("参数错误:")
        assert grep(workspace, "[", output_mode="content").error.startswith(
            "参数错误: 无效的正则表达式:"
        )
        assert grep(workspace, "x", output_mode="bad").error.startswith(
            "参数错误:"
        )
        assert grep(workspace, "x", head_limit=-1).error.startswith(
            "参数错误:"
        )
        assert grep(workspace, "x", offset=-1).error.startswith("参数错误:")
        assert grep(workspace, "x", **{"-i": "yes"}).error.startswith(
            "参数错误:"
        )

    def test_missing_and_outside_paths(self, workspace, tmp_path):
        missing = grep(workspace, "x", path="missing")
        assert not missing.ok
        assert missing.error.startswith("搜索失败: 路径不存在:")
        outside = grep(workspace, "secret", path=str(tmp_path.parent))
        assert not outside.ok
        assert outside.error.startswith("路径超出工作区")

    def test_skips_git_non_utf8_and_outside_symlink(self, workspace):
        (workspace / ".git").mkdir()
        (workspace / ".git" / "config").write_text(
            "needle", encoding="utf-8"
        )
        (workspace / "bin.dat").write_bytes(b"\xff\xfe")
        outside = _outside_file(workspace)
        link = workspace / "link.txt"
        try:
            link.symlink_to(outside)
        except OSError:
            pytest.skip("symlink creation is not supported")
        result = grep(workspace, "needle|secret")
        assert result.ok
        assert result.data["filenames"] == []


class TestWrite:
    def test_creates_parent_dirs_and_writes_utf8(self, workspace):
        target = workspace / "notes" / "todo.md"
        result = call(
            "Write",
            {"file_path": str(target), "content": "待办"},
        )
        assert result.ok
        assert result.data == {
            "file_path": str(target.resolve()),
            "path": "notes/todo.md",
            "type": "create",
            "bytes": 6,
        }
        assert result.metadata == {
            "diff": {
                "path": "notes/todo.md",
                "before": None,
                "after": "待办",
            }
        }
        assert target.read_text(encoding="utf-8") == "待办"

    def test_overwrites_existing_file_after_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        result = write(workspace, str(target), "new", tracker=tracker)
        assert result.ok
        assert result.data["type"] == "update"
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
        result = call("Write", {"file_path": str(target), "content": "new"})
        assert not result.ok
        assert result.error == f"写入失败: 请先读取文件: {target}"
        assert result.metadata is None
        assert target.read_text(encoding="utf-8") == "old"

    def test_rejects_external_change_after_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        target.write_text("external", encoding="utf-8")
        result = write(workspace, str(target), "new", tracker=tracker)
        assert not result.ok
        assert result.error == (
            f"写入失败: 文件已被外部修改，请重新读取: {target}"
        )
        assert target.read_text(encoding="utf-8") == "external"

    def test_successful_write_updates_snapshot(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        assert write(workspace, str(target), "new", tracker=tracker).ok
        result = edit(workspace, str(target), "new", "newer", tracker=tracker)
        assert result.ok
        assert target.read_text(encoding="utf-8") == "newer"

    def test_requires_absolute_and_rejects_outside(self, workspace, tmp_path):
        target = workspace / "a.txt"
        relative = write(workspace, "a.txt", "x")
        assert not relative.ok
        assert relative.error == "参数错误: file_path 必须是绝对路径"
        outside = tmp_path.parent / "escaped.txt"
        if outside.exists():
            outside.unlink()
        result = write(workspace, str(outside), "x")
        assert not result.ok
        assert result.error.startswith("路径超出工作区")
        assert not outside.exists()

    def test_directory_or_non_string_content_failure(self, workspace):
        directory = workspace / "dir"
        directory.mkdir()
        dir_result = write(workspace, str(directory), "x")
        assert not dir_result.ok
        assert dir_result.error.startswith("写入失败: 不是文件:")
        type_result = write(workspace, str(workspace / "a.txt"), 123)  # type: ignore[arg-type]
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
        result = write(workspace, str(target), "new", tracker=tracker)

        assert not result.ok
        assert result.error.startswith("写入失败:")
        assert target.read_text(encoding="utf-8") == "old"
        assert [path.name for path in workspace.iterdir()] == ["a.txt"]


class TestEdit:
    def test_replaces_unique_match(self, workspace):
        target = workspace / "todo.md"
        target.write_text("待办\n其他", encoding="utf-8")
        assert call("Read", {"file_path": str(target)}).ok
        result = call(
            "Edit",
            {
                "file_path": str(target),
                "old_string": "待办",
                "new_string": "已完成",
            },
        )
        assert result.ok
        assert result.data == {
            "file_path": str(target.resolve()),
            "path": "todo.md",
            "replaced": 1,
            "replace_all": False,
        }
        assert target.read_text(encoding="utf-8") == "已完成\n其他"

    def test_replace_all_replaces_multiple_matches(self, workspace):
        target = workspace / "a.txt"
        target.write_text("x x x", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        result = edit(
            workspace,
            str(target),
            "x",
            "y",
            replace_all=True,
            tracker=tracker,
        )
        assert result.ok
        assert result.data["replaced"] == 3
        assert result.data["replace_all"] is True
        assert target.read_text(encoding="utf-8") == "y y y"

    def test_edit_requires_prior_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        result = call(
            "Edit",
            {
                "file_path": str(target),
                "old_string": "old",
                "new_string": "new",
            },
        )
        assert not result.ok
        assert result.error == f"替换失败: 请先读取文件: {target}"
        assert target.read_text(encoding="utf-8") == "old"

    def test_edit_rejects_external_change_after_read(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        target.write_text("external", encoding="utf-8")
        result = edit(workspace, str(target), "old", "new", tracker=tracker)
        assert not result.ok
        assert result.error == (
            f"替换失败: 文件已被外部修改，请重新读取: {target}"
        )
        assert target.read_text(encoding="utf-8") == "external"
        assert read(workspace, str(target), tracker=tracker).ok
        assert edit(
            workspace, str(target), "external", "new", tracker=tracker
        ).ok
        assert target.read_text(encoding="utf-8") == "new"

    def test_successful_edit_updates_snapshot(self, workspace):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        result = edit(workspace, str(target), "old", "new", tracker=tracker)
        assert result.ok
        assert result.metadata == {
            "diff": {
                "path": "a.txt",
                "before": "old",
                "after": "new",
            }
        }
        assert edit(
            workspace, str(target), "new", "newer", tracker=tracker
        ).ok
        assert target.read_text(encoding="utf-8") == "newer"

    def test_missing_or_multiple_matches_fail_unchanged(self, workspace):
        target = workspace / "a.txt"
        target.write_text("x x", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")
        missing = edit(workspace, str(target), "y", "z", tracker=tracker)
        assert not missing.ok
        assert missing.error == "替换失败: 未找到匹配的原文"
        multiple = edit(workspace, str(target), "x", "y", tracker=tracker)
        assert not multiple.ok
        assert multiple.error == (
            "替换失败: 原文匹配到多处，请提供更精确的原文或设置 replace_all=true"
        )
        assert target.read_text(encoding="utf-8") == "x x"

    def test_invalid_arguments_and_missing_file(self, workspace):
        target = workspace / "a.txt"
        target.write_text("x", encoding="utf-8")
        assert edit(workspace, str(target), "", "y").error.startswith(
            "参数错误:"
        )
        assert edit(workspace, str(target), "x", "x").error.startswith(
            "参数错误:"
        )
        assert edit(
            workspace, str(target), "x", "y", replace_all="yes"  # type: ignore[arg-type]
        ).error.startswith("参数错误:")
        missing = edit(workspace, str(workspace / "missing.txt"), "x", "y")
        assert not missing.ok
        assert missing.error.startswith("替换失败: 路径不存在:")

    def test_non_utf8_failure(self, workspace):
        target = workspace / "bin.dat"
        target.write_bytes(b"\xff\xfe")
        result = edit(workspace, str(target), "a", "b")
        assert not result.ok
        assert result.error == "替换失败: 文件不是 UTF-8 文本"

    def test_outside_or_relative_path_rejected(self, workspace, tmp_path):
        outside = edit(workspace, str(tmp_path.parent / "outside.txt"), "a", "b")
        assert not outside.ok
        assert outside.error.startswith("路径超出工作区")
        relative = edit(workspace, "a.txt", "a", "b")
        assert not relative.ok
        assert relative.error == "参数错误: file_path 必须是绝对路径"

    def test_atomic_edit_failure_preserves_original_file(
        self, workspace, monkeypatch
    ):
        target = workspace / "a.txt"
        target.write_text("old", encoding="utf-8")
        tracker = _tracked_read(workspace, "a.txt")

        def fail_replace(src, dst):
            raise OSError("boom")

        monkeypatch.setattr("tools.workspace_tools.os.replace", fail_replace)
        result = edit(workspace, str(target), "old", "new", tracker=tracker)

        assert not result.ok
        assert result.error.startswith("替换失败:")
        assert target.read_text(encoding="utf-8") == "old"
        assert [path.name for path in workspace.iterdir()] == ["a.txt"]
