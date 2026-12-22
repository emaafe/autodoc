from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any
import math

import yaml


# =========================================================
# CONFIGURACION
# =========================================================


_SUPPORTED_PROVIDERS = {
    "gemini",
    "deepseek",
}

_SUPPORTED_LANGUAGES = {
    "ES",
    "EN",
}

_CUSTOM_POLICY_PATH = Path(
    ".github/autodoc/ai-policy.yaml"
)


# =========================================================
# CARGA DE POLITICAS
# =========================================================


def _get_autodoc_base_path() -> Path:
    return Path(__file__).resolve().parent.parent


def _read_policy(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise FileNotFoundError(
            f"AI policy file not found: {path}"
        )

    with path.open("r", encoding="utf-8") as file:
        policy = yaml.safe_load(file)

    if not isinstance(policy, dict):
        raise ValueError(
            f"Invalid AI policy structure: {path}"
        )

    return policy


def _merge_policies(
    base: dict[str, Any],
    custom: dict[str, Any],
    prefix: str = ""
) -> dict[str, Any]:

    result = deepcopy(base)

    for key, value in custom.items():

        full_key = f"{prefix}.{key}" if prefix else key

        if key not in result:
            raise ValueError(
                f"Unknown AI policy property: {full_key}"
            )

        if isinstance(result[key], dict):

            if not isinstance(value, dict):
                raise ValueError(
                    f"Expected mapping for: {full_key}"
                )

            result[key] = _merge_policies(
                result[key],
                value,
                full_key
            )

        else:
            result[key] = deepcopy(value)

    return result


def load_ai_policy(
    custom_policy_path: str | Path | None = None
) -> dict[str, Any]:

    default_path = (
        _get_autodoc_base_path()
        / "policy"
        / "ai-policy.yaml"
    )

    policy = _read_policy(default_path)

    if custom_policy_path is None:

        if _CUSTOM_POLICY_PATH.is_file():
            custom_policy_path = _CUSTOM_POLICY_PATH

    if custom_policy_path is not None:

        custom_policy = _read_policy(
            Path(custom_policy_path)
        )

        policy = _merge_policies(
            policy,
            custom_policy
        )

    _validate_policy(policy)

    return policy


# =========================================================
# VALIDACION DE CONFIGURACION
# =========================================================


def _validate_integer(
    name: str,
    value: Any,
    minimum: int
) -> None:

    if type(value) is not int or value < minimum:
        raise ValueError(
            f"{name} must be an integer >= {minimum}"
        )


def _validate_number(
    name: str,
    value: Any,
    minimum: float,
    maximum: float | None = None
) -> None:

    if type(value) not in (int, float):
        raise ValueError(
            f"{name} must be numeric"
        )

    if not math.isfinite(value):
        raise ValueError(
            f"{name} must be finite"
        )

    if value < minimum:
        raise ValueError(
            f"{name} must be >= {minimum}"
        )

    if maximum is not None and value > maximum:
        raise ValueError(
            f"{name} must be <= {maximum}"
        )


def _validate_policy(
    policy: dict[str, Any]
) -> None:

    ai = policy.get("ai")

    if not isinstance(ai, dict):
        raise ValueError(
            "Missing or invalid AI configuration"
        )

    provider = ai.get("provider")

    if (
        not isinstance(provider, str)
        or provider not in _SUPPORTED_PROVIDERS
    ):
        raise ValueError(
            f"Unsupported AI provider: {provider}"
        )

    language = ai.get("language")

    if (
        not isinstance(language, str)
        or language not in _SUPPORTED_LANGUAGES
    ):
        raise ValueError(
            f"Unsupported AI language: {language}. Expected ES or EN."
        )

    settings = ai.get("settings")

    if not isinstance(settings, dict):
        raise ValueError(
            "Missing or invalid AI settings"
        )

    _validate_number(
        "temperature",
        settings.get("temperature"),
        minimum=0,
        maximum=2
    )

    _validate_integer(
        "max_output_tokens",
        settings.get("max_output_tokens"),
        minimum=1
    )

    _validate_number(
        "timeout",
        settings.get("timeout"),
        minimum=1
    )

    _validate_integer(
        "max_retries",
        settings.get("max_retries"),
        minimum=0
    )

    _validate_number(
        "retry_delay",
        settings.get("retry_delay"),
        minimum=0
    )

    providers = ai.get("providers")

    if not isinstance(providers, dict):
        raise ValueError(
            "Missing AI provider configurations"
        )

    for provider_name in _SUPPORTED_PROVIDERS:

        provider_config = providers.get(provider_name)

        if not isinstance(provider_config, dict):
            raise ValueError(
                f"Missing provider configuration: {provider_name}"
            )

        model = provider_config.get("model")

        if not isinstance(model, str) or not model.strip():
            raise ValueError(
                f"Missing model for provider: {provider_name}"
            )

    thinking = providers["deepseek"].get("thinking")

    if type(thinking) is not bool:
        raise ValueError(
            "DeepSeek thinking must be boolean"
        )


# =========================================================
# CONFIGURACION EFECTIVA
# =========================================================


def get_ai_config(
    policy: dict[str, Any]
) -> dict[str, Any]:

    _validate_policy(policy)

    ai = policy["ai"]

    provider = ai["provider"]

    settings = deepcopy(
        ai["settings"]
    )

    provider_config = deepcopy(
        ai["providers"][provider]
    )

    return {
        "provider": provider,
        "language": ai["language"],
        **settings,
        **provider_config,
    }