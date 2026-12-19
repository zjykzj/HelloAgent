"""工具与网关单测:不经过 LLM,直接验证工具行为与网关兜底。"""
import sys

import pytest

from tools import bash, edit, glob, grep, read, write
from tools import registry as registry_module
from tools.registry import call, get_schemas, get_spec, register
from tools.spec import ToolSpec


class TestRegistry:
    def test_builtin_tool_set(self):
        schemas = get_schemas()
        names = {s["function"]["name"] for s in schemas}
        assert names == {"Bash", "Read", "Write", "Edit", "Glob", "Grep"}
        for schema in schemas:
            assert schema["type"] == "function"
            assert schema["function"]["parameters"]["type"] == "object"

    def test_read_only_metadata(self):
        assert get_spec("Read").read_only is True
        assert get_spec("Glob").read_only is True
        assert get_spec("Grep").read_only is True
        assert get_spec("Bash").read_only is False
        assert get_spec("Write").read_only is False
        assert get_spec("Edit").read_only is False
        assert get_spec("NoSuchTool") is None

    def test_duplicate_registration_rejected(self):
        spec = ToolSpec(name="Read", description="dup", parameters={"type": "object"})
        with pytest.raises(ValueError, match="工具名重复"):
            register(spec, lambda: None)

    def test_unknown_and_bad_arguments(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assert "未知工具" in call("NoSuchTool", {}).error

        result = call("Read", {})
        assert not result.ok and "参数错误" in result.error

        result = call("Read", {"file_path": "x", "offset": "bad"})
        assert not result.ok

    def test_unexpected_exception_wrapped(self):
        def boom():
            raise RuntimeError("explode")

        spec = ToolSpec(
            name="__test_boom__",
            description="test",
            parameters={"type": "object", "properties": {}},
            read_only=True,
        )
        register(spec, boom)
        try:
            result = call("__test_boom__", {})
        finally:
            registry_module._registry.pop("__test_boom__", None)
        assert not result.ok
        assert "工具执行失败" in result.error


class TestReadWriteEdit:
    def test_write_read_edit_roundtrip(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)

        written = write.write("nested/note.txt", "hello\nworld\n")
        assert written.ok and written.data["bytes_written"] == 12

        read_result = read.read("nested/note.txt")
        assert read_result.ok
        assert read_result.data["total_lines"] == 2
        assert read_result.data["content"] == "1\thello\n2\tworld"

        edited = edit.edit("nested/note.txt", "world", "agent")
        assert edited.ok and edited.data["replacements"] == 1
        assert (tmp_path / "nested/note.txt").read_text() == "hello\nagent\n"

    def test_read_offset_limit(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "lines.txt").write_text("a\nb\nc\nd\n", encoding="utf-8")
        result = read.read("lines.txt", offset=2, limit=2)
        assert result.ok
        assert result.data["start_line"] == 2
        assert result.data["end_line"] == 3
        assert result.data["content"] == "2\tb\n3\tc"

    def test_read_errors(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assert "文件不存在" in read.read("missing.txt").error
        (tmp_path / "folder").mkdir()
        assert "不是文件" in read.read("folder").error
        assert not read.read("lines.txt", offset="bad").ok

    def test_read_truncates_long_output(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "big.txt").write_text("x" * 13000, encoding="utf-8")
        result = read.read("big.txt")
        assert result.ok
        assert result.data["truncated"] is True
        assert "已截断" in result.data["content"]

    def test_edit_errors_and_replace_all(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.txt").write_text("x x", encoding="utf-8")

        assert not edit.edit("a.txt", "", "y").ok
        assert not edit.edit("a.txt", "x", "x").ok
        assert not edit.edit("a.txt", "missing", "y").ok
        assert not edit.edit("missing.txt", "x", "y").ok

        ambiguous = edit.edit("a.txt", "x", "y")
        assert not ambiguous.ok and "2 处匹配" in ambiguous.error

        replaced = edit.edit("a.txt", "x", "y", replace_all=True)
        assert replaced.ok and replaced.data["replacements"] == 2
        assert (tmp_path / "a.txt").read_text() == "y y"


class TestSearchTools:
    def test_glob(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.py").write_text("", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("", encoding="utf-8")
        (tmp_path / "sub" / "c.txt").write_text("", encoding="utf-8")

        result = glob.glob("**/*.py")
        assert result.ok
        assert result.data["matches"] == ["a.py", "sub/b.py"]
        assert result.data["truncated"] is False

        empty = glob.glob("**/*.md")
        assert empty.ok and empty.data["matches"] == []
        assert not glob.glob("**/*", path="missing_dir").ok

    def test_grep(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.py").write_text("alpha\nbeta\n", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("beta\ngamma\n", encoding="utf-8")

        result = grep.grep("beta")
        assert result.ok
        assert result.data["matches"] == [
            {"file": "a.py", "line": 2, "text": "beta"},
            {"file": "sub/b.py", "line": 1, "text": "beta"},
        ]
        assert result.data["truncated"] is False

        filtered = grep.grep("beta", glob="*.py")
        assert filtered.ok and len(filtered.data["matches"]) == 1
        assert not grep.grep("[", ).ok


class TestBash:
    def test_echo(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        result = bash.bash("echo hello")
        assert result.ok
        assert result.data["exit_code"] == 0
        assert result.data["stdout"].strip() == "hello"
        assert result.data["truncated"] is False

    def test_nonzero_exit_code_is_reported(self):
        result = bash.bash(f'"{sys.executable}" -c "import sys; sys.exit(3)"')
        assert result.ok
        assert result.data["exit_code"] == 3

    def test_timeout_and_bad_timeout(self):
        result = bash.bash(
            f'"{sys.executable}" -c "import time; time.sleep(1)"', timeout=0.1
        )
        assert not result.ok and "超时" in result.error
        assert not bash.bash("echo hi", timeout="bad").ok
