"""配置单测：验证默认值、环境变量覆盖与非法配置报错。"""
import pytest

from helloagent.config import ConfigError, Settings, load_settings


def test_defaults_with_api_key():
    settings = load_settings({"DEEPSEEK_API_KEY": "sk-test"})
    assert settings == Settings(api_key="sk-test")


def test_env_overrides_and_parsing():
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "  sk-test  ",
            "DEEPSEEK_BASE_URL": "https://example.test/v1",
            "DEEPSEEK_MODEL": "test-model",
            "DEEPSEEK_DISABLE_THINKING": "off",
            "DEEPSEEK_TEMPERATURE": "0.2",
            "DEEPSEEK_MAX_TOKENS": "1024",
            "MAX_TOOL_ROUNDS": "3",
        }
    )
    assert settings.api_key == "sk-test"
    assert settings.base_url == "https://example.test/v1"
    assert settings.model == "test-model"
    assert settings.disable_thinking is False
    assert settings.temperature == 0.2
    assert settings.max_tokens == 1024
    assert settings.max_tool_rounds == 3


@pytest.mark.parametrize("value", ["1", "true", "yes", "on", "TRUE"])
def test_thinking_disabled_true_values(value):
    settings = load_settings(
        {"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_DISABLE_THINKING": value}
    )
    assert settings.disable_thinking is True


@pytest.mark.parametrize("value", ["0", "false", "no", "off", "OFF"])
def test_thinking_disabled_false_values(value):
    settings = load_settings(
        {"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_DISABLE_THINKING": value}
    )
    assert settings.disable_thinking is False


def test_missing_api_key_raises():
    with pytest.raises(ConfigError, match="DEEPSEEK_API_KEY"):
        load_settings({})
    with pytest.raises(ConfigError, match="DEEPSEEK_API_KEY"):
        load_settings({"DEEPSEEK_API_KEY": "   "})


def test_blank_optional_values_fall_back_to_defaults():
    settings = load_settings(
        {
            "DEEPSEEK_API_KEY": "sk-test",
            "DEEPSEEK_BASE_URL": " ",
            "DEEPSEEK_MODEL": "",
            "MAX_TOOL_ROUNDS": " ",
        }
    )
    assert settings.base_url == "https://api.deepseek.com"
    assert settings.model == "deepseek-flash"
    assert settings.max_tool_rounds == 10


def test_invalid_values_raise_config_error():
    with pytest.raises(ConfigError, match="DEEPSEEK_DISABLE_THINKING"):
        load_settings(
            {"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_DISABLE_THINKING": "maybe"}
        )
    with pytest.raises(ConfigError, match="DEEPSEEK_TEMPERATURE"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_TEMPERATURE": "hot"})
    with pytest.raises(ConfigError, match="DEEPSEEK_TEMPERATURE"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_TEMPERATURE": "-0.1"})
    with pytest.raises(ConfigError, match="DEEPSEEK_MAX_TOKENS"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "DEEPSEEK_MAX_TOKENS": "0"})
    with pytest.raises(ConfigError, match="MAX_TOOL_ROUNDS"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "MAX_TOOL_ROUNDS": "ten"})
