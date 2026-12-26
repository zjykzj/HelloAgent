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
            "MAX_ROUNDS": "3",
        }
    )
    assert settings.api_key == "sk-test"
    assert settings.base_url == "https://example.test/v1"
    assert settings.model == "test-model"
    assert settings.max_rounds == 3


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
            "MAX_ROUNDS": " ",
        }
    )
    assert settings.base_url == "https://api.deepseek.com"
    assert settings.model == "deepseek-flash"
    assert settings.max_rounds == 10


@pytest.mark.parametrize("value", ["ten", "0", "-1"])
def test_invalid_max_rounds_raises_config_error(value):
    with pytest.raises(ConfigError, match="MAX_ROUNDS"):
        load_settings({"DEEPSEEK_API_KEY": "sk-test", "MAX_ROUNDS": value})
