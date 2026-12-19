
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
