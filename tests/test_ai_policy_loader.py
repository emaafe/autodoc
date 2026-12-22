
import pytest

from analyzer.ai_policy_loader import (
    load_ai_policy,
    get_ai_config,
)


@pytest.fixture(autouse=True)
def isolated_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_default_ai_policy():
    policy = load_ai_policy()
    config = get_ai_config(policy)

    assert config["provider"] == "deepseek"
    assert config["language"] == "ES"
    assert config["model"] == "deepseek-flash"
    assert config["temperature"] == 0
    assert config["max_output_tokens"] == 2048
    assert config["timeout"] == 60
    assert config["max_retries"] == 2
    assert config["retry_delay"] == 2
    assert config["thinking"] is False


def test_select_gemini(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  provider: gemini
""",
        encoding="utf-8"
    )

    config = get_ai_config(
        load_ai_policy(path)
    )

    assert config["provider"] == "gemini"
    assert config["language"] == "ES"
    assert config["model"] == "gemini-2.5-flash-lite"
    assert config["max_output_tokens"] == 2048
    assert "thinking" not in config


def test_custom_settings(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  settings:
    max_output_tokens: 1024
    max_retries: 0
""",
        encoding="utf-8"
    )

    config = get_ai_config(
        load_ai_policy(path)
    )

    assert config["max_output_tokens"] == 1024
    assert config["max_retries"] == 0
    assert config["timeout"] == 60
    assert config["temperature"] == 0


def test_consumer_policy_auto_detection(tmp_path):
    path = (
        tmp_path / ".github/autodoc/ai-policy.yaml"
    )

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        """
ai:
  provider: gemini
""",
        encoding="utf-8"
    )

    config = get_ai_config(
        load_ai_policy()
    )

    assert config["provider"] == "gemini"


def test_custom_model(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  providers:
    deepseek:
      model: custom-model
""",
        encoding="utf-8"
    )

    config = get_ai_config(
        load_ai_policy(path)
    )

    assert config["model"] == "custom-model"


def test_invalid_provider(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  provider: invalid-provider
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_ai_policy(path)


def test_unknown_property(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  settings:
    invalid_setting: true
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_ai_policy(path)


@pytest.mark.parametrize(
    "setting,value",
    [
        ("temperature", "-1"),
        ("temperature", "3"),
        ("temperature", "true"),
        ("max_output_tokens", "0"),
        ("max_output_tokens", "true"),
        ("max_retries", "-1"),
        ("timeout", "0"),
        ("retry_delay", "-1"),
    ]
)
def test_invalid_settings(tmp_path, setting, value):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        f"""
ai:
  settings:
    {setting}: {value}
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_ai_policy(path)


def test_invalid_thinking(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  providers:
    deepseek:
      thinking: "false"
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_ai_policy(path)


def test_missing_custom_policy(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_ai_policy(
            tmp_path / "missing.yaml"
        )


def test_default_policy_not_modified(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  provider: gemini
  settings:
    max_output_tokens: 256
""",
        encoding="utf-8"
    )

    custom = get_ai_config(
        load_ai_policy(path)
    )

    default = get_ai_config(
        load_ai_policy()
    )

    assert custom["provider"] == "gemini"
    assert custom["max_output_tokens"] == 256

    assert default["provider"] == "deepseek"
    assert default["max_output_tokens"] == 2048
    assert default["language"] == "ES"


# =========================================================
# CONFIGURACION DE IDIOMA
# =========================================================


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_supported_language(tmp_path, language):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        f"""
ai:
  language: {language}
""",
        encoding="utf-8"
    )

    config = get_ai_config(load_ai_policy(path))

    assert config["language"] == language


@pytest.mark.parametrize("language", [
    "FR",
    "PT",
    "es",
    "en",
    "Spanish",
    "English",
    "true",
    "123",
    "null",
    '""',
])
def test_invalid_language(tmp_path, language):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        f"""
ai:
  language: {language}
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError, match="Unsupported AI language"):
        load_ai_policy(path)


def test_consumer_language_auto_detection(tmp_path):
    path = tmp_path / ".github/autodoc/ai-policy.yaml"

    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        """
ai:
  language: EN
""",
        encoding="utf-8"
    )

    config = get_ai_config(load_ai_policy())

    assert config["language"] == "EN"
    assert config["provider"] == "deepseek"


@pytest.mark.parametrize("provider", ["gemini", "deepseek"])
def test_language_independent_of_provider(tmp_path, provider):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        f"""
ai:
  provider: {provider}
  language: EN
""",
        encoding="utf-8"
    )

    config = get_ai_config(load_ai_policy(path))

    assert config["provider"] == provider
    assert config["language"] == "EN"


def test_language_override_does_not_modify_default(tmp_path):
    path = tmp_path / "ai-policy.yaml"

    path.write_text(
        """
ai:
  language: EN
""",
        encoding="utf-8"
    )

    custom = get_ai_config(load_ai_policy(path))
    default = get_ai_config(load_ai_policy())

    assert custom["language"] == "EN"
    assert default["language"] == "ES"
