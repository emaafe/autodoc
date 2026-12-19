
from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


def _get_autodoc_base_path() -> Path:
    return Path(__file__).resolve().parent.parent


def _read_yaml(path: Path) -> dict[str, Any]:
    with open(path, "r", encoding="utf-8") as file:
        data = yaml.safe_load(file)

    if not isinstance(data, dict):
        raise ValueError(f"Invalid documentation policy: {path}")

    return data


def _deep_merge(
    base: dict[str, Any],
    override: dict[str, Any]
) -> dict[str, Any]:

    result = deepcopy(base)

    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = deepcopy(value)

    return result


def _validate_boolean_mapping(
    values: dict[str, Any],
    allowed_keys: set[str],
    path: str
) -> None:

    if not isinstance(values, dict):
        raise ValueError(f"{path} must be a mapping")

    for key, value in values.items():
        if key not in allowed_keys:
            raise ValueError(f"Unknown configuration: {path}.{key}")

        if not isinstance(value, bool):
            raise ValueError(f"{path}.{key} must be boolean")


def _validate_section_order(
    order: list[str],
    allowed_sections: set[str]
) -> None:

    if not isinstance(order, list):
        raise ValueError("section_order must be a list")

    if any(not isinstance(section, str) for section in order):
        raise ValueError("section_order must contain strings")

    if len(order) != len(set(order)):
        raise ValueError("section_order contains duplicated sections")

    for section in order:
        if section not in allowed_sections:
            raise ValueError(f"Unknown documentation section: {section}")


def _validate_policy(
    policy: dict[str, Any],
    defaults: dict[str, Any]
) -> None:

    if set(policy) != {"documentation"}:
        raise ValueError("Invalid documentation policy root")

    config = policy["documentation"]
    default_config = defaults["documentation"]

    if not isinstance(config, dict):
        raise ValueError("documentation must be a mapping")

    unknown = set(config) - set(default_config)

    if unknown:
        raise ValueError(f"Unknown documentation settings: {sorted(unknown)}")

    if config["language"] != "es":
        raise ValueError("Only Spanish is currently supported")

    groups = ("sections", "class_details", "method_details")

    for group in groups:
        _validate_boolean_mapping(
            config[group],
            set(default_config[group]),
            group
        )

    _validate_boolean_mapping(
        config["formats"],
        {"pdf", "html"},
        "formats"
    )

    allowed_sections = set(default_config["sections"])

    _validate_section_order(
        config["section_order"],
        allowed_sections
    )

    for format_name in ("pdf", "html"):
        settings = config[format_name]
        default_settings = default_config[format_name]

        if not isinstance(settings, dict):
            raise ValueError(f"{format_name} must be a mapping")

        unknown = set(settings) - set(default_settings)

        if unknown:
            raise ValueError(
                f"Unknown {format_name} settings: {sorted(unknown)}"
            )

        for group in groups:
            _validate_boolean_mapping(
                settings[group],
                set(default_config[group]),
                f"{format_name}.{group}"
            )

        _validate_section_order(
            settings["section_order"],
            allowed_sections
        )

        for key, default_value in default_settings.items():
            if isinstance(default_value, bool):
                if not isinstance(settings[key], bool):
                    raise ValueError(
                        f"{format_name}.{key} must be boolean"
                    )

    if config["pdf"]["page_size"] not in ("A4", "LETTER"):
        raise ValueError("Unsupported PDF page size")


def load_documentation_policy(
    custom_policy_path: str | Path | None = None
) -> dict[str, Any]:

    base_path = _get_autodoc_base_path()
    default_path = base_path / "policy" / "documentation-policy.yaml"

    defaults = _read_yaml(default_path)
    policy = deepcopy(defaults)

    if custom_policy_path is not None:
        custom_path = Path(custom_policy_path)

        if not custom_path.is_file():
            raise FileNotFoundError(
                f"Documentation policy not found: {custom_path}"
            )

        custom_policy = _read_yaml(custom_path)
        policy = _deep_merge(defaults, custom_policy)

    _validate_policy(policy, defaults)

    return policy


def get_format_policy(
    policy: dict[str, Any],
    format_name: str
) -> dict[str, Any]:

    if format_name not in ("pdf", "html"):
        raise ValueError(f"Unsupported format: {format_name}")

    config = policy["documentation"]
    format_config = config[format_name]

    effective = {
        "enabled": config["formats"][format_name],
        "language": config["language"],
        "sections": deepcopy(config["sections"]),
        "class_details": deepcopy(config["class_details"]),
        "method_details": deepcopy(config["method_details"]),
        "section_order": deepcopy(config["section_order"])
    }

    for group in ("sections", "class_details", "method_details"):
        effective[group] = _deep_merge(
            effective[group],
            format_config[group]
        )

    if format_config["section_order"]:
        effective["section_order"] = deepcopy(
            format_config["section_order"]
        )

    for section in config["sections"]:
        if section not in effective["section_order"]:
            effective["section_order"].append(section)

    effective["section_order"] = [
        section
        for section in effective["section_order"]
        if effective["sections"][section]
    ]

    for key, value in format_config.items():
        if key not in (
            "sections",
            "class_details",
            "method_details",
            "section_order"
        ):
            effective[key] = deepcopy(value)

    return effective
