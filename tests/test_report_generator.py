
import pytest

from analyzer.documentation_builder import (
    build_project_documentation,
)

from analyzer.documentation_policy_loader import (
    load_documentation_policy,
)

from analyzer.report_generator import generate_pdf


@pytest.fixture
def documentation(tmp_path):
    (tmp_path / "TestService.java").write_text(
        """
package com.example;

/**
 * Servicio de prueba.
 */
public class TestService {

    /**
     * Ejecuta una operación.
     *
     * @param id identificador
     * @return resultado
     * @example execute(10);
     * @ticket CRQ-12345
     * @notes Nota documental
     */
    public int execute(int id) {
        validate();
        return id;
    }

    /**
     * Valida la operación.
     */
    private void validate() {
    }
}
""",
        encoding="utf-8"
    )

    return build_project_documentation(tmp_path)


def assert_valid_pdf(path):
    assert path is not None
    assert path.is_file()
    assert path.stat().st_size > 0

    content = path.read_bytes()

    assert content.startswith(b"%PDF-")
    assert content.rstrip().endswith(b"%%EOF")


def test_generate_pdf(tmp_path, documentation):
    output = generate_pdf(
        documentation,
        output_path=tmp_path / "output.pdf"
    )

    assert_valid_pdf(output)


def test_custom_pdf(tmp_path, documentation):
    policy_path = tmp_path / "policy.yaml"

    policy_path.write_text(
        """
documentation:
  pdf:
    page_size: "LETTER"
    page_numbers: false
    headers: false
    bookmarks: false

    sections:
      dependencies: false
      git_history: false

    method_details:
      examples: false
      notes: false
""",
        encoding="utf-8"
    )

    policy = load_documentation_policy(policy_path)

    default_pdf = generate_pdf(
        documentation,
        output_path=tmp_path / "default.pdf"
    )

    custom_pdf = generate_pdf(
        documentation,
        policy=policy,
        output_path=tmp_path / "custom.pdf"
    )

    assert_valid_pdf(default_pdf)
    assert_valid_pdf(custom_pdf)

    assert default_pdf.read_bytes() != custom_pdf.read_bytes()


def test_pdf_without_index(tmp_path, documentation):
    policy = load_documentation_policy()

    policy["documentation"]["pdf"]["sections"] = {
        "index": False
    }

    output = generate_pdf(
        documentation,
        policy=policy,
        output_path=tmp_path / "without-index.pdf"
    )

    assert_valid_pdf(output)


def test_pdf_without_class_section(tmp_path, documentation):
    policy = load_documentation_policy()

    policy["documentation"]["pdf"]["sections"] = {
        "classes": False
    }

    output = generate_pdf(
        documentation,
        policy=policy,
        output_path=tmp_path / "without-classes.pdf"
    )

    assert_valid_pdf(output)


def test_pdf_special_characters(tmp_path, documentation):
    method = documentation.packages[0].classes[0].methods[0]

    method.javadoc["description"] = (
        "Ejemplo con List<String>, a < b y A & B."
    )

    method.javadoc["example"] = (
        "if (a < b) {\n"
        "    execute(a);\n"
        "}"
    )

    output = generate_pdf(
        documentation,
        output_path=tmp_path / "special-characters.pdf"
    )

    assert_valid_pdf(output)


def test_pdf_disabled(tmp_path, documentation):
    policy = load_documentation_policy()

    policy["documentation"]["formats"]["pdf"] = False

    path = tmp_path / "output.pdf"

    result = generate_pdf(
        documentation,
        policy=policy,
        output_path=path
    )

    assert result is None
    assert not path.exists()
