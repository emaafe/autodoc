
from pathlib import Path

import pytest

from analyzer.config import SUPPORTED_LANGUAGES, JAVA_EXTENSION
from analyzer.changed_files import (
    ChangedFile,
    filter_analyzable_files,
    is_productive_java_file,
)
from analyzer.project_extractor import (
    find_java_files,
    is_java_source_file,
)


def create_file(root: Path, relative_path: str) -> Path:
    path = root / relative_path

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("", encoding="utf-8")

    return path


# -------------------------
# Configuracion
# -------------------------

def test_supported_languages():
    assert set(SUPPORTED_LANGUAGES) == {"java"}


def test_java_extension():
    assert JAVA_EXTENSION == ".java"
    assert SUPPORTED_LANGUAGES["java"]["extensions"] == [".java"]


# -------------------------
# Archivos admitidos
# -------------------------

@pytest.mark.parametrize("path", [
    "src/main/java/Service.java",
    "module/src/main/java/Service.java",
    "module/submodule/src/main/java/Service.java",
    "legacy/Service.java",
    "Service.java",
    "src/main/java/com/example/Service.java",
])
def test_supported_java_files(path):
    assert is_java_source_file(path)
    assert is_productive_java_file(path)


@pytest.mark.parametrize("path", [
    "src/test/java/ServiceTest.java",
    "module/src/test/java/ServiceTest.java",
    "tests/ServiceTest.java",
    "src/testFixtures/java/Fixture.java",
    "src/androidTest/java/ServiceTest.java",
    "src/integrationTest/java/IntegrationTest.java",
    "target/Generated.java",
    "module/target/Generated.java",
    "build/Generated.java",
    "out/Generated.java",
    ".git/Example.java",
    ".github/Example.java",
    "node_modules/Example.java",
    "src/main/python/service.py",
    "src/main/javascript/service.js",
    "README.md",
    "pom.xml",
])
def test_unsupported_files(path):
    assert not is_java_source_file(path)
    assert not is_productive_java_file(path)


def test_windows_path():
    assert is_java_source_file(
        r"module\src\main\java\Service.java"
    )


def test_windows_test_path():
    assert not is_java_source_file(
        r"module\src\test\java\ServiceTest.java"
    )


# -------------------------
# Deteccion del proyecto
# -------------------------

def test_java_project(tmp_path):
    java_file = create_file(
        tmp_path,
        "src/main/java/Service.java"
    )

    assert find_java_files(tmp_path) == [java_file]


def test_python_project(tmp_path):
    create_file(tmp_path, "main.py")
    create_file(tmp_path, "requirements.txt")
    create_file(tmp_path, "README.md")

    assert find_java_files(tmp_path) == []


def test_empty_project(tmp_path):
    assert find_java_files(tmp_path) == []


def test_mixed_project(tmp_path):
    java_file = create_file(
        tmp_path,
        "src/main/java/Service.java"
    )

    create_file(tmp_path, "main.py")
    create_file(tmp_path, "service.js")

    assert find_java_files(tmp_path) == [java_file]


def test_multimodule_project(tmp_path):
    first = create_file(
        tmp_path,
        "api/src/main/java/Controller.java"
    )

    second = create_file(
        tmp_path,
        "service/src/main/java/Service.java"
    )

    create_file(
        tmp_path,
        "service/src/test/java/ServiceTest.java"
    )

    assert find_java_files(tmp_path) == sorted([
        first,
        second,
    ])


def test_project_with_only_tests(tmp_path):
    create_file(
        tmp_path,
        "src/test/java/ServiceTest.java"
    )

    assert find_java_files(tmp_path) == []


def test_project_with_only_generated_files(tmp_path):
    create_file(tmp_path, "target/Generated.java")
    create_file(tmp_path, "build/Generated.java")

    assert find_java_files(tmp_path) == []


def test_project_without_standard_structure(tmp_path):
    java_file = create_file(
        tmp_path,
        "legacy/Service.java"
    )

    assert find_java_files(tmp_path) == [java_file]


def test_invalid_project_path(tmp_path):
    with pytest.raises(NotADirectoryError):
        find_java_files(tmp_path / "missing")


# -------------------------
# Archivos modificados
# -------------------------

def test_changed_java_files():
    files = [
        ChangedFile("src/main/java/A.java", "added"),
        ChangedFile("module/src/main/java/B.java", "modified"),
        ChangedFile("legacy/C.java", "renamed"),
        ChangedFile("src/test/java/D.java", "modified"),
        ChangedFile("main.py", "modified"),
        ChangedFile("src/main/java/E.java", "removed"),
        ChangedFile("target/F.java", "added"),
    ]

    assert filter_analyzable_files(files) == [
        "src/main/java/A.java",
        "module/src/main/java/B.java",
        "legacy/C.java",
    ]


def test_changed_python_files():
    files = [
        ChangedFile("main.py", "modified"),
        ChangedFile("requirements.txt", "added"),
    ]

    assert filter_analyzable_files(files) == []


def test_no_changed_files():
    assert filter_analyzable_files([]) == []
