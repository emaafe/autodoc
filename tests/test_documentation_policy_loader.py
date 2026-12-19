
import pytest

from analyzer.documentation_policy_loader import (
    load_documentation_policy,
    get_format_policy,
)


def test_default_documentation_policy():
    policy = load_documentation_policy()

    for format_name in ("pdf", "html"):
        config = get_format_policy(policy, format_name)

        assert config["enabled"]
        assert all(config["sections"].values())
        assert all(config["class_details"].values())
        assert all(config["method_details"].values())
        assert len(config["section_order"]) == 10


def test_custom_documentation_policy(tmp_path):
    path = tmp_path / "documentation-policy.yaml"

    path.write_text(
        """
documentation:
  sections:
    dependencies: false

  pdf:
    sections:
      git_history: false

    method_details:
      examples: false

  html:
    search: false
""",
        encoding="utf-8"
    )

    policy = load_documentation_policy(path)

    pdf = get_format_policy(policy, "pdf")
    html = get_format_policy(policy, "html")

    assert not pdf["sections"]["dependencies"]
    assert not html["sections"]["dependencies"]

    assert not pdf["sections"]["git_history"]
    assert html["sections"]["git_history"]

    assert not pdf["method_details"]["examples"]
    assert html["method_details"]["examples"]

    assert not html["search"]

    assert pdf["sections"]["cover"]
    assert html["sections"]["cover"]

    assert "dependencies" not in pdf["section_order"]
    assert "dependencies" not in html["section_order"]
    assert "git_history" not in pdf["section_order"]


def test_custom_section_order(tmp_path):
    path = tmp_path / "documentation-policy.yaml"

    path.write_text(
        """
documentation:
  section_order:
    - project_information
    - cover
""",
        encoding="utf-8"
    )

    config = get_format_policy(
        load_documentation_policy(path),
        "html"
    )

    assert config["section_order"][:2] == [
        "project_information",
        "cover"
    ]

    assert len(config["section_order"]) == 10


def test_disabled_format(tmp_path):
    path = tmp_path / "documentation-policy.yaml"

    path.write_text(
        """
documentation:
  formats:
    pdf: false
""",
        encoding="utf-8"
    )

    policy = load_documentation_policy(path)

    assert not get_format_policy(policy, "pdf")["enabled"]
    assert get_format_policy(policy, "html")["enabled"]


def test_unknown_configuration(tmp_path):
    path = tmp_path / "documentation-policy.yaml"

    path.write_text(
        """
documentation:
  sections:
    invalid_section: true
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_documentation_policy(path)


def test_duplicate_sections(tmp_path):
    path = tmp_path / "documentation-policy.yaml"

    path.write_text(
        """
documentation:
  section_order:
    - cover
    - cover
""",
        encoding="utf-8"
    )

    with pytest.raises(ValueError):
        load_documentation_policy(path)


def test_missing_policy(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_documentation_policy(
            tmp_path / "missing.yaml"
        )
