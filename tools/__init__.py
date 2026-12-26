"""应用层工具包：纯函数工具、工作区文件工具与工具契约网关。"""
from tools import count_words  # noqa: F401  import 即注册
from tools.workspace_tools import register_workspace_tools

__all__ = ["register_workspace_tools"]
