"""工具契约与网关单测：不经过 LLM，验证注册、Schema、调度兜底与截断。"""
import pytest

from tools import registry as registry_module
from tools.count_words import count_words
from tools.registry import call, register, requires_approval, schemas
from tools.spec import (
    MAX_RESULT_CHARS,
    TRUNCATE_MARKER,
    ToolResult,
    ToolSpec,
)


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

        schema = next(
            s for s in schemas() if s["function"]["name"] == "__test_echo__"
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

    def test_long_success_result_truncated_and_marked(self):
        long_text = "x" * (MAX_RESULT_CHARS + 50)
        register(_spec("__test_long__"), lambda: ToolResult.success(long_text))

        result = call("__test_long__", {})

        assert result.ok
        assert result.truncated is True
        assert isinstance(result.data, str)
        assert len(result.data) + len(TRUNCATE_MARKER) <= MAX_RESULT_CHARS
        assert result.data == long_text[: len(result.data)]

    def test_long_failure_error_truncated_and_marked(self):
        long_error = "e" * (MAX_RESULT_CHARS + 50)
        register(_spec("__test_long_error__"), lambda: ToolResult.failure(long_error))

        result = call("__test_long_error__", {})

        assert not result.ok
        assert result.truncated is True
        assert len(result.error) + len(TRUNCATE_MARKER) <= MAX_RESULT_CHARS

    def test_short_result_not_marked_truncated(self):
        register(_spec("__test_short__"), lambda: ToolResult.success({"value": 1}))

        result = call("__test_short__", {})

        assert result.ok
        assert result.truncated is False
        assert result.data == {"value": 1}

    def test_metadata_is_preserved_when_result_is_truncated(self):
        long_text = "x" * (MAX_RESULT_CHARS + 50)
        metadata = {"diff": {"path": "a.txt", "before": "old", "after": long_text}}
        register(
            _spec("__test_meta__"),
            lambda: ToolResult.success(long_text, metadata=metadata),
        )

        result = call("__test_meta__", {})

        assert result.truncated is True
        assert result.metadata == metadata

    def test_requires_approval_metadata_and_schema_projection(self):
        spec = ToolSpec(
            name="__test_approval__",
            description="needs approval",
            parameters={"type": "object", "properties": {}},
            requires_approval=True,
        )
        register(spec, lambda: ToolResult.success({}))

        assert requires_approval("__test_approval__") is True
        assert requires_approval("count_words") is False
        assert requires_approval("NoSuchTool") is False
        schema = next(
            s for s in schemas() if s["function"]["name"] == "__test_approval__"
        )
        assert "requires_approval" not in schema["function"]


class TestCountWords:
    def test_builtin_tool_set(self):
        names = {s["function"]["name"] for s in schemas()}
        assert names == {"count_words"}
        for schema in schemas():
            assert schema["type"] == "function"
            assert schema["function"]["parameters"]["type"] == "object"
            assert "read_only" not in schema["function"]
            assert "requires_approval" not in schema["function"]

    def test_count_words_basic(self):
        result = count_words("the quick brown fox")
        assert result.ok
        assert result.data == {"count": 4}
        assert result.truncated is False

    @pytest.mark.parametrize(
        ("text", "expected"),
        [("", 0), ("   \n\t", 0), ("hello", 1), ("one   two\tthree", 3)],
    )
    def test_count_words_variants(self, text, expected):
        result = count_words(text)
        assert result.ok
        assert result.data == {"count": expected}

    def test_count_words_via_gateway(self):
        result = call("count_words", {"text": "the quick brown fox"})
        assert result.ok
        assert result.data == {"count": 4}

    def test_count_words_missing_argument(self):
        result = call("count_words", {})
        assert not result.ok
        assert result.error.startswith("参数错误:")

    def test_count_words_non_string_argument(self):
        result = call("count_words", {"text": 123})
        assert not result.ok
        assert result.error.startswith("参数错误:")
