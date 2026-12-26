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
    max_rounds: int = 10


def _get(env: Mapping[str, str], name: str, default: str) -> str:
    value = env.get(name)
    if value is None or not value.strip():
        return default
    return value.strip()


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
        max_rounds=_parse_positive_int(env, "MAX_ROUNDS", 10),
    )
