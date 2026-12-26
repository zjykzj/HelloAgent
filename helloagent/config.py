"""配置读取：从环境变量 / .env 加载并校验 v3.0 运行参数。"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from dotenv import load_dotenv

DEFAULT_CONTEXT_TOKENS = 32000


class ConfigError(ValueError):
    """配置缺失或格式非法。"""


def default_session_dir() -> Path:
    """返回默认会话目录的绝对路径。"""
    return (Path.home() / ".helloagent" / "sessions").resolve()


@dataclass(frozen=True)
class Settings:
    """HelloAgent 运行配置。"""

    api_key: str
    base_url: str = "https://api.deepseek.com"
    model: str = "deepseek-flash"
    max_rounds: int = 10
    workspace_root: Path = field(
        default_factory=lambda: Path.cwd().resolve()
    )
    session_dir: Path = field(default_factory=default_session_dir)
    context_tokens: int = DEFAULT_CONTEXT_TOKENS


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


def _resolve_workspace_root(raw: object) -> Path:
    if raw is None or not str(raw).strip():
        path = Path.cwd()
    else:
        path = Path(str(raw).strip()).expanduser()
    try:
        if not path.exists():
            raise ConfigError(f"工作区目录不存在: {path}")
        if not path.is_dir():
            raise ConfigError(f"工作区路径不是目录: {path}")
        return path.resolve()
    except OSError as exc:
        raise ConfigError(f"工作区路径无效: {path}") from exc


def _resolve_session_dir(raw: object) -> Path:
    if raw is None or not str(raw).strip():
        return default_session_dir()
    path = Path(str(raw).strip()).expanduser()
    try:
        if path.exists() and not path.is_dir():
            raise ConfigError(f"会话目录不是目录: {path}")
        return path.resolve()
    except OSError as exc:
        raise ConfigError(f"会话目录路径无效: {path}") from exc


def load_settings(
    env: Mapping[str, str] | None = None,
    *,
    workspace: str | Path | None = None,
) -> Settings:
    """加载并校验配置；env 为空时先加载 .env，再读取环境变量。"""
    if env is None:
        load_dotenv()
        env = os.environ

    api_key = (env.get("DEEPSEEK_API_KEY") or "").strip()
    if not api_key:
        raise ConfigError("缺少 DEEPSEEK_API_KEY，请在 .env 或环境变量中配置。")

    raw_workspace = (
        workspace
        if workspace is not None
        else env.get("HELLOAGENT_WORKSPACE")
    )
    return Settings(
        api_key=api_key,
        base_url=_get(env, "DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        model=_get(env, "DEEPSEEK_MODEL", "deepseek-flash"),
        max_rounds=_parse_positive_int(env, "MAX_ROUNDS", 10),
        workspace_root=_resolve_workspace_root(raw_workspace),
        session_dir=_resolve_session_dir(env.get("HELLOAGENT_SESSION_DIR")),
        context_tokens=_parse_positive_int(
            env, "HELLOAGENT_CONTEXT_TOKENS", DEFAULT_CONTEXT_TOKENS
        ),
    )
