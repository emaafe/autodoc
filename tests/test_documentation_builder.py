
import json

from analyzer.java_extractor import extract_classes_from_source
from analyzer.project_extractor import group_classes_by_package

from analyzer.documentation_builder import (
    build_project_documentation,
    classify_project_components,
    get_documentation_statistics,
    save_project_documentation,
)


def test_spring_component_classification():
    source = """
@RestController class Api {}
@Service class Business {}
@Repository class Data {}
@Entity class Customer {}
interface Contract {}
abstract class Base {}
enum Status { ACTIVE }
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    classify_project_components(
        packages,
        {"Spring Boot", "Jakarta Persistence"}
    )

    result = {
        item.name: item.component_type
        for item in classes
    }

    assert result == {
        "Api": "REST Controller",
        "Business": "Service",
        "Data": "Repository",
        "Customer": "Entity",
        "Contract": "Interface",
        "Base": "Abstract Class",
        "Status": "Enum"
    }


def test_conventional_java_classification():
    source = """
class Service {}
interface Contract {}
abstract class Base {}
enum Status { ACTIVE }
"""

    classes = extract_classes_from_source(source)
    packages = group_classes_by_package(classes)

    classify_project_components(packages, {"Java"})

    result = {
        item.name: item.component_type
        for item in classes
    }

    assert result == {
        "Service": "Class",
        "Contract": "Interface",
        "Base": "Abstract Class",
        "Status": "Enum"
    }


def test_build_project_documentation(tmp_path):
    source_path = (
        tmp_path / "src/main/java/com/example"
    )

    source_path.mkdir(
        parents=True,
        exist_ok=True
    )

    (tmp_path / "README.md").write_text(
        "# Test Project\n\n"
        "Proyecto de prueba del modelo documental.",
        encoding="utf-8"
    )

    (source_path / "TestService.java").write_text(
        """
package com.example;

/**
 * Servicio de prueba.
 *
 * @author Autor de Prueba
 */
public class TestService {

    /**
     * Ejecuta una operacion.
     */
    public void execute() {
        validate();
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

    (source_path / "Customer.java").write_text(
        """
package com.example;

/**
 * Representa un cliente.
 */
public class Customer {
}
""",
        encoding="utf-8"
    )

    documentation = build_project_documentation(tmp_path)

    statistics = get_documentation_statistics(documentation)

    assert statistics["packages"] == 1
    assert statistics["classes"] == 2
    assert statistics["methods"] == 2
    assert statistics["references"] == 1
    assert statistics["resolved_references"] == 1

    classes = {
        item.name: item
        for package in documentation.packages
        for item in package.classes
    }

    service = classes["TestService"]

    assert service.description == "Servicio de prueba."
    assert service.declared_author == "Autor de Prueba"
    assert classes["Customer"].methods == []

    methods = {
        method.name: method
        for method in service.methods
    }

    assert methods["execute"].javadoc["exists"]

    assert methods["execute"].references[0].target_id == (
        methods["validate"].id
    )

    assert documentation.metadata.description == (
        "Proyecto de prueba del modelo documental."
    )

    output = save_project_documentation(
        documentation,
        tmp_path / "reports/documentation.json"
    )

    data = json.loads(
        output.read_text(encoding="utf-8")
    )

    assert len(data["packages"]) == 1
    assert not documentation.history.complete
