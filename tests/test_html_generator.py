
from html.parser import HTMLParser

from analyzer.documentation_builder import (
    build_project_documentation,
)

from analyzer.documentation_policy_loader import (
    load_documentation_policy,
)

from analyzer.html_generator import generate_html


class DocumentationHTMLParser(HTMLParser):

    def __init__(self):
        super().__init__()

        self.ids = []
        self.links = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)

        if "id" in attributes:
            self.ids.append(attributes["id"])

        href = attributes.get("href", "")

        if href.startswith("#"):
            self.links.append(href[1:])


def create_documentation(tmp_path):
    (tmp_path / "TestService.java").write_text(
        """
package com.example;

/**
 * Servicio de prueba.
 */
public class TestService {

    /**
     * Ejecuta una operacion.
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
     * Valida la operacion.
     */
    private void validate() {
    }
}
""",
        encoding="utf-8"
    )

    return build_project_documentation(tmp_path)


def test_generate_html(tmp_path):
    documentation = create_documentation(tmp_path)

    output = generate_html(
        documentation,
        output_path=tmp_path / "index.html"
    )

    assert output.is_file()

    content = output.read_text(encoding="utf-8")

    assert "TestService" in content
    assert "execute" in content
    assert "validate" in content
    assert "CRQ-12345" in content
    assert "execute(10);" in content
    assert 'id="search-input"' in content


def test_html_internal_links(tmp_path):
    documentation = create_documentation(tmp_path)

    output = generate_html(
        documentation,
        output_path=tmp_path / "index.html"
    )

    parser = DocumentationHTMLParser()

    parser.feed(
        output.read_text(encoding="utf-8")
    )

    assert len(parser.ids) == len(set(parser.ids))

    assert set(parser.links).issubset(
        set(parser.ids)
    )


def test_html_custom_policy(tmp_path):
    documentation = create_documentation(tmp_path)

    policy_path = tmp_path / "policy.yaml"

    policy_path.write_text(
        """
documentation:
  html:
    search: false
    sidebar: false

    sections:
      dependencies: false
      git_history: false

    method_details:
      examples: false
      notes: false
""",
        encoding="utf-8"
    )

    output = generate_html(
        documentation,
        policy=load_documentation_policy(policy_path),
        output_path=tmp_path / "custom.html"
    )

    content = output.read_text(encoding="utf-8")

    assert 'id="dependencies"' not in content
    assert 'id="git_history"' not in content
    assert 'id="search-input"' not in content
    assert '<aside class="sidebar">' not in content

    assert "execute(10);" not in content
    assert "Nota documental" not in content

    parser = DocumentationHTMLParser()
    parser.feed(content)

    assert set(parser.links).issubset(set(parser.ids))


def test_html_escapes_documentation_content(tmp_path):
    documentation = create_documentation(tmp_path)

    method = documentation.packages[0].classes[0].methods[0]

    method.javadoc["description"] = (
        "<script>alert('test')</script>"
    )

    output = generate_html(
        documentation,
        output_path=tmp_path / "index.html"
    )

    content = output.read_text(encoding="utf-8")

    assert "<script>alert('test')</script>" not in content
    assert "&lt;script&gt;" in content


def test_html_disabled(tmp_path):
    documentation = create_documentation(tmp_path)

    policy = load_documentation_policy()

    policy["documentation"]["formats"]["html"] = False

    path = tmp_path / "index.html"

    result = generate_html(
        documentation,
        policy=policy,
        output_path=path
    )

    assert result is None
    assert not path.exists()
