"""工具纯函数单测:不经过 LLM,直接验证应用层与网关。"""
import pytest

from tools import add, divide, multiply, subtract
from tools.registry import call, get_schemas


class TestArithmetic:
    def test_add(self):
        result = add.add(3, 5)
        assert result.ok and result.data == 8

    def test_subtract(self):
        result = subtract.subtract(10, 4)
        assert result.ok and result.data == 6

    def test_multiply(self):
        result = multiply.multiply(3, 5)
        assert result.ok and result.data == 15

    def test_divide(self):
        result = divide.divide(10, 2)
        assert result.ok and result.data == 5.0

    def test_divide_float(self):
        result = divide.divide(1, 3)
        assert result.ok and result.data == pytest.approx(1 / 3)

    def test_negative_numbers(self):
        assert add.add(-3, 5).data == 2
        assert subtract.subtract(-3, 5).data == -8
        assert multiply.multiply(-3, 5).data == -15
        assert divide.divide(-6, 2).data == -3.0


class TestErrors:
    def test_divide_by_zero(self):
        result = divide.divide(10, 0)
        assert not result.ok
        assert "除数不能为零" in result.error

    def test_divide_zero_by_zero(self):
        result = divide.divide(0, 0)
        assert not result.ok


class TestRegistry:
    def test_get_schemas(self):
        schemas = get_schemas()
        names = {s["function"]["name"] for s in schemas}
        assert names == {"add", "subtract", "multiply", "divide"}
        for s in schemas:
            assert s["type"] == "function"
            assert s["function"]["parameters"]["type"] == "object"
            assert s["function"]["parameters"]["required"]

    def test_call_dispatch(self):
        result = call("add", {"a": 1, "b": 2})
        assert result.ok and result.data == 3

    def test_call_unknown_tool(self):
        result = call("no_such_tool", {})
        assert not result.ok
        assert "未知工具" in result.error

    def test_call_missing_argument(self):
        # 模型漏给参数 → TypeError → 网关兜底为失败结果而非抛异常
        result = call("add", {"a": 1})
        assert not result.ok
        assert "参数错误" in result.error

    def test_call_wrong_type(self):
        result = call("add", {"a": "x", "b": 1})
        assert not result.ok
