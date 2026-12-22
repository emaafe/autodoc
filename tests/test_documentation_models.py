
from analyzer.documentation_models import (
    ProjectDocumentation,
    ProjectMetadata,
    DocumentedPackage,
    DocumentedClass,
    DocumentedMethod,
    MethodReference,
    Dependency,
    Technology,
)


def test_empty_documentation_model():
    documentation = ProjectDocumentation(
        metadata=ProjectMetadata(name="Test AutoDoc")
    )

    data = documentation.to_dict()

    assert data["metadata"]["name"] == "Test AutoDoc"
    assert data["packages"] == []
    assert data["warnings"] == []
    assert data["history"]["complete"] is False


def test_documentation_model_serialization():
    method = DocumentedMethod(
        id="method-1",
        name="execute",
        signature="public void execute()",
        references=[
            MethodReference(name="validate")
        ]
    )

    documented_class = DocumentedClass(
        id="class-1",
        name="TestService",
        qualified_name="com.example.TestService",
        package_name="com.example",
        file_path="TestService.java",
        methods=[method]
    )

    documentation = ProjectDocumentation(
        metadata=ProjectMetadata(
            name="Test Project",
            technologies=[Technology(name="Java")],
            dependencies=[Dependency(name="example-library")]
        ),
        packages=[
            DocumentedPackage(
                name="com.example",
                classes=[documented_class]
            )
        ]
    )

    data = documentation.to_dict()

    assert data["metadata"]["technologies"][0]["name"] == "Java"
    assert data["metadata"]["dependencies"][0]["name"] == "example-library"

    result = data["packages"][0]["classes"][0]["methods"][0]

    assert result["name"] == "execute"
    assert result["references"][0]["name"] == "validate"
    assert result["references"][0]["resolved"] is False


def test_documentation_models_independent_defaults():
    first = ProjectDocumentation(
        metadata=ProjectMetadata(name="First")
    )

    second = ProjectDocumentation(
        metadata=ProjectMetadata(name="Second")
    )

    first.warnings.append("Test warning")

    assert second.warnings == []


# =========================================================
# INFORMACION PARA RESOLUCION DE REFERENCIAS
# =========================================================


def create_class(name="CustomerController"):
    return DocumentedClass(
        id=f"class-{name}",
        name=name,
        qualified_name=f"com.example.{name}",
        package_name="com.example",
        file_path=f"{name}.java"
    )


def test_reference_type_defaults():
    reference = MethodReference(name="find")

    assert reference.qualifier_type == ""
    assert reference.qualifier_kind == ""
    assert reference.argument_types == []
    assert reference.target_id == ""
    assert reference.resolved is False


def test_reference_type_information():
    reference = MethodReference(
        name="find",
        qualifier="service",
        qualifier_type="CustomerService",
        qualifier_kind="instance",
        argument_count=1,
        argument_types=["Long"]
    )

    assert reference.qualifier == "service"
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_count == 1
    assert reference.argument_types == ["Long"]


def test_class_type_information_defaults():
    documented_class = create_class()

    assert documented_class.imports == []
    assert documented_class.static_imports == []
    assert documented_class.fields == {}


def test_class_type_information():
    documented_class = create_class()

    documented_class.imports = [
        "com.example.service.CustomerService",
        "java.util.*"
    ]

    documented_class.static_imports = [
        "com.example.util.CustomerValidator.validate"
    ]

    documented_class.fields = {
        "service": "CustomerService",
        "customers": "List<Customer>"
    }

    assert documented_class.imports == [
        "com.example.service.CustomerService",
        "java.util.*"
    ]

    assert documented_class.static_imports == [
        "com.example.util.CustomerValidator.validate"
    ]

    assert documented_class.fields["service"] == "CustomerService"
    assert documented_class.fields["customers"] == "List<Customer>"


def test_class_type_information_independent_defaults():
    first = create_class("First")
    second = create_class("Second")

    first.imports.append("java.util.List")
    first.static_imports.append("java.lang.Math.max")
    first.fields["service"] = "CustomerService"

    assert second.imports == []
    assert second.static_imports == []
    assert second.fields == {}


def test_reference_independent_argument_types():
    first = MethodReference(name="first")
    second = MethodReference(name="second")

    first.argument_types.append("String")

    assert second.argument_types == []


def test_reference_type_serialization():
    documented_class = create_class()

    documented_class.imports = [
        "com.example.service.CustomerService"
    ]

    documented_class.static_imports = [
        "java.lang.Math.max"
    ]

    documented_class.fields = {
        "service": "CustomerService"
    }

    method = DocumentedMethod(
        id="method-find",
        name="find",
        signature="public CustomerDTO find(Long id)",
        references=[
            MethodReference(
                name="find",
                qualifier="service",
                qualifier_type="CustomerService",
                qualifier_kind="instance",
                argument_count=1,
                argument_types=["Long"]
            )
        ]
    )

    documented_class.methods.append(method)

    documentation = ProjectDocumentation(
        metadata=ProjectMetadata(name="Test Project"),
        packages=[
            DocumentedPackage(
                name="com.example",
                classes=[documented_class]
            )
        ]
    )

    data = documentation.to_dict()

    result = data["packages"][0]["classes"][0]

    assert result["imports"] == [
        "com.example.service.CustomerService"
    ]

    assert result["static_imports"] == [
        "java.lang.Math.max"
    ]

    assert result["fields"] == {
        "service": "CustomerService"
    }

    reference = result["methods"][0]["references"][0]

    assert reference["name"] == "find"
    assert reference["qualifier"] == "service"
    assert reference["qualifier_type"] == "CustomerService"
    assert reference["qualifier_kind"] == "instance"
    assert reference["argument_count"] == 1
    assert reference["argument_types"] == ["Long"]
    assert reference["resolved"] is False
    assert reference["target_id"] == ""


def test_resolved_reference_preserves_type_information():
    reference = MethodReference(
        name="find",
        qualifier="service",
        qualifier_type="CustomerService",
        qualifier_kind="instance",
        argument_count=1,
        argument_types=["Long"]
    )

    reference.target_id = "CustomerService::method:find(Long)"
    reference.resolved = True
    reference.resolution_reason = "Exact argument types"

    assert reference.resolved
    assert reference.target_id.endswith("find(Long)")
    assert reference.qualifier_type == "CustomerService"
    assert reference.qualifier_kind == "instance"
    assert reference.argument_types == ["Long"]


# =========================================================
# RELACIONES ENTRE INVOCACIONES
# =========================================================


def test_invocation_relationship_defaults():
    reference = MethodReference(name="validate")

    assert reference.invocation_id == ""
    assert reference.argument_invocation_ids == []
    assert reference.qualifier_invocation_id == ""


def test_invocation_relationship_information():
    reference = MethodReference(
        name="validate",
        invocation_id="100:150",
        argument_count=2,
        argument_types=["", "String"],
        argument_invocation_ids=["110:125", ""],
        qualifier_invocation_id="80:99"
    )

    assert reference.invocation_id == "100:150"
    assert reference.argument_invocation_ids == ["110:125", ""]
    assert reference.qualifier_invocation_id == "80:99"


def test_invocation_relationship_independent_defaults():
    first = MethodReference(name="first")
    second = MethodReference(name="second")

    first.argument_invocation_ids.append("100:120")

    assert second.argument_invocation_ids == []


def test_invocation_relationship_serialization():
    documented_class = create_class()

    documented_class.methods.append(
        DocumentedMethod(
            id="method-execute",
            name="execute",
            signature="void execute()",
            references=[
                MethodReference(
                    name="validate",
                    invocation_id="100:150",
                    argument_count=1,
                    argument_types=[""],
                    argument_invocation_ids=["110:140"],
                    qualifier_invocation_id="80:99"
                )
            ]
        )
    )

    documentation = ProjectDocumentation(
        metadata=ProjectMetadata(name="Test Project"),
        packages=[
            DocumentedPackage(
                name="com.example",
                classes=[documented_class]
            )
        ]
    )

    data = documentation.to_dict()

    reference = (
        data["packages"][0]["classes"][0]
        ["methods"][0]["references"][0]
    )

    assert reference["invocation_id"] == "100:150"
    assert reference["argument_invocation_ids"] == ["110:140"]
    assert reference["qualifier_invocation_id"] == "80:99"
