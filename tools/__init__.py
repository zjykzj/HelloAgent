"""工具包对外接口。

- 契约类型:ToolSpec / ToolResult(tools.spec)
- 网关接口:register / get_schemas / call(tools.registry)
- 内置工具:导入即注册(每个工具文件 import 时自注册)

新增工具:仿照 add.py 新建文件(函数 + TOOL 契约 + register),在此 import 即可。
"""
from tools.registry import call, get_schemas, register  # noqa: F401
from tools.spec import ToolResult, ToolSpec  # noqa: F401

# 导入即注册
from tools import add, divide, multiply, subtract  # noqa: F401
