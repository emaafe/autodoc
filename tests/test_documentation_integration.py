
import pytest

from analyzer import main as autodoc_main


@pytest.fixture
def consumer_project(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    monkeypatch.delenv(
        "GITHUB_OUTPUT",
        raising=False
    )

    (tmp_path / "TestService.java").write_text(
        """
package com.example;

/**
 * Servicio de prueba.
 */
public class TestService {

    /**
     * Ejecuta una operacion.
     */
    public void execute() {
    }
}
""",
        encoding="utf-8"
    )

    return tmp_path


def write_custom_policy(root, content):
    path = (
        root / ".github/autodoc/documentation-policy.yaml"
    )

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        content,
        encoding="utf-8"
    )


def test_documentation_integration(consumer_project):
    result = autodoc_main.run_documentation()

    assert result == {
        "pdf_status": "generated",
        "html_status": "generated"
    }

    assert (
        consumer_project / "reports/output.pdf"
    ).is_file()

    assert (
        consumer_project / "docs/index.html"
    ).is_file()

    assert not (
        consumer_project / "reports/output.json"
    ).exists()


def test_documentation_with_pdf_disabled(consumer_project):
    write_custom_policy(
        consumer_project,
        """
documentation:
  formats:
    pdf: false
"""
    )

    result = autodoc_main.run_documentation()

    assert result["pdf_status"] == "skipped"
    assert result["html_status"] == "generated"

    assert not (
        consumer_project / "reports/output.pdf"
    ).exists()

    assert (
        consumer_project / "docs/index.html"
    ).is_file()


def test_documentation_with_html_disabled(consumer_project):
    write_custom_policy(
        consumer_project,
        """
documentation:
  formats:
    html: false
"""
    )

    result = autodoc_main.run_documentation()

    assert result["pdf_status"] == "generated"
    assert result["html_status"] == "skipped"


def test_both_formats_disabled(consumer_project, monkeypatch):
    write_custom_policy(
        consumer_project,
        """
documentation:
  formats:
    pdf: false
    html: false
"""
    )

    def unexpected_builder(*args, **kwargs):
        pytest.fail("Documentation builder should not run")

    monkeypatch.setattr(
        autodoc_main,
        "build_project_documentation",
        unexpected_builder
    )

    result = autodoc_main.run_documentation()

    assert result == {
        "pdf_status": "skipped",
        "html_status": "skipped"
    }


def test_pdf_failure_isolation(consumer_project, monkeypatch):
    def fail_pdf(*args, **kwargs):
        raise RuntimeError("Simulated PDF error")

    monkeypatch.setattr(
        autodoc_main,
        "generate_pdf",
        fail_pdf
    )

    result = autodoc_main.run_documentation()

    assert result["pdf_status"] == "failed"
    assert result["html_status"] == "generated"


def test_html_failure_isolation(consumer_project, monkeypatch):
    def fail_html(*args, **kwargs):
        raise RuntimeError("Simulated HTML error")

    monkeypatch.setattr(
        autodoc_main,
        "generate_html",
        fail_html
    )

    result = autodoc_main.run_documentation()

    assert result["pdf_status"] == "generated"
    assert result["html_status"] == "failed"


def test_invalid_documentation_policy(consumer_project):
    write_custom_policy(
        consumer_project,
        """
documentation:
  sections:
    invalid_section: true
"""
    )

    result = autodoc_main.run_documentation()

    assert result == {
        "pdf_status": "failed",
        "html_status": "failed"
    }


def test_documentation_builder_called_once(
    consumer_project,
    monkeypatch
):
    original_builder = autodoc_main.build_project_documentation

    calls = []

    def tracked_builder(*args, **kwargs):
        calls.append(True)

        return original_builder(*args, **kwargs)

    monkeypatch.setattr(
        autodoc_main,
        "build_project_documentation",
        tracked_builder
    )

    result = autodoc_main.run_documentation()

    assert len(calls) == 1
    assert result["pdf_status"] == "generated"
    assert result["html_status"] == "generated"


def test_github_output(tmp_path, monkeypatch):
    output = tmp_path / "github-output.txt"

    monkeypatch.setenv(
        "GITHUB_OUTPUT",
        str(output)
    )

    autodoc_main._publish_documentation_outputs({
        "pdf_status": "generated",
        "html_status": "skipped"
    })

    assert output.read_text(encoding="utf-8").splitlines() == [
        "pdf_status=generated",
        "html_status=skipped"
    ]


def test_main_execution_order(monkeypatch):
    calls = []

    def validation():
        calls.append("validation")

    def documentation():
        calls.append("documentation")

        return {
            "pdf_status": "generated",
            "html_status": "generated"
        }

    def publish(results):
        calls.append("publish")

    monkeypatch.setattr(
        autodoc_main,
        "run_validation",
        validation
    )

    monkeypatch.setattr(
        autodoc_main,
        "run_documentation",
        documentation
    )

    monkeypatch.setattr(
        autodoc_main,
        "_publish_documentation_outputs",
        publish
    )

    autodoc_main.main()

    assert calls == [
        "validation",
        "documentation",
        "publish"
    ]
