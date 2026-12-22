from __future__ import annotations

import os
from pathlib import Path

import javalang

from analyzer.config import JAVA_EXTENSION, TEST_SOURCE_PREFIX
from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedPackage,
)
from analyzer.java_extractor import extract_classes_from_file


_EXCLUDED_DIRECTORIES = {
    ".git",
    ".github",
    ".idea",
    ".vscode",
    ".gradle",
    ".mvn",
    ".venv",
    "__pycache__",
    "target",
    "build",
    "out",
    "node_modules",
}


_TEST_SOURCE_DIRECTORIES = {
    "test",
    "tests",
    "testFixtures",
    "androidTest",
    "integrationTest",
}


def _get_autodoc_base_path() -> Path:
    return Path(__file__).resolve().parent.parent


def is_java_source_file(path: str | Path) -> bool:
    normalized = Path(str(path).replace("\\", "/"))

    if normalized.suffix != JAVA_EXTENSION:
        return False

    directories = normalized.parts[:-1]

    return not any(
        directory in _EXCLUDED_DIRECTORIES
        or directory in _TEST_SOURCE_DIRECTORIES
        for directory in directories
    )


def _is_excluded_directory(
    directory: Path,
    project_root: Path
) -> bool:

    if directory.name in _EXCLUDED_DIRECTORIES:
        return True

    if directory.name in _TEST_SOURCE_DIRECTORIES:
        return True

    if directory.is_symlink():
        return True

    if directory.resolve() == _get_autodoc_base_path():
        return True

    relative_path = directory.relative_to(project_root)
    normalized = relative_path.as_posix() + "/"

    if normalized.startswith(TEST_SOURCE_PREFIX):
        return True

    return False


def find_java_files(
    project_root: str | Path = "."
) -> list[Path]:

    root = Path(project_root).resolve()

    if not root.is_dir():
        raise NotADirectoryError(
            f"Project directory not found: {root}"
        )

    java_files: list[Path] = []

    def raise_walk_error(error: OSError) -> None:
        raise error

    for current_dir, directories, files in os.walk(
        root,
        followlinks=False,
        onerror=raise_walk_error
    ):
        current_path = Path(current_dir)

        directories[:] = sorted(
            directory
            for directory in directories
            if not _is_excluded_directory(
                current_path / directory,
                root
            )
        )

        for filename in sorted(files):
            file_path = current_path / filename

            if not is_java_source_file(file_path.relative_to(root)):
                continue

            if file_path.is_symlink():
                continue

            java_files.append(file_path)

    return sorted(java_files)


def extract_project_classes(
    project_root: str | Path = "."
) -> tuple[list[DocumentedClass], list[str]]:

    root = Path(project_root).resolve()

    classes: list[DocumentedClass] = []
    warnings: list[str] = []

    java_files = find_java_files(root)

    if not java_files:
        warnings.append(
            "No Java source files found in the project."
        )

    for file_path in java_files:
        relative_path = file_path.relative_to(root).as_posix()

        try:
            extracted_classes = extract_classes_from_file(
                str(file_path)
            )

            for documented_class in extracted_classes:
                _normalize_class_paths(
                    documented_class,
                    relative_path
                )

                classes.append(documented_class)

        except (
            javalang.parser.JavaSyntaxError,
            javalang.tokenizer.LexerError,
            UnicodeError,
            OSError
        ) as error:

            detail = str(error) or getattr(
                error,
                "description",
                ""
            ) or type(error).__name__

            warnings.append(
                f"Could not extract {relative_path}: {detail}"
            )

    classes.sort(
        key=lambda item: (
            item.package_name,
            item.qualified_name,
            item.file_path
        )
    )

    return classes, warnings


def _normalize_class_paths(
    documented_class: DocumentedClass,
    relative_path: str
) -> None:

    old_class_id = documented_class.id

    new_class_id = (
        f"{relative_path}::"
        f"{documented_class.qualified_name}"
    )

    documented_class.file_path = relative_path
    documented_class.id = new_class_id

    for method in documented_class.methods:
        prefix = old_class_id + "::"

        if method.id.startswith(prefix):
            method.id = (
                new_class_id
                + method.id[len(old_class_id):]
            )


def group_classes_by_package(
    classes: list[DocumentedClass]
) -> list[DocumentedPackage]:

    grouped: dict[str, list[DocumentedClass]] = {}

    for documented_class in classes:
        package_name = documented_class.package_name

        grouped.setdefault(
            package_name,
            []
        ).append(documented_class)

    packages: list[DocumentedPackage] = []

    for package_name in sorted(grouped):
        package_classes = sorted(
            grouped[package_name],
            key=lambda item: (
                item.qualified_name,
                item.file_path
            )
        )

        packages.append(
            DocumentedPackage(
                name=package_name,
                classes=package_classes
            )
        )

    return packages


def extract_project_packages(
    project_root: str | Path = "."
) -> tuple[list[DocumentedPackage], list[str]]:

    classes, warnings = extract_project_classes(
        project_root
    )

    packages = group_classes_by_package(classes)

    return packages, warnings
