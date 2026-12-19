
from __future__ import annotations

from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedMethod,
    DocumentedPackage,
    MethodReference,
)


# =========================================================
# API PRINCIPAL
# =========================================================


def resolve_project_references(
    packages: list[DocumentedPackage]
) -> dict[str, int]:

    classes = [
        documented_class
        for package in packages
        for documented_class in package.classes
    ]

    class_index = _build_class_index(classes)

    statistics = {
        "total": 0,
        "resolved": 0,
        "unresolved": 0,
    }

    for documented_class in classes:
        for method in documented_class.methods:
            for reference in method.references:
                statistics["total"] += 1

                _resolve_reference(
                    reference,
                    documented_class,
                    class_index
                )

                if reference.resolved:
                    statistics["resolved"] += 1
                else:
                    statistics["unresolved"] += 1

    return statistics


# =========================================================
# INDICE DE CLASES
# =========================================================


def _build_class_index(
    classes: list[DocumentedClass]
) -> dict[str, list[DocumentedClass]]:

    index: dict[str, list[DocumentedClass]] = {}

    for documented_class in classes:
        keys = {
            documented_class.name,
            documented_class.qualified_name,
        }

        for key in keys:
            index.setdefault(key, []).append(
                documented_class
            )

    return index


def _find_class(
    class_name: str,
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> DocumentedClass | None:

    if not class_name:
        return None

    # Fully qualified names.
    if "." in class_name:
        candidates = class_index.get(class_name, [])

        if len(candidates) == 1:
            return candidates[0]

        return None

    # Classes declared in the same package.
    qualified_name = (
        f"{current_class.package_name}.{class_name}"
        if current_class.package_name
        else class_name
    )

    candidates = class_index.get(qualified_name, [])

    if len(candidates) == 1:
        return candidates[0]

    return None


# =========================================================
# RESOLUCION DE REFERENCIAS
# =========================================================


def _resolve_reference(
    reference: MethodReference,
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> None:

    reference.target_id = ""
    reference.resolved = False
    reference.resolution_reason = ""

    qualifier = reference.qualifier.strip()

    if qualifier in ("", "this"):
        candidates = _find_method_candidates(
            current_class,
            reference
        )

        _resolve_candidates(reference, candidates)
        return

    if qualifier == "super":
        if len(current_class.extends) != 1:
            reference.resolution_reason = (
                "Parent class could not be identified"
            )
            return

        parent = _find_class(
            current_class.extends[0],
            current_class,
            class_index
        )

        if parent is None:
            reference.resolution_reason = (
                "Parent class is external or ambiguous"
            )
            return

        candidates = _find_method_candidates(
            parent,
            reference
        )

        candidates = [
            method
            for method in candidates
            if method.visibility != "private"
        ]

        _resolve_candidates(reference, candidates)
        return

    # Qualified invocations can refer to an object, a class
    # or the result of another expression. The current model
    # does not contain enough scope information to distinguish
    # all these cases reliably.
    reference.resolution_reason = (
        "Qualified invocation requires additional type resolution"
    )


# =========================================================
# BUSQUEDA DE METODOS
# =========================================================


def _find_method_candidates(
    documented_class: DocumentedClass,
    reference: MethodReference
) -> list[DocumentedMethod]:

    candidates = [
        method
        for method in documented_class.methods
        if method.kind == "method"
        and method.name == reference.name
    ]

    if reference.argument_count is None:
        return candidates

    return [
        method
        for method in candidates
        if _matches_argument_count(
            method,
            reference.argument_count
        )
    ]


def _matches_argument_count(
    method: DocumentedMethod,
    argument_count: int
) -> bool:

    parameters = method.parameters

    if parameters:
        last_type = parameters[-1].get("type", "")

        if last_type.endswith("..."):
            return argument_count >= len(parameters) - 1

    return len(parameters) == argument_count


def _resolve_candidates(
    reference: MethodReference,
    candidates: list[DocumentedMethod]
) -> None:

    if not candidates:
        reference.resolution_reason = (
            "No matching documented method"
        )
        return

    # Exact argument types provide stronger evidence
    # when all argument types are known.
    if (
        reference.argument_count is not None
        and len(reference.argument_types)
        == reference.argument_count
        and all(reference.argument_types)
    ):
        exact_matches = [
            method
            for method in candidates
            if _matches_exact_argument_types(
                method,
                reference.argument_types
            )
        ]

        if len(exact_matches) == 1:
            _set_resolved(
                reference,
                exact_matches[0],
                "Exact argument types"
            )
            return

        if len(exact_matches) > 1:
            reference.resolution_reason = (
                "Multiple matching method signatures"
            )
            return

    # A unique zero-argument declaration is a useful
    # structural match without argument type inference.
    if (
        len(candidates) == 1
        and reference.argument_count == 0
        and not candidates[0].parameters
    ):
        _set_resolved(
            reference,
            candidates[0],
            "Unique zero-argument method"
        )
        return

    if len(candidates) > 1:
        reference.resolution_reason = (
            "Ambiguous method overload"
        )
    else:
        reference.resolution_reason = (
            "Argument compatibility could not be confirmed"
        )


def _matches_exact_argument_types(
    method: DocumentedMethod,
    argument_types: list[str]
) -> bool:

    parameter_types = [
        parameter.get("type", "")
        for parameter in method.parameters
    ]

    # Varargs resolution requires additional analysis.
    if parameter_types and parameter_types[-1].endswith("..."):
        return False

    return parameter_types == argument_types


def _set_resolved(
    reference: MethodReference,
    method: DocumentedMethod,
    reason: str
) -> None:

    reference.target_id = method.id
    reference.resolved = True
    reference.resolution_reason = reason
