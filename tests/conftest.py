"""测试公共配置:隔离会话目录与项目记忆文件,避免污染仓库。"""
import pytest

from helloagent import config


@pytest.fixture(autouse=True)
def isolate_config(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SESSION_DIR", str(tmp_path / "sessions"))
    monkeypatch.setattr(config, "MEMORY_FILE", "")
    monkeypatch.setattr(config, "DEEPSEEK_MODEL", "test-model")
    monkeypatch.setattr(config, "MAX_TOOL_ROUNDS", 10)
