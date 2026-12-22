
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


# =========================================================
# INTEGRACION DE REFERENCIAS ENTRE CLASES
# =========================================================


def create_reference_project(root):
    sources = {
        "service/CustomerService.java": """
package com.example.service;

/**
 * Contrato del servicio de clientes.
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
        "service/CustomerServiceImpl.java": """
package com.example.service;

/**
 * Implementacion del servicio de clientes.
 */
public class CustomerServiceImpl implements CustomerService {

    /**
     * Busca un cliente.
     *
     * @param id identificador
     * @return nombre del cliente
     */
    public String find(Long id) {
        return "Customer";
    }
}
""",
        "controller/CustomerController.java": """
package com.example.controller;

import com.example.service.CustomerService;

/**
 * Controlador de clientes.
 */
public class CustomerController {

    private final CustomerService service;

    public CustomerController(CustomerService service) {
        this.service = service;
    }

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
    }

    source_root = root / "src/main/java/com/example"

    for relative_path, source in sources.items():
        path = source_root / relative_path

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        path.write_text(
            source,
            encoding="utf-8"
        )


def test_cross_package_reference_integration(tmp_path):
    create_reference_project(tmp_path)

    documentation = build_project_documentation(tmp_path)

    classes = {
        item.qualified_name: item
        for package in documentation.packages
        for item in package.classes
    }

    controller = classes[
        "com.example.controller.CustomerController"
    ]

    service = classes[
        "com.example.service.CustomerService"
    ]

    implementation = classes[
        "com.example.service.CustomerServiceImpl"
    ]

    caller = next(
        method
        for method in controller.methods
        if method.name == "find"
    )

    target = service.methods[0]

    reference = caller.references[0]

    assert reference.resolved
    assert reference.target_id == target.id

    assert reference.target_id != (
        implementation.methods[0].id
    )

    assert reference.qualifier == "service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]

    statistics = get_documentation_statistics(documentation)

    assert statistics["packages"] == 2
    assert statistics["classes"] == 2
    assert statistics["interfaces"] == 1
    assert statistics["references"] == 1
    assert statistics["resolved_references"] == 1
    assert statistics["unresolved_references"] == 0


def test_resolved_reference_serialization(tmp_path):
    create_reference_project(tmp_path)

    documentation = build_project_documentation(tmp_path)

    output = save_project_documentation(
        documentation,
        tmp_path / "reports/documentation.json"
    )

    data = json.loads(
        output.read_text(encoding="utf-8")
    )

    classes = {
        item["qualified_name"]: item
        for package in data["packages"]
        for item in package["classes"]
    }

    controller = classes[
        "com.example.controller.CustomerController"
    ]

    service = classes[
        "com.example.service.CustomerService"
    ]

    caller = next(
        method
        for method in controller["methods"]
        if method["name"] == "find"
    )

    reference = caller["references"][0]

    assert reference["resolved"] is True
    assert reference["target_id"] == service["methods"][0]["id"]

    assert reference["qualifier_type"] == "CustomerService"
    assert reference["argument_types"] == ["Long"]

    assert controller["fields"] == {
        "service": "CustomerService"
    }

    assert controller["imports"] == [
        "com.example.service.CustomerService"
    ]


def test_reference_target_ids_exist(tmp_path):
    create_reference_project(tmp_path)

    documentation = build_project_documentation(tmp_path)

    methods = [
        method
        for package in documentation.packages
        for documented_class in package.classes
        for method in documented_class.methods
    ]

    method_ids = {
        method.id
        for method in methods
    }

    assert len(method_ids) == len(methods)

    references = [
        reference
        for method in methods
        for reference in method.references
    ]

    assert references

    for reference in references:
        if reference.resolved:
            assert reference.target_id in method_ids
        else:
            assert reference.target_id == ""
