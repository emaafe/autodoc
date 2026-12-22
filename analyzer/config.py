
from __future__ import annotations

import os
from pathlib import Path

import yaml


_AUTODOC_ROOT = Path(__file__).resolve().parent.parent

_SUPPORTED_LANGUAGES_PATH = _AUTODOC_ROOT / "policy" / "supported-languages.yaml"


def _load_supported_languages() -> dict:
    with _SUPPORTED_LANGUAGES_PATH.open("r", encoding="utf-8") as file:
        config = yaml.safe_load(file)

    return config["supported_languages"]


SUPPORTED_LANGUAGES = _load_supported_languages()

JAVA_EXTENSION = SUPPORTED_LANGUAGES["java"]["extensions"][0]

PRODUCTIVE_SOURCE_PREFIX = "src/main/java/"
TEST_SOURCE_PREFIX = "src/test/java/"

ALLOWED_CHANGE_STATUSES = {"added", "modified", "renamed"}

GITHUB_API_URL = os.getenv("GITHUB_API_URL", "https://api.github.com")
