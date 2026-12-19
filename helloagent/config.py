"""全局配置:从环境变量 / .env 读取,带默认值。"""
import os

from dotenv import load_dotenv

load_dotenv()  # 项目根目录的 .env 存在则加载,不存在则忽略

# DeepSeek API(必填:API Key;其余有默认值)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-flash")

# 关闭思考模式(1=关闭,0=打开):保证工具调用以结构化形式输出
DEEPSEEK_DISABLE_THINKING = os.getenv("DEEPSEEK_DISABLE_THINKING", "1") == "1"
DEEPSEEK_TEMPERATURE = float(os.getenv("DEEPSEEK_TEMPERATURE", "0.7"))
DEEPSEEK_MAX_TOKENS = int(os.getenv("DEEPSEEK_MAX_TOKENS", "2048"))

# Agent 循环护栏:单次请求内工具调用最大轮数
MAX_TOOL_ROUNDS = int(os.getenv("MAX_TOOL_ROUNDS", "10"))

# 会话存储目录(相对当前工作目录)
SESSION_DIR = os.getenv("HELLOAGENT_SESSION_DIR", ".helloagent/sessions")

# 项目记忆文件名(相对当前工作目录;空字符串表示不加载)
MEMORY_FILE = os.getenv("HELLOAGENT_MEMORY_FILE", "CLAUDE.md")
