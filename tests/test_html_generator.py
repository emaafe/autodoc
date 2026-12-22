
from collections import Counter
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


# =========================================================
# REFERENCIAS ENTRE CLASES
# =========================================================


def create_reference_documentation(tmp_path):
    service_path = tmp_path / "CustomerService.java"

    service_path.write_text(
        """
package com.example.service;

/**
 * Servicio de clientes.
 */
public interface CustomerService {

    /**
     * Busca un cliente.
     *
     * @param id identificador
     * @return nombre del cliente
     */
    String find(Long id);
}
""",
        encoding="utf-8"
    )

    controller_path = tmp_path / "CustomerController.java"

    controller_path.write_text(
        """
package com.example.controller;

import com.example.service.CustomerService;

/**
 * Controlador de clientes.
 */
public class CustomerController {

    private CustomerService service;

    /**
     * Delega la busqueda al servicio.
     *
     * @param id identificador
     * @return nombre del cliente
     */
    public String find(Long id) {
        return service.find(id);
    }
}
""",
        encoding="utf-8"
    )

    return build_project_documentation(tmp_path)


def get_reference(documentation):
    controller = next(
        item
        for package in documentation.packages
        for item in package.classes
        if item.name == "CustomerController"
    )

    return controller.methods[0].references[0]


def parse_html(path):
    parser = DocumentationHTMLParser()

    parser.feed(
        path.read_text(encoding="utf-8")
    )

    return parser


def test_html_cross_class_reference(tmp_path):
    documentation = create_reference_documentation(tmp_path)

    reference = get_reference(documentation)

    assert reference.resolved
    assert reference.target_id

    output = generate_html(
        documentation,
        output_path=tmp_path / "references.html"
    )

    content = output.read_text(encoding="utf-8")

    assert "CustomerController" in content
    assert "CustomerService" in content

    parser = parse_html(output)

    assert len(parser.ids) == len(set(parser.ids))
    assert set(parser.links).issubset(set(parser.ids))


def test_html_resolved_reference_adds_internal_link(tmp_path):
    documentation = create_reference_documentation(tmp_path)

    reference = get_reference(documentation)

    assert reference.resolved

    resolved_output = generate_html(
        documentation,
        output_path=tmp_path / "resolved.html"
    )

    resolved_parser = parse_html(resolved_output)

    reference.resolved = False
    reference.target_id = ""

    unresolved_output = generate_html(
        documentation,
        output_path=tmp_path / "unresolved.html"
    )

    unresolved_parser = parse_html(unresolved_output)

    resolved_links = Counter(resolved_parser.links)
    unresolved_links = Counter(unresolved_parser.links)

    additional_links = resolved_links - unresolved_links

    assert sum(additional_links.values()) == 1

    assert set(additional_links).issubset(
        set(resolved_parser.ids)
    )


def test_html_unresolved_reference_has_no_internal_link(tmp_path):
    documentation = create_reference_documentation(tmp_path)

    reference = get_reference(documentation)

    reference.resolved = False
    reference.target_id = ""

    unresolved_output = generate_html(
        documentation,
        output_path=tmp_path / "unresolved.html"
    )

    unresolved_parser = parse_html(unresolved_output)

    controller = next(
        item
        for package in documentation.packages
        for item in package.classes
        if item.name == "CustomerController"
    )

    controller.methods[0].references.clear()

    no_reference_output = generate_html(
        documentation,
        output_path=tmp_path / "no-reference.html"
    )

    no_reference_parser = parse_html(no_reference_output)

    assert Counter(unresolved_parser.links) == Counter(
        no_reference_parser.links
    )


def test_html_cross_class_reference_targets_exist(tmp_path):
    documentation = create_reference_documentation(tmp_path)

    output = generate_html(
        documentation,
        output_path=tmp_path / "index.html"
    )

    parser = parse_html(output)

    assert parser.links

    for target in parser.links:
        assert target in parser.ids
