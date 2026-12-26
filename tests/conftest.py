"""测试全局夹具：隔离工具注册表，避免文件工具注册跨测试污染。"""
import pytest

from tools import registry as registry_module


@pytest.fixture(autouse=True)
def restore_tool_registry():
    before = dict(registry_module._registry)
    yield
    registry_module._registry.clear()
    registry_module._registry.update(before)
