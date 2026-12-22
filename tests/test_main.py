import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from analyzer import main as autodoc_main


@pytest.fixture
def environment(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)

    validation = Mock(return_value=[])

    documentation = Mock(return_value={
        "pdf_status": "generated",
        "html_status": "generated",
    })

    monkeypatch.setattr(
        autodoc_main, "run_validation", validation
    )

    monkeypatch.setattr(
        autodoc_main, "run_documentation", documentation
    )

    return {
        "root": tmp_path,
        "validation": validation,
        "documentation": documentation,
    }


def create_file(root: Path, relative_path: str, content: str = ""):
    path = root / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


# -------------------------
# Proyectos soportados
# -------------------------

def test_java_project(environment):
    root = environment["root"]

    create_file(
        root,
        "src/main/java/Service.java",
        "public class Service {}"
    )

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_called_once()

    assert read_json(root / "reports/execution.json") == {
        "pdf_status": "generated",
        "html_status": "generated",
    }


def test_mixed_project(environment):
    root = environment["root"]

    create_file(root, "src/main/java/Service.java")
    create_file(root, "main.py")
    create_file(root, "index.js")

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_called_once()


def test_multimodule_project(environment):
    root = environment["root"]

    create_file(root, "api/src/main/java/Controller.java")
    create_file(root, "service/src/main/java/Service.java")

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_called_once()


def test_nonstandard_java_project(environment):
    root = environment["root"]

    create_file(root, "legacy/Service.java")

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_called_once()


# -------------------------
# Proyectos no soportados
# -------------------------

@pytest.mark.parametrize("files", [
    ["main.py", "requirements.txt"],
    ["index.js", "package.json"],
    ["README.md"],
    [],
    ["src/test/java/ServiceTest.java"],
    ["target/Generated.java"],
    ["build/Generated.java"],
])
def test_unsupported_project(environment, files):
    root = environment["root"]

    for file in files:
        create_file(root, file)

    autodoc_main.main()

    environment["validation"].assert_not_called()
    environment["documentation"].assert_not_called()

    assert read_json(root / "reports/output.json") == []

    assert read_json(root / "reports/execution.json") == {
        "pdf_status": "skipped",
        "html_status": "skipped",
    }

    assert not (root / "reports/output.pdf").exists()
    assert not (root / "docs/index.html").exists()


# -------------------------
# Estados de generacion
# -------------------------

@pytest.mark.parametrize("pdf_status,html_status", [
    ("generated", "generated"),
    ("generated", "skipped"),
    ("skipped", "generated"),
    ("skipped", "skipped"),
    ("failed", "generated"),
    ("generated", "failed"),
    ("failed", "failed"),
])
def test_documentation_status(
    environment, pdf_status, html_status
):
    root = environment["root"]

    create_file(root, "src/main/java/Service.java")

    expected = {
        "pdf_status": pdf_status,
        "html_status": html_status,
    }

    environment["documentation"].return_value = expected

    autodoc_main.main()

    assert read_json(root / "reports/execution.json") == expected


# -------------------------
# Outputs de GitHub Actions
# -------------------------

def test_github_outputs(environment, monkeypatch):
    root = environment["root"]
    output_file = root / "github-output.txt"

    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

    create_file(root, "src/main/java/Service.java")

    autodoc_main.main()

    assert output_file.read_text(encoding="utf-8").splitlines() == [
        "pdf_status=generated",
        "html_status=generated",
    ]


def test_github_outputs_unsupported_project(
    environment, monkeypatch
):
    root = environment["root"]
    output_file = root / "github-output.txt"

    monkeypatch.setenv("GITHUB_OUTPUT", str(output_file))

    create_file(root, "main.py")

    autodoc_main.main()

    assert output_file.read_text(encoding="utf-8").splitlines() == [
        "pdf_status=skipped",
        "html_status=skipped",
    ]


# -------------------------
# Errores de deteccion
# -------------------------

def test_detection_error(environment, monkeypatch):
    detector = Mock(side_effect=OSError("Detection failed"))

    monkeypatch.setattr(
        autodoc_main, "find_java_files", detector
    )

    with pytest.raises(OSError, match="Detection failed"):
        autodoc_main.main()

    environment["validation"].assert_not_called()
    environment["documentation"].assert_not_called()

    assert not (
        environment["root"] / "reports/execution.json"
    ).exists()


# -------------------------
# Validacion sin metodos
# -------------------------

def test_validation_without_methods(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    monkeypatch.setattr(
        autodoc_main, "get_analyzable_files", lambda: []
    )

    ai = Mock()
    comment = Mock()

    monkeypatch.setattr(autodoc_main, "evaluate_with_ai", ai)
    monkeypatch.setattr(autodoc_main, "post_comment", comment)

    results = autodoc_main.run_validation()

    assert results == []
    assert read_json(tmp_path / "reports/output.json") == []

    ai.assert_not_called()
    comment.assert_not_called()


# -------------------------
# Generacion segun validacion
# -------------------------

@pytest.mark.parametrize("statuses", [
    ["FAIL"],
    ["PASS", "FAIL"],
    ["NEEDS REVIEW", "FAIL"],
    ["PASS", "NEEDS REVIEW", "FAIL"],
    ["FAIL", "FAIL"],
])
def test_documentation_skipped_on_fail(environment, statuses):
    root = environment["root"]

    create_file(root, "src/main/java/Service.java")

    environment["validation"].return_value = [
        {"final_status": status}
        for status in statuses
    ]

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_not_called()

    assert read_json(root / "reports/execution.json") == {
        "pdf_status": "skipped",
        "html_status": "skipped",
    }

    assert not (root / "reports/output.pdf").exists()
    assert not (root / "docs/index.html").exists()


@pytest.mark.parametrize("statuses", [
    ["PASS"],
    ["PASS", "PASS"],
    ["NEEDS REVIEW"],
    ["PASS", "NEEDS REVIEW"],
    ["NEEDS REVIEW", "NEEDS REVIEW"],
    [],
])
def test_documentation_allowed_without_fail(environment, statuses):
    root = environment["root"]

    create_file(root, "src/main/java/Service.java")

    environment["validation"].return_value = [
        {"final_status": status}
        for status in statuses
    ]

    autodoc_main.main()

    environment["validation"].assert_called_once()
    environment["documentation"].assert_called_once()

    assert read_json(root / "reports/execution.json") == {
        "pdf_status": "generated",
        "html_status": "generated",
    }
