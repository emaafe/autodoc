
from __future__ import annotations

import json
from pathlib import Path

from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedPackage,
    ProjectDocumentation,
)

from analyzer.project_extractor import extract_project_packages
from analyzer.project_metadata import extract_project_metadata
from analyzer.reference_resolver import resolve_project_references
from analyzer.git_history import enrich_project_history


# =========================================================
# CONFIGURACION
# =========================================================


_SPRING_COMPONENT_ANNOTATIONS = {
    "RestController": "REST Controller",
    "Controller": "Controller",
    "Service": "Service",
    "Repository": "Repository",
    "SpringBootApplication": "Application",
    "Configuration": "Configuration",
    "RestControllerAdvice": "REST Controller Advice",
    "ControllerAdvice": "Controller Advice",
    "Component": "Component",
}


_SPRING_DATA_INTERFACES = {
    "Repository",
    "CrudRepository",
    "ListCrudRepository",
    "PagingAndSortingRepository",
    "ListPagingAndSortingRepository",
    "JpaRepository",
    "MongoRepository",
    "ReactiveCrudRepository",
    "ReactiveMongoRepository",
}


_PERSISTENCE_ANNOTATIONS = {
    "Entity": "Entity",
    "Embeddable": "Embeddable",
    "MappedSuperclass": "Mapped Superclass",
}


# =========================================================
# API PRINCIPAL
# =========================================================


def build_project_documentation(
    project_root: str | Path = "."
) -> ProjectDocumentation:

    root = Path(project_root).resolve()

    if not root.is_dir():
        raise NotADirectoryError(
            f"Project directory not found: {root}"
        )

    warnings: list[str] = []

    # Informacion general del proyecto

    metadata, metadata_warnings = (
        extract_project_metadata(root)
    )

    warnings.extend(metadata_warnings)

    # Extraccion del proyecto completo

    packages, extraction_warnings = (
        extract_project_packages(root)
    )

    warnings.extend(extraction_warnings)

    # Clasificacion de componentes

    technology_names = {
        technology.name
        for technology in metadata.technologies
    }

    classify_project_components(
        packages,
        technology_names
    )

    # Resolucion de referencias entre metodos

    reference_statistics = resolve_project_references(
        packages
    )

    # Historial Git

    history, history_warnings = enrich_project_history(
        packages,
        root
    )

    warnings.extend(history_warnings)

    # Construccion del modelo documental comun

    documentation = ProjectDocumentation(
        metadata=metadata,
        packages=packages,
        history=history,
        warnings=list(dict.fromkeys(warnings))
    )

    _print_documentation_summary(
        documentation,
        reference_statistics
    )

    return documentation


# =========================================================
# CLASIFICACION DE COMPONENTES
# =========================================================


def classify_project_components(
    packages: list[DocumentedPackage],
    technology_names: set[str]
) -> None:

    uses_spring = bool(
        technology_names.intersection({
            "Spring Boot",
            "Spring Framework",
        })
    )

    uses_persistence = bool(
        technology_names.intersection({
            "Jakarta Persistence",
            "Java Persistence API",
            "Hibernate",
        })
    )

    for package in packages:
        for documented_class in package.classes:

            documented_class.component_type = (
                _classify_component(
                    documented_class,
                    uses_spring,
                    uses_persistence
                )
            )


def _classify_component(
    documented_class: DocumentedClass,
    uses_spring: bool,
    uses_persistence: bool
) -> str:

    annotations = {
        _simple_name(annotation)
        for annotation in documented_class.annotations
    }

    # Spring components

    if uses_spring:

        for annotation, component in (
            _SPRING_COMPONENT_ANNOTATIONS.items()
        ):
            if annotation in annotations:
                return component

        if documented_class.kind == "interface":

            parent_interfaces = {
                _simple_name(parent)
                for parent in documented_class.extends
            }

            if parent_interfaces.intersection(
                _SPRING_DATA_INTERFACES
            ):
                return "Repository"

    # Persistence components

    if uses_persistence or uses_spring:

        for annotation, component in (
            _PERSISTENCE_ANNOTATIONS.items()
        ):
            if annotation in annotations:
                return component

    # Generic Java components

    if documented_class.kind == "interface":
        return "Interface"

    if documented_class.kind == "enum":
        return "Enum"

    if documented_class.kind == "annotation":
        return "Annotation"

    if "abstract" in documented_class.modifiers:
        return "Abstract Class"

    return "Class"


def _simple_name(value: str) -> str:

    value = value.split("<", 1)[0].strip()

    return value.rsplit(".", 1)[-1]


# =========================================================
# ESTADISTICAS DOCUMENTALES
# =========================================================


def get_documentation_statistics(
    documentation: ProjectDocumentation
) -> dict[str, int]:

    classes = [
        documented_class
        for package in documentation.packages
        for documented_class in package.classes
    ]

    methods = [
        method
        for documented_class in classes
        for method in documented_class.methods
    ]

    references = [
        reference
        for method in methods
        for reference in method.references
    ]

    return {
        "packages": len(documentation.packages),

        "types": len(classes),

        "classes": sum(
            item.kind == "class"
            for item in classes
        ),

        "interfaces": sum(
            item.kind == "interface"
            for item in classes
        ),

        "enums": sum(
            item.kind == "enum"
            for item in classes
        ),

        "annotations": sum(
            item.kind == "annotation"
            for item in classes
        ),

        "methods": sum(
            item.kind == "method"
            for item in methods
        ),

        "constructors": sum(
            item.kind == "constructor"
            for item in methods
        ),

        "dependencies": len(
            documentation.metadata.dependencies
        ),

        "technologies": len(
            documentation.metadata.technologies
        ),

        "references": len(references),

        "resolved_references": sum(
            reference.resolved
            for reference in references
        ),

        "unresolved_references": sum(
            not reference.resolved
            for reference in references
        ),

        "git_commits": len(
            documentation.history.changes
        ),

        "warnings": len(documentation.warnings),
    }


def _print_documentation_summary(
    documentation: ProjectDocumentation,
    reference_statistics: dict[str, int]
) -> None:

    statistics = get_documentation_statistics(
        documentation
    )

    print("=== AutoDoc Documentation Summary ===")

    print(f"Project: {documentation.metadata.name}")
    print(f"Packages: {statistics['packages']}")
    print(f"Classes: {statistics['classes']}")
    print(f"Interfaces: {statistics['interfaces']}")
    print(f"Enums: {statistics['enums']}")
    print(f"Annotations: {statistics['annotations']}")
    print(f"Methods: {statistics['methods']}")
    print(f"Constructors: {statistics['constructors']}")
    print(f"Dependencies: {statistics['dependencies']}")
    print(f"Technologies: {statistics['technologies']}")
    print(f"References: {reference_statistics['total']}")
    print(f"Resolved references: {reference_statistics['resolved']}")
    print(f"Unresolved references: {reference_statistics['unresolved']}")
    print(f"Git commits: {statistics['git_commits']}")
    print(f"Warnings: {statistics['warnings']}")

    for warning in documentation.warnings:
        print(f"WARNING: {warning}")


# =========================================================
# SERIALIZACION DEL MODELO DOCUMENTAL
# =========================================================


def save_project_documentation(
    documentation: ProjectDocumentation,
    output_path: str | Path = "reports/documentation.json"
) -> Path:

    path = Path(output_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with path.open("w", encoding="utf-8") as file:

        json.dump(
            documentation.to_dict(),
            file,
            indent=2,
            ensure_ascii=False
        )

    return path
