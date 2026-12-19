"""工具包对外接口。

- 契约类型:ToolSpec / ToolResult(tools.spec)
- 网关接口:register / get_schemas / get_spec / call(tools.registry)
- 内置工具:导入即注册(每个工具文件 import 时自注册)

新增工具:仿照 read.py 新建文件(函数 + TOOL 契约 + register),在此 import 即可。
"""
from tools.registry import call, get_schemas, get_spec, register  # noqa: F401
from tools.spec import ToolResult, ToolSpec  # noqa: F401

# 导入即注册
from tools import bash, edit, glob, grep, read, write  # noqa: F401
