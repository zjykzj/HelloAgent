"""工具契约与网关单测：不经过 LLM，验证注册、Schema、调度兜底与截断。"""
import pytest

from tools import glob as glob_module
from tools import grep as grep_module
from tools import read as read_module
from tools import registry as registry_module
from tools._util import MAX_OUTPUT_CHARS, truncate
from tools.registry import call, get_schemas, get_spec, register
from tools.spec import ToolResult, ToolSpec


@pytest.fixture(autouse=True)
def cleanup_custom_tools():
    before = set(registry_module._registry)
    yield
    for name in set(registry_module._registry) - before:
        registry_module._registry.pop(name, None)


def _spec(name, description="test", parameters=None):
    return ToolSpec(
        name=name,
        description=description,
        parameters=parameters or {"type": "object", "properties": {}},
    )


class TestRegistry:
    def test_register_and_schema(self):
        def echo(text: str) -> ToolResult:
            return ToolResult.success({"text": text})

        tools = [
            {
                "type": "function",
                "function": {
                    "name": "__test_echo__",
                    "description": "echo",
                    "parameters": {
                        "type": "object",
                        "properties": {"text": {"type": "string"}},
                        "required": ["text"],
                    },
                },
            }
        ]
        spec = ToolSpec(
            name="__test_echo__",
            description="echo",
            parameters=tools[0]["function"]["parameters"],
        )
        register(spec, echo)

        assert get_spec("__test_echo__") == spec
        assert get_spec("NoSuchTool") is None
        schema = next(
            s for s in get_schemas() if s["function"]["name"] == "__test_echo__"
        )
        assert schema == tools[0]

    def test_duplicate_registration_rejected(self):
        register(_spec("__test_dup__"), lambda: ToolResult.success({}))
        with pytest.raises(ValueError, match="工具名重复"):
            register(_spec("__test_dup__"), lambda: ToolResult.success({}))

    def test_unknown_tool_returns_failure(self):
        result = call("NoSuchTool", {})
        assert not result.ok
        assert result.error.startswith("未知工具:")

    def test_non_dict_arguments_is_parameter_error(self):
        register(_spec("__test_args__"), lambda value="": ToolResult.success({}))
        result = call("__test_args__", ["not", "a", "dict"])
        assert not result.ok
        assert result.error.startswith("参数错误:")

    def test_missing_or_unexpected_arguments_is_parameter_error(self):
        def one_required(value: int) -> ToolResult:
            return ToolResult.success({"value": value})

        register(_spec("__test_one__"), one_required)

        missing = call("__test_one__", {})
        assert not missing.ok and missing.error.startswith("参数错误:")

        extra = call("__test_one__", {"value": 1, "extra": 2})
        assert not extra.ok and extra.error.startswith("参数错误:")

    def test_tool_exception_wrapped(self):
        def boom() -> ToolResult:
            raise RuntimeError("explode")

        register(_spec("__test_boom__"), boom)
        result = call("__test_boom__", {})
        assert not result.ok
        assert result.error.startswith("工具执行失败:")
        assert "explode" in result.error

    def test_non_tool_result_return_wrapped(self):
        register(_spec("__test_bad_return__"), lambda: {"ok": True})
        result = call("__test_bad_return__", {})
        assert not result.ok
        assert result.error.startswith("工具执行失败:")


class TestTruncate:
    def test_short_text_unchanged(self):
        text, truncated = truncate("hello", limit=10)
        assert text == "hello"
        assert truncated is False

    def test_long_text_truncated_with_marker(self):
        text, truncated = truncate("x" * 100, limit=20)
        assert truncated is True
        assert len(text) <= 20
        assert text.endswith("...[已截断]")

    def test_default_limit(self):
        text, truncated = truncate("a" * (MAX_OUTPUT_CHARS + 1))
        assert truncated is True
        assert len(text) == MAX_OUTPUT_CHARS


class TestBuiltinTools:
    def test_builtin_tool_set(self):
        schemas = get_schemas()
        names = {s["function"]["name"] for s in schemas}
        assert names == {"Read", "Glob", "Grep"}
        for schema in schemas:
            assert schema["type"] == "function"
            assert schema["function"]["parameters"]["type"] == "object"
            assert "read_only" not in schema["function"]

    def test_read_with_line_numbers(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "note.txt").write_text("hello\nworld\n", encoding="utf-8")

        result = read_module.read("note.txt")

        assert result.ok
        assert result.data["total_lines"] == 2
        assert result.data["start_line"] == 1
        assert result.data["end_line"] == 2
        assert result.data["content"] == "1\thello\n2\tworld"
        assert result.data["truncated"] is False

    def test_read_offset_limit(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "lines.txt").write_text("a\nb\nc\nd\n", encoding="utf-8")

        result = read_module.read("lines.txt", offset=2, limit=2)

        assert result.ok
        assert result.data["start_line"] == 2
        assert result.data["end_line"] == 3
        assert result.data["content"] == "2\tb\n3\tc"

    def test_read_offset_and_limit_are_clamped(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "lines.txt").write_text("a\nb\n", encoding="utf-8")

        result = read_module.read("lines.txt", offset=0, limit=999999)

        assert result.ok
        assert result.data["start_line"] == 1
        assert result.data["end_line"] == 2

    def test_read_errors(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        assert "文件不存在" in read_module.read("missing.txt").error
        (tmp_path / "folder").mkdir()
        assert "不是文件" in read_module.read("folder").error
        (tmp_path / "lines.txt").write_text("a\n", encoding="utf-8")
        bad_offset = read_module.read("lines.txt", offset="bad")
        assert not bad_offset.ok
        assert "参数错误" in bad_offset.error

    def test_read_truncates_long_output(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "big.txt").write_text("x" * 13000, encoding="utf-8")

        result = read_module.read("big.txt")

        assert result.ok
        assert result.data["truncated"] is True
        assert "已截断" in result.data["content"]

    def test_glob(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.py").write_text("", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("", encoding="utf-8")
        (tmp_path / "sub" / "c.txt").write_text("", encoding="utf-8")

        result = glob_module.glob("**/*.py")

        assert result.ok
        assert result.data["matches"] == ["a.py", "sub/b.py"]
        assert result.data["truncated"] is False

    def test_glob_empty_and_errors(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.txt").write_text("", encoding="utf-8")

        empty = glob_module.glob("**/*.md")
        assert empty.ok and empty.data["matches"] == []

        (tmp_path / "file.txt").write_text("", encoding="utf-8")
        assert not glob_module.glob("**/*", path="missing_dir").ok
        assert not glob_module.glob("**/*", path="file.txt").ok

    def test_glob_truncates_matches(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        for i in range(205):
            (tmp_path / f"f{i:03}.txt").write_text("", encoding="utf-8")

        result = glob_module.glob("*.txt")

        assert result.ok
        assert len(result.data["matches"]) == 200
        assert result.data["truncated"] is True

    def test_grep(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.py").write_text("alpha\nbeta\n", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("beta\ngamma\n", encoding="utf-8")

        result = grep_module.grep("beta")

        assert result.ok
        assert result.data["matches"] == [
            {"file": "a.py", "line": 2, "text": "beta"},
            {"file": "sub/b.py", "line": 1, "text": "beta"},
        ]
        assert result.data["truncated"] is False

    def test_grep_glob_filter_and_errors(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "a.py").write_text("beta\n", encoding="utf-8")
        (tmp_path / "sub").mkdir()
        (tmp_path / "sub" / "b.py").write_text("beta\n", encoding="utf-8")

        filtered = grep_module.grep("beta", glob="**/*.py")

        assert filtered.ok
        assert len(filtered.data["matches"]) == 2
        assert not grep_module.grep("[").ok
        assert not grep_module.grep("x", path="missing_dir").ok

    def test_grep_skips_non_utf8_files(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "binary.bin").write_bytes(b"\xff\xfe\x00")
        (tmp_path / "text.txt").write_text("beta\n", encoding="utf-8")

        result = grep_module.grep("beta")

        assert result.ok
        assert result.data["matches"] == [{"file": "text.txt", "line": 1, "text": "beta"}]

    def test_grep_truncates_matches(self, tmp_path, monkeypatch):
        monkeypatch.chdir(tmp_path)
        (tmp_path / "many.txt").write_text(
            "\n".join(f"match {i}" for i in range(105)), encoding="utf-8"
        )

        result = grep_module.grep("match")

        assert result.ok
        assert len(result.data["matches"]) == 100
        assert result.data["truncated"] is True
