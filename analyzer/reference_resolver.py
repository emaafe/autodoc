from __future__ import annotations

from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedMethod,
    DocumentedPackage,
    MethodReference,
)


_PRIMITIVE_TYPES = {
    "boolean",
    "byte",
    "short",
    "int",
    "long",
    "float",
    "double",
    "char",
    "void",
}

_JAVA_LANG_TYPES = {
    "Object",
    "String",
    "Boolean",
    "Byte",
    "Short",
    "Integer",
    "Long",
    "Float",
    "Double",
    "Character",
    "Number",
    "Class",
    "Throwable",
    "Exception",
    "RuntimeException",
    "IllegalArgumentException",
    "IllegalStateException",
    "StringBuilder",
    "StringBuffer",
    "Void",
}


# =========================================================
# API PRINCIPAL
# =========================================================


def resolve_project_references(
    packages: list[DocumentedPackage]
) -> dict[str, int]:
    classes = [item for package in packages for item in package.classes]
    class_index = _build_class_index(classes)
    method_index = {}
    for owner in classes:
        for method in owner.methods:
            method_index.setdefault(method.id, []).append((owner, method))
    statistics = {"total": 0, "resolved": 0, "unresolved": 0}
    for owner in classes:
        for method in owner.methods:
            _resolve_method_references(method, owner, class_index, method_index)
            for reference in method.references:
                statistics["total"] += 1
                statistics["resolved" if reference.resolved else "unresolved"] += 1
    return statistics


# =========================================================
# RESOLUCION DE INVOCACIONES DEPENDIENTES
# =========================================================


def _resolve_method_references(method, current_class, class_index, method_index):
    invocation_index = {}
    duplicated_ids = set()
    for reference in method.references:
        reference.target_id = ""
        reference.resolved = False
        reference.resolution_reason = ""
        for position, invocation_id in enumerate(reference.argument_invocation_ids):
            if invocation_id and position < len(reference.argument_types):
                reference.argument_types[position] = ""
        if reference.qualifier_invocation_id:
            reference.qualifier_type = ""
            reference.qualifier_kind = "expression"
        if reference.invocation_id:
            if reference.invocation_id in invocation_index:
                duplicated_ids.add(reference.invocation_id)
            else:
                invocation_index[reference.invocation_id] = reference
    for invocation_id in duplicated_ids:
        invocation_index.pop(invocation_id, None)

    processing = set()
    processed = set()

    def dependency_type(invocation_id):
        dependency = invocation_index.get(invocation_id)
        if dependency is None or id(dependency) in processing:
            return ""
        resolve(dependency)
        return _get_reference_return_type(dependency, class_index, method_index)

    def resolve(reference):
        key = id(reference)
        if key in processed or key in processing:
            return
        processing.add(key)
        try:
            for position, invocation_id in enumerate(reference.argument_invocation_ids):
                if invocation_id and position < len(reference.argument_types):
                    inferred = dependency_type(invocation_id)
                    if inferred:
                        reference.argument_types[position] = inferred
            if reference.qualifier_invocation_id:
                inferred = dependency_type(reference.qualifier_invocation_id)
                if inferred and inferred not in _PRIMITIVE_TYPES and not inferred.endswith("[]"):
                    reference.qualifier_type = inferred
                    reference.qualifier_kind = "instance"
            _resolve_reference(reference, current_class, class_index)
        finally:
            processing.remove(key)
            processed.add(key)

    for reference in method.references:
        resolve(reference)


def _get_reference_return_type(reference, class_index, method_index):
    if not reference.resolved or not reference.target_id:
        return ""
    candidates = method_index.get(reference.target_id, [])
    if len(candidates) != 1:
        return ""
    declaring_class, target_method = candidates[0]
    return_type = target_method.return_type.strip()
    if not return_type or return_type == "void":
        return ""
    if any(symbol in return_type for symbol in ("<", ">", "?", "&")):
        return ""
    return _qualify_type(return_type, declaring_class, class_index)


# =========================================================
# INDICE DE CLASES
# =========================================================


def _build_class_index(
    classes: list[DocumentedClass]
) -> dict[str, list[DocumentedClass]]:

    index: dict[str, list[DocumentedClass]] = {}

    for documented_class in classes:
        index.setdefault(
            documented_class.qualified_name,
            []
        ).append(documented_class)

    return index


def _erase_generics(value: str) -> str:
    result = []
    depth = 0

    for char in value:
        if char == "<":
            depth += 1
        elif char == ">":
            depth -= 1
        elif depth == 0:
            result.append(char)

    return "".join(result).strip()


def _find_class(
    class_name: str,
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> DocumentedClass | None:

    qualified_name = _qualify_type(
        class_name,
        current_class,
        class_index
    )

    candidates = class_index.get(qualified_name, [])

    if len(candidates) == 1:
        return candidates[0]

    return None


def _qualify_type(
    type_name: str,
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> str:

    if not type_name:
        return ""

    type_name = _erase_generics(type_name)

    suffix = ""

    while type_name.endswith("[]"):
        suffix += "[]"
        type_name = type_name[:-2].strip()

    if type_name in _PRIMITIVE_TYPES:
        return type_name + suffix

    # Explicitly qualified names.

    if type_name in class_index:
        return type_name + suffix

    # Current class and enclosing classes.

    enclosing = current_class.qualified_name

    while enclosing and enclosing != current_class.package_name:
        if enclosing.rsplit(".", 1)[-1] == type_name:
            if enclosing in class_index:
                return enclosing + suffix

        nested_name = f"{enclosing}.{type_name}"

        if nested_name in class_index:
            return nested_name + suffix

        if "." not in enclosing:
            break

        enclosing = enclosing.rsplit(".", 1)[0]

    # Explicit imports, including external types.

    first_part = type_name.split(".", 1)[0]

    explicit_imports = {
        imported
        for imported in current_class.imports
        if not imported.endswith(".*")
        and imported.rsplit(".", 1)[-1] == first_part
    }

    if len(explicit_imports) > 1:
        return ""

    if explicit_imports:
        imported = next(iter(explicit_imports))
        remaining = type_name[len(first_part):]

        return imported + remaining + suffix

    # Classes declared in the same package.

    same_package = (
        f"{current_class.package_name}.{type_name}"
        if current_class.package_name
        else type_name
    )

    if same_package in class_index:
        return same_package + suffix

    # Wildcard imports.

    wildcard_imports = {
        imported[:-2]
        for imported in current_class.imports
        if imported.endswith(".*")
    }

    candidates = {
        f"{package}.{type_name}"
        for package in wildcard_imports
        if f"{package}.{type_name}" in class_index
    }

    if type_name in _JAVA_LANG_TYPES:
        candidates.add(f"java.lang.{type_name}")

    if len(candidates) > 1:
        return ""

    if len(candidates) == 1:
        return next(iter(candidates)) + suffix

    # External fully qualified types.

    if "." in type_name:
        return type_name + suffix

    # Unknown simple names cannot be qualified reliably.

    return ""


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

    if reference.qualifier_kind == "expression":
        reference.resolution_reason = (
            "Expression type could not be determined"
        )
        return

    # Current class and inherited methods.

    if qualifier in ("", "this"):
        candidates = _find_hierarchy_candidates(
            current_class,
            current_class,
            reference,
            class_index
        )

        if not candidates and qualifier == "":
            candidates = _find_static_import_candidates(
                current_class,
                reference,
                class_index
            )

        _resolve_candidates(
            reference,
            candidates,
            current_class,
            class_index
        )
        return

    # Explicit parent invocation.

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

        candidates = _find_hierarchy_candidates(
            parent,
            current_class,
            reference,
            class_index
        )

        _resolve_candidates(
            reference,
            candidates,
            current_class,
            class_index
        )
        return

    # Invocation on an object with a known declared type.

    if reference.qualifier_kind == "instance":

        if not reference.qualifier_type:
            reference.resolution_reason = (
                "Object type could not be determined"
            )
            return

        target_class = _find_class(
            reference.qualifier_type,
            current_class,
            class_index
        )

        if target_class is None:
            reference.resolution_reason = (
                "Object type is external or ambiguous"
            )
            return

        candidates = _find_hierarchy_candidates(
            target_class,
            current_class,
            reference,
            class_index
        )

        _resolve_candidates(
            reference,
            candidates,
            current_class,
            class_index
        )
        return

    # Possible static invocation on a documented class.

    target_class = _find_class(
        qualifier,
        current_class,
        class_index
    )

    if target_class is not None:
        candidates = _find_hierarchy_candidates(
            target_class,
            current_class,
            reference,
            class_index,
            static_only=True
        )

        _resolve_candidates(
            reference,
            candidates,
            current_class,
            class_index
        )
        return

    reference.resolution_reason = (
        "Qualified invocation could not be resolved"
    )


# =========================================================
# JERARQUIAS Y VISIBILIDAD
# =========================================================


def _find_hierarchy_candidates(
    target_class: DocumentedClass,
    current_class: DocumentedClass,
    reference: MethodReference,
    class_index: dict[str, list[DocumentedClass]],
    static_only: bool = False
) -> list[tuple[DocumentedClass, DocumentedMethod]]:

    candidates = []
    visited = set()
    declared_signatures = set()

    def visit(
        documented_class: DocumentedClass,
        inherited: bool = False
    ) -> None:

        if documented_class.id in visited:
            return

        visited.add(documented_class.id)

        for method in _find_method_candidates(
            documented_class,
            reference
        ):

            if inherited and method.visibility == "private":
                continue

            if not _is_accessible(
                method,
                documented_class,
                current_class,
                class_index
            ):
                continue

            if static_only and "static" not in method.modifiers:
                continue

            if (
                inherited
                and documented_class.kind == "interface"
                and "static" in method.modifiers
            ):
                continue

            signature = _method_signature_key(
                method,
                documented_class,
                class_index
            )

            if signature is not None:
                if signature in declared_signatures:
                    continue

                declared_signatures.add(signature)

            candidates.append(
                (documented_class, method)
            )

        parents = (
            documented_class.extends
            + documented_class.implements
        )

        for parent_name in parents:
            parent = _find_class(
                parent_name,
                documented_class,
                class_index
            )

            if parent is not None:
                visit(parent, inherited=True)

    visit(target_class)

    return candidates


def _method_signature_key(
    method: DocumentedMethod,
    documented_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> tuple | None:

    types = []

    for parameter in method.parameters:
        parameter_type = parameter.get("type", "")

        if parameter_type.endswith("..."):
            parameter_type = parameter_type[:-3] + "[]"

        qualified = _qualify_type(
            parameter_type,
            documented_class,
            class_index
        )

        if not qualified:
            return None

        types.append(qualified)

    return method.name, tuple(types)


def _is_accessible(
    method: DocumentedMethod,
    declaring_class: DocumentedClass,
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> bool:

    if declaring_class.id == current_class.id:
        return True

    if method.visibility == "public":
        return True

    if method.visibility == "private":
        return False

    if declaring_class.package_name == current_class.package_name:
        return True

    if method.visibility == "protected":
        return _is_subclass(
            current_class,
            declaring_class,
            class_index
        )

    return False


def _is_subclass(
    current_class: DocumentedClass,
    target_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> bool:

    visited = set()

    def visit(documented_class: DocumentedClass) -> bool:

        if documented_class.id in visited:
            return False

        visited.add(documented_class.id)

        if documented_class.id == target_class.id:
            return True

        for parent_name in documented_class.extends:
            parent = _find_class(
                parent_name,
                documented_class,
                class_index
            )

            if parent is not None and visit(parent):
                return True

        return False

    return visit(current_class)


# =========================================================
# IMPORTACIONES ESTATICAS
# =========================================================


def _find_static_import_candidates(
    current_class: DocumentedClass,
    reference: MethodReference,
    class_index: dict[str, list[DocumentedClass]]
) -> list[tuple[DocumentedClass, DocumentedMethod]]:

    explicit = set()
    wildcard = set()

    for imported in current_class.static_imports:

        if imported.endswith(".*"):
            wildcard.add(imported[:-2])
            continue

        class_name, separator, member = imported.rpartition(".")

        if separator and member == reference.name:
            explicit.add(class_name)

    imported_classes = explicit or wildcard

    candidates = {}

    for class_name in sorted(imported_classes):
        target_class = _find_class(
            class_name,
            current_class,
            class_index
        )

        if target_class is None:
            continue

        for owner, method in _find_hierarchy_candidates(
            target_class,
            current_class,
            reference,
            class_index,
            static_only=True
        ):
            candidates[method.id] = (owner, method)

    return list(candidates.values())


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


# =========================================================
# RESOLUCION DE CANDIDATOS
# =========================================================


def _resolve_candidates(
    reference: MethodReference,
    candidates: list[tuple[DocumentedClass, DocumentedMethod]],
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> None:

    if not candidates:
        reference.resolution_reason = (
            "No matching documented method"
        )
        return

    if (
        reference.argument_count is not None
        and len(reference.argument_types)
        == reference.argument_count
        and all(reference.argument_types)
    ):
        exact_matches = [
            method
            for owner, method in candidates
            if _matches_exact_argument_types(
                method,
                owner,
                reference.argument_types,
                current_class,
                class_index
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

    if (
        len(candidates) == 1
        and reference.argument_count == 0
        and not candidates[0][1].parameters
    ):
        _set_resolved(
            reference,
            candidates[0][1],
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
    declaring_class: DocumentedClass,
    argument_types: list[str],
    current_class: DocumentedClass,
    class_index: dict[str, list[DocumentedClass]]
) -> bool:

    parameter_types = [
        parameter.get("type", "")
        for parameter in method.parameters
    ]

    if len(parameter_types) != len(argument_types):
        return False

    # Varargs expansion requires additional analysis.

    if parameter_types and parameter_types[-1].endswith("..."):
        return False

    for parameter_type, argument_type in zip(
        parameter_types,
        argument_types
    ):

        # Generic substitution is not implemented.

        if "<" in parameter_type or "<" in argument_type:
            return False

        qualified_parameter = _qualify_type(
            parameter_type,
            declaring_class,
            class_index
        )

        qualified_argument = _qualify_type(
            argument_type,
            current_class,
            class_index
        )

        if (
            not qualified_parameter
            or not qualified_argument
            or qualified_parameter != qualified_argument
        ):
            return False

    return True


def _set_resolved(
    reference: MethodReference,
    method: DocumentedMethod,
    reason: str
) -> None:

    reference.target_id = method.id
    reference.resolved = True
    reference.resolution_reason = reason