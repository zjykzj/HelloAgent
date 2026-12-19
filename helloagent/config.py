"""配置读取：从环境变量 / .env 加载并校验 v1.0 运行参数。"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Mapping

from dotenv import load_dotenv


class ConfigError(ValueError):
    """配置缺失或格式非法。"""


@dataclass(frozen=True)
class Settings:
    """HelloAgent 运行配置。"""

    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    disable_thinking: bool = True
    temperature: float = 0.7
    max_tokens: int = 2048
    max_tool_rounds: int = 10


_TRUE_VALUES = {"1", "true", "yes", "on"}
_FALSE_VALUES = {"0", "false", "no", "off"}


def _get(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()


def _parse_bool(env: Mapping[str, str], name: str, default: bool) -> bool:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    value = raw.strip().lower()
    if value in _TRUE_VALUES:
        return True
    if value in _FALSE_VALUES:
        return False
    raise ConfigError(
        f"{name} 取值非法：{raw!r}，应为 1/0、true/false、yes/no 或 on/off。"
    )


def _parse_float(env: Mapping[str, str], name: str, default: float) -> float:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} 必须是数字：{raw!r}") from exc
    if value < 0:
        raise ConfigError(f"{name} 必须大于等于 0：{raw!r}")
    return value


def _parse_positive_int(env: Mapping[str, str], name: str, default: int) -> int:
    raw = env.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise ConfigError(f"{name} 必须是整数：{raw!r}") from exc
    if value <= 0:
        raise ConfigError(f"{name} 必须是正整数：{raw!r}")
    return value


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    """加载并校验配置；env 为空时先加载 .env，再读取环境变量。"""
    if env is None:
        load_dotenv()
        env = os.environ

    api_key = (env.get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        raise ConfigError("缺少 DEEPSEEK_API_KEY，请在 .env 或环境变量中配置。")

    return Settings(
        api_key=api_key,
        base_url=_get(env, "DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=_get(env, "DEEPSEEK_MODEL", "deepseek-flash"),
        disable_thinking=_parse_bool(env, "DEEPSEEK_DISABLE_THINKING", True),
        temperature=_parse_float(env, "DEEPSEEK_TEMPERATURE", 0.7),
        max_tokens=_parse_positive_int(env, "DEEPSEEK_MAX_TOKENS", 2048),
        max_tool_rounds=_parse_positive_int(env, "MAX_TOOL_ROUNDS", 10),
    )
