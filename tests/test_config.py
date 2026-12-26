"""配置单测：验证默认值、环境变量覆盖、工作区校验与非法配置报错。"""
from pathlib import Path

import pytest

from helloagent.config import (
    ConfigError,
    Settings,
    default_session_dir,
    load_settings,
)


def test_defaults_with_api_key():
    settings = load_settings({"DEEPSEEK_API_KEY": "sk-test"})
    assert settings == Settings(api_key="sk-test")
    assert settings.workspace_root == Path.cwd().resolve()
    assert settings.session_dir == default_session_dir()
    assert settings.context_tokens == 32000


def test_env_overrides_and_parsing(tmp_path):
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "  sk-test  ",
            "DEEPSEEK_BASE_URL": "https://example.test/v1",
            "DEEPSEEK_MODEL": "test-model",
            "MAX_ROUNDS": "3",
            "HELLOAGENT_WORKSPACE": str(tmp_path),
        }
    )
    assert settings.api_key == "sk-test"
    assert settings.base_url == "https://example.test/v1"
    assert settings.model == "test-model"
    assert settings.max_rounds == 3
    assert settings.workspace_root == tmp_path.resolve()


def test_explicit_workspace_overrides_env(tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "HELLOAGENT_WORKSPACE": str(other),
        },
        workspace=tmp_path,
    )
    assert settings.workspace_root == tmp_path.resolve()


def test_relative_workspace_is_resolved(tmp_path, monkeypatch):
    nested = tmp_path / "workspace"
    nested.mkdir()
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        {"DEEPSEEK_API_KEY": "sk-test"}, workspace="workspace"
    )
    assert settings.workspace_root == nested.resolve()


def test_blank_workspace_env_falls_back_to_cwd(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        {"DEEPSEEK_API_KEY": "sk-test", "HELLOAGENT_WORKSPACE": "   "}
    )
    assert settings.workspace_root == tmp_path.resolve()


def test_missing_workspace_directory_raises(tmp_path):
    missing = tmp_path / "missing"
    with pytest.raises(ConfigError, match="工作区"):
        load_settings(
            {"DEEPSEEK_API_KEY": "sk-test"}, workspace=missing
        )


def test_workspace_file_instead_of_directory_raises(tmp_path):
    file_path = tmp_path / "file.txt"
    file_path.write_text("x", encoding="utf-8")
    with pytest.raises(ConfigError, match="工作区"):
        load_settings(
            {"DEEPSEEK_API_KEY": "sk-test"}, workspace=file_path
        )


def test_missing_api_key_raises():
    with pytest.raises(ConfigError, match="DEEPSEEK_API_KEY"):
        load_settings({})
    with pytest.raises(ConfigError, match="DEEPSEEK_API_KEY"):
        load_settings({"DEEPSEEK_API_KEY": "   "})


def test_blank_optional_values_fall_back_to_defaults(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "DEEPSEEK_BASE_URL": " ",
            "DEEPSEEK_MODEL": "",
            "MAX_ROUNDS": " ",
        }
    )
    assert settings.base_url == "https://api.deepseek.com"
    assert settings.model == "deepseek-flash"
    assert settings.max_rounds == 10
    assert settings.workspace_root == tmp_path.resolve()


@pytest.mark.parametrize("value", ["ten", "0", "-1"])
def test_invalid_max_rounds_raises_config_error(value):
    with pytest.raises(ConfigError, match="MAX_ROUNDS"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "MAX_ROUNDS": value})


def test_session_dir_and_context_tokens_overrides(tmp_path):
    session_dir = tmp_path / "sessions"
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "HELLOAGENT_SESSION_DIR": str(session_dir),
            "HELLOAGENT_CONTEXT_TOKENS": "4096",
        }
    )
    assert settings.session_dir == session_dir.resolve()
    assert settings.context_tokens == 4096


def test_relative_and_blank_session_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    relative = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "HELLOAGENT_SESSION_DIR": "state/sessions",
        }
    )
    assert relative.session_dir == (tmp_path / "state" / "sessions").resolve()
    blank = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "HELLOAGENT_SESSION_DIR": "   ",
            "HELLOAGENT_CONTEXT_TOKENS": " ",
        }
    )
    assert blank.session_dir == default_session_dir()
    assert blank.context_tokens == 32000


def test_session_dir_file_raises_config_error(tmp_path):
    session_file = tmp_path / "sessions-file"
    session_file.write_text("x", encoding="utf-8")
    with pytest.raises(ConfigError, match="会话目录"):
        load_settings(
            {
                "DEEPSEEK_API_KEY": "sk-test",
                "HELLOAGENT_SESSION_DIR": str(session_file),
            }
        )


@pytest.mark.parametrize("value", ["ten", "0", "-1"])
def test_invalid_context_tokens_raises_config_error(value):
    with pytest.raises(ConfigError, match="HELLOAGENT_CONTEXT_TOKENS"):
        load_settings(
            {
                "DEEPSEEK_API_KEY": "sk-test",
                "HELLOAGENT_CONTEXT_TOKENS": value,
            }
        )
