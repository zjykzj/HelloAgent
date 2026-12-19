"""工具契约与网关单测：不经过 LLM，验证注册、Schema、调度兜底与截断。"""
import pytest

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
