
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
