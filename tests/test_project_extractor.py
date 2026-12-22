
from analyzer.project_extractor import (
    find_java_files,
    extract_project_packages,
)


def test_find_java_files(tmp_path):
    paths = [
        "src/main/java/A.java",
        "src/test/java/ATest.java",
        "module/src/main/java/B.java",
        "module/src/test/java/BTest.java",
        "target/C.java",
        "legacy/D.java",
        "build/E.java",
    ]

    for relative_path in paths:
        path = tmp_path / relative_path

        path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        path.write_text(
            "class Example {}",
            encoding="utf-8"
        )

    result = [
        path.relative_to(tmp_path).as_posix()
        for path in find_java_files(tmp_path)
    ]

    assert result == [
        "legacy/D.java",
        "module/src/main/java/B.java",
        "src/main/java/A.java"
    ]


def test_extract_project_packages(tmp_path):
    sources = {
        "A.java": (
            "package com.example; "
            "public class A { public void execute() {} }"
        ),
        "B.java": (
            "package com.example; public class B {}"
        ),
        "C.java": (
            "package com.other; public class C {}"
        ),
    }

    for filename, source in sources.items():
        (tmp_path / filename).write_text(
            source,
            encoding="utf-8"
        )

    packages, warnings = extract_project_packages(tmp_path)

    assert warnings == []
    assert len(packages) == 2

    assert packages[0].name == "com.example"
    assert len(packages[0].classes) == 2

    assert packages[1].name == "com.other"
    assert len(packages[1].classes) == 1

    documented_class = packages[0].classes[0]

    assert documented_class.file_path == "A.java"
    assert documented_class.id == "A.java::com.example.A"

    assert documented_class.methods[0].id == (
        "A.java::com.example.A::method:execute()"
    )


def test_invalid_java_file(tmp_path):
    (tmp_path / "Valid.java").write_text(
        "public class Valid {}",
        encoding="utf-8"
    )

    (tmp_path / "Invalid.java").write_text(
        "public class {",
        encoding="utf-8"
    )

    packages, warnings = extract_project_packages(tmp_path)

    classes = [
        item.name
        for package in packages
        for item in package.classes
    ]

    assert classes == ["Valid"]
    assert len(warnings) == 1
    assert "Invalid.java" in warnings[0]


def test_project_without_java_files(tmp_path):
    packages, warnings = extract_project_packages(tmp_path)

    assert packages == []
    assert warnings


# =========================================================
# SINTAXIS JAVA MODERNA
# =========================================================


def test_extract_modern_java_project(tmp_path):
    sources = {
        "Customer.java": """
            package com.example;

            public record Customer(Long id, String name) {

                public String displayName() {
                    return name;
                }
            }
        """,
        "Service.java": """
            package com.example;

            public class Service {

                public int execute(int value) {
                    var result = switch (value) {
                        case 1 -> 10;
                        default -> 0;
                    };

                    return result;
                }
            }
        """,
    }

    for filename, source in sources.items():
        (tmp_path / filename).write_text(
            source,
            encoding="utf-8"
        )

    packages, warnings = extract_project_packages(tmp_path)

    assert warnings == []
    assert len(packages) == 1

    classes = {
        item.name: item
        for item in packages[0].classes
    }

    assert set(classes) == {"Customer", "Service"}

    customer = classes["Customer"]

    assert customer.kind == "record"
    assert customer.fields == {
        "id": "Long",
        "name": "String",
    }

    assert customer.methods[0].id == (
        "Customer.java::com.example.Customer"
        "::method:displayName()"
    )

    assert classes["Service"].methods[0].name == "execute"


def test_module_declaration_is_not_documented_as_class(tmp_path):
    (tmp_path / "module-info.java").write_text(
        """
        module com.example {
            exports com.example;
        }
        """,
        encoding="utf-8"
    )

    (tmp_path / "Example.java").write_text(
        "package com.example; public class Example {}",
        encoding="utf-8"
    )

    packages, warnings = extract_project_packages(tmp_path)

    assert warnings == []
    assert len(packages) == 1
    assert len(packages[0].classes) == 1
    assert packages[0].classes[0].name == "Example"


# =========================================================
# ERRORES SINTACTICOS
# =========================================================


def test_invalid_java_does_not_generate_partial_documentation(tmp_path):
    (tmp_path / "Invalid.java").write_text(
        """
        class Partial {}

        class Invalid {
            void execute() {
                int value = ;
            }
        }
        """,
        encoding="utf-8"
    )

    (tmp_path / "Valid.java").write_text(
        "class Valid {}",
        encoding="utf-8"
    )

    packages, warnings = extract_project_packages(tmp_path)

    classes = [
        item.name
        for package in packages
        for item in package.classes
    ]

    assert classes == ["Valid"]
    assert len(warnings) == 1

    assert warnings[0].startswith(
        "Could not extract Invalid.java:"
    )

    assert "line" in warnings[0]
    assert "column" in warnings[0]


# =========================================================
# NORMALIZACION DE RUTAS E IDENTIFICADORES
# =========================================================


def test_nested_class_identifiers_in_multimodule_project(tmp_path):
    relative_path = (
        "module/src/main/java/com/example/Outer.java"
    )

    file_path = tmp_path / relative_path

    file_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    file_path.write_text(
        """
        package com.example;

        class Outer {

            void execute() {}

            class Inner {

                Inner() {}

                void save(Long id) {}
            }
        }
        """,
        encoding="utf-8"
    )

    packages, warnings = extract_project_packages(tmp_path)

    assert warnings == []

    classes = {
        item.qualified_name: item
        for package in packages
        for item in package.classes
    }

    outer = classes["com.example.Outer"]
    inner = classes["com.example.Outer.Inner"]

    assert outer.file_path == relative_path
    assert inner.file_path == relative_path

    assert outer.id == (
        f"{relative_path}::com.example.Outer"
    )

    assert inner.id == (
        f"{relative_path}::com.example.Outer.Inner"
    )

    assert outer.methods[0].id == (
        f"{outer.id}::method:execute()"
    )

    assert inner.methods[0].id == (
        f"{inner.id}::constructor:Inner()"
    )

    assert inner.methods[1].id == (
        f"{inner.id}::method:save(Long)"
    )
