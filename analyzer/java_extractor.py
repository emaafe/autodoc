from __future__ import annotations

import re
from pathlib import Path

from tree_sitter import Language, Node, Parser
import tree_sitter_java

from analyzer.models import (
    ExtractedMethod,
    JavadocInfo,
    MethodParameter,
    ParameterDoc,
)
from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedMethod,
    MethodReference,
)


_JAVA_LANGUAGE = Language(tree_sitter_java.language())

_METHOD_MODIFIERS = {
    "public",
    "private",
    "protected",
    "static",
    "final",
    "abstract",
    "synchronized",
    "native",
    "strictfp",
    "default",
}

_CLASS_KINDS = {
    "class_declaration": "class",
    "interface_declaration": "interface",
    "enum_declaration": "enum",
    "annotation_type_declaration": "annotation",
    "record_declaration": "record",
}

_METHOD_TYPES = {
    "method_declaration",
    "constructor_declaration",
    "compact_constructor_declaration",
    "annotation_type_element_declaration",
}

_CONSTRUCTOR_TYPES = {
    "constructor_declaration",
    "compact_constructor_declaration",
}

_COMMENT_TYPES = {
    "line_comment",
    "block_comment",
}

_ANNOTATION_TYPES = {
    "annotation",
    "marker_annotation",
}


class JavaSyntaxError(ValueError):
    pass


# =========================================================
# ANALISIS SINTACTICO
# =========================================================


def _parse_source(source: str) -> tuple[bytes, Node]:
    source_bytes = source.encode("utf-8")

    parser = Parser(_JAVA_LANGUAGE)
    tree = parser.parse(source_bytes)

    root = tree.root_node

    if root.has_error:
        pending = [root]

        while pending:
            node = pending.pop()

            if node.is_error or node.is_missing:
                line = node.start_point.row + 1
                column = node.start_point.column + 1

                detail = (
                    f"Missing {node.type}"
                    if node.is_missing
                    else "Invalid Java syntax"
                )

                raise JavaSyntaxError(
                    f"{detail} at line {line}, column {column}"
                )

            pending.extend(
                reversed([
                    child
                    for child in node.children
                    if child.has_error
                    or child.is_error
                    or child.is_missing
                ])
            )

        raise JavaSyntaxError("Invalid Java syntax")

    return source_bytes, root


def _text(node: Node | None, source: bytes) -> str:
    if node is None:
        return ""

    return source[node.start_byte:node.end_byte].decode("utf-8")


def _field_text(
    node: Node,
    field: str,
    source: bytes
) -> str:

    return _text(node.child_by_field_name(field), source)


def _child(
    node: Node,
    node_type: str
) -> Node | None:

    return next(
        (
            child
            for child in node.named_children
            if child.type == node_type
        ),
        None
    )


def _named_children(node: Node | None) -> list[Node]:
    if node is None:
        return []

    return [
        child
        for child in node.named_children
        if child.type not in _COMMENT_TYPES
    ]


def _extract_javadoc(
    node: Node,
    source: bytes
) -> str | None:

    previous = node.prev_named_sibling

    if previous is None or previous.type != "block_comment":
        return None

    raw = _text(previous, source)

    if not raw.startswith("/**"):
        return None

    between = source[previous.end_byte:node.start_byte]

    if between.strip():
        return None

    return raw


def _extract_source_block(
    node: Node,
    source: bytes
) -> str:

    start = node.start_byte
    end = node.end_byte

    line_start = source.rfind(b"\n", 0, start) + 1
    prefix = source[line_start:start]

    if not prefix.strip():
        start = line_start

    return (
        source[start:end]
        .decode("utf-8")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
    )


# =========================================================
# EXTRACCION PARA VALIDACION DOCUMENTAL
# =========================================================


def extract_methods_from_file(file_path: str) -> list[ExtractedMethod]:
    source = Path(file_path).read_text(encoding="utf-8")
    return extract_methods_from_source(source, file_path)


def extract_methods_from_source(
    source: str,
    file_path: str = "<memory>"
) -> list[ExtractedMethod]:

    source_bytes, root = _parse_source(source)

    methods: list[ExtractedMethod] = []

    for declaration in root.named_children:
        if declaration.type not in {
            "class_declaration",
            "enum_declaration",
        }:
            continue

        class_name = _field_text(
            declaration,
            "name",
            source_bytes
        )

        for method in _get_class_body(declaration):
            if method.type != "method_declaration":
                continue

            if method.child_by_field_name("body") is None:
                continue

            method_name = _field_text(
                method,
                "name",
                source_bytes
            )

            documented_parameters = _extract_parameters(
                method,
                source_bytes
            )

            parameters = [
                MethodParameter(
                    name=parameter["name"],
                    type=parameter["type"].removesuffix("...")
                )
                for parameter in documented_parameters
            ]

            return_type = _extract_return_type(
                method,
                source_bytes
            )

            modifiers = [
                modifier
                for modifier in _extract_modifiers(
                    method,
                    source_bytes
                )
                if modifier in _METHOD_MODIFIERS
            ]

            signature = _build_signature(
                method_name,
                modifiers,
                documented_parameters,
                return_type
            )

            methods.append(
                ExtractedMethod(
                    file_path=file_path,
                    class_name=class_name,
                    method_name=method_name,
                    signature=signature,
                    parameters=parameters,
                    return_type=return_type,
                    javadoc=parse_javadoc(
                        _extract_javadoc(method, source_bytes)
                    ),
                    method_body=_extract_source_block(
                        method,
                        source_bytes
                    ),
                    line_start=method.start_point.row + 1,
                    line_end=method.end_point.row + 1,
                )
            )

    return methods


# =========================================================
# EXTRACCION PARA EL MANUAL TECNICO
# =========================================================


def extract_classes_from_file(file_path: str) -> list[DocumentedClass]:
    source = Path(file_path).read_text(encoding="utf-8")
    return extract_classes_from_source(source, file_path)


def extract_classes_from_source(
    source: str,
    file_path: str = "<memory>"
) -> list[DocumentedClass]:

    source_bytes, root = _parse_source(source)

    package_name = ""
    imports: list[str] = []
    static_imports: list[str] = []

    for node in root.named_children:
        if node.type == "package_declaration":
            for child in node.named_children:
                if child.type in {
                    "identifier",
                    "scoped_identifier",
                }:
                    package_name = _normalize_qualified_name(
                        _text(child, source_bytes)
                    )

        elif node.type == "import_declaration":
            name_parts = [
                _text(child, source_bytes)
                for child in node.named_children
                if child.type in {
                    "identifier",
                    "scoped_identifier",
                }
            ]

            if not name_parts:
                continue

            imported_name = _normalize_qualified_name(
                name_parts[0]
            )

            if any(
                child.type in {"asterisk", "*"}
                for child in node.children
            ):
                imported_name += ".*"

            if any(
                child.type == "static"
                for child in node.children
            ):
                static_imports.append(imported_name)
            else:
                imports.append(imported_name)

    classes: list[DocumentedClass] = []

    for declaration in root.named_children:
        if declaration.type not in _CLASS_KINDS:
            continue

        classes.extend(
            _extract_documented_class(
                declaration,
                source_bytes,
                package_name,
                file_path,
                imports=imports,
                static_imports=static_imports
            )
        )

    return classes


def _extract_documented_class(
    declaration: Node,
    source: bytes,
    package_name: str,
    file_path: str,
    parent_name: str = "",
    imports: list[str] | None = None,
    static_imports: list[str] | None = None
) -> list[DocumentedClass]:

    class_name = _field_text(
        declaration,
        "name",
        source
    )

    local_name = (
        f"{parent_name}.{class_name}"
        if parent_name else class_name
    )

    qualified_name = (
        f"{package_name}.{local_name}"
        if package_name else local_name
    )

    class_id = f"{file_path}::{qualified_name}"

    modifiers = _extract_modifiers(declaration, source)

    javadoc = parse_javadoc(
        _extract_javadoc(declaration, source)
    ).to_dict()

    fields = _extract_class_fields(declaration, source)

    extends = _extract_type_list(
        declaration.child_by_field_name("superclass"),
        source
    )

    if declaration.type == "interface_declaration":
        extends = _extract_type_list(
            _child(declaration, "extends_interfaces"),
            source
        )

    implements = _extract_type_list(
        declaration.child_by_field_name("interfaces"),
        source
    )

    documented_class = DocumentedClass(
        id=class_id,
        name=class_name,
        qualified_name=qualified_name,
        package_name=package_name,
        file_path=file_path,
        kind=_CLASS_KINDS[declaration.type],
        visibility=_extract_visibility(modifiers),
        description=javadoc.get("description", ""),
        declared_author=javadoc.get("author", ""),
        javadoc=javadoc,
        annotations=_extract_annotations(declaration, source),
        modifiers=modifiers,
        extends=extends,
        implements=implements,
        imports=list(imports or []),
        static_imports=list(static_imports or []),
        fields=fields,
    )

    body = _get_class_body(declaration)

    for member in body:
        if member.type in _METHOD_TYPES:
            documented_class.methods.append(
                _extract_documented_method(
                    member,
                    source,
                    class_id,
                    declaration,
                    fields
                )
            )

    classes = [documented_class]

    for member in body:
        if member.type in _CLASS_KINDS:
            classes.extend(
                _extract_documented_class(
                    member,
                    source,
                    package_name,
                    file_path,
                    local_name,
                    imports=imports,
                    static_imports=static_imports
                )
            )

    return classes


def _extract_documented_method(
    method: Node,
    source: bytes,
    class_id: str,
    declaration: Node,
    fields: dict[str, str]
) -> DocumentedMethod:

    is_constructor = method.type in _CONSTRUCTOR_TYPES

    modifiers = _extract_modifiers(method, source)

    method_name = _field_text(method, "name", source)

    parameters = _extract_parameters(method, source)

    if method.type == "compact_constructor_declaration":
        parameters = _extract_parameters(
            declaration,
            source
        )

    return_type = (
        ""
        if is_constructor
        else _extract_return_type(method, source)
    )

    exceptions = _extract_type_list(
        _child(method, "throws"),
        source
    )

    signature = _build_signature(
        method_name,
        modifiers,
        parameters,
        return_type,
        exceptions
    )

    parameter_types = ",".join(
        parameter["type"]
        for parameter in parameters
    )

    method_kind = "constructor" if is_constructor else "method"

    method_id = (
        f"{class_id}::{method_kind}:"
        f"{method_name}({parameter_types})"
    )

    visibility = _extract_visibility(modifiers)

    if declaration.type in {
        "interface_declaration",
        "annotation_type_declaration",
    } and visibility == "package":
        visibility = "public"

    body = method.child_by_field_name("body")

    return DocumentedMethod(
        id=method_id,
        name=method_name,
        signature=signature,
        visibility=visibility,
        kind=method_kind,
        return_type=return_type,
        parameters=parameters,
        javadoc=parse_javadoc(
            _extract_javadoc(method, source)
        ).to_dict(),
        annotations=_extract_annotations(method, source),
        modifiers=modifiers,
        declared_exceptions=exceptions,
        references=_extract_method_references(
            method,
            source,
            fields,
            parameters
        ),
        line_start=method.start_point.row + 1,
        line_end=method.end_point.row + 1,
        has_body=body is not None,
    )


# =========================================================
# HELPERS DE EXTRACCION DOCUMENTAL
# =========================================================


def _get_class_body(declaration: Node) -> list[Node]:
    body = declaration.child_by_field_name("body")

    members: list[Node] = []

    for member in _named_children(body):
        if member.type == "enum_body_declarations":
            members.extend(_named_children(member))
        else:
            members.append(member)

    return members


def _extract_visibility(modifiers: list[str]) -> str:
    for visibility in ("public", "protected", "private"):
        if visibility in modifiers:
            return visibility

    return "package"


def _extract_modifiers(
    node: Node,
    source: bytes
) -> list[str]:

    modifiers = _child(node, "modifiers")

    if modifiers is None:
        return []

    return sorted({
        _text(child, source)
        for child in modifiers.children
        if child.type not in _ANNOTATION_TYPES
        and child.type not in _COMMENT_TYPES
    })


def _extract_annotations(
    node: Node,
    source: bytes
) -> list[str]:

    modifiers = _child(node, "modifiers")

    return [
        _field_text(annotation, "name", source)
        for annotation in _named_children(modifiers)
        if annotation.type in _ANNOTATION_TYPES
    ]


def _normalize_qualified_name(value: str) -> str:
    return re.sub(r"\s*\.\s*", ".", value.strip())


def _normalize_type(value: str) -> str:
    value = re.sub(r"\s+", " ", value.strip())
    value = re.sub(r"\s*\.\s*", ".", value)
    value = re.sub(r"\s*<\s*", "<", value)
    value = re.sub(r"\s*>\s*", ">", value)
    value = re.sub(r"\s*,\s*", ", ", value)
    value = re.sub(r"\s*\[\s*\]", "[]", value)

    return value


def _documentation_type_to_string(
    node: Node | None,
    source: bytes
) -> str:

    if node is None:
        return "void"

    if node.type == "annotated_type":
        children = [
            child
            for child in _named_children(node)
            if child.type not in _ANNOTATION_TYPES
        ]

        if children:
            return _documentation_type_to_string(
                children[-1],
                source
            )

    if node.type == "array_type":
        element = node.child_by_field_name("element")
        dimensions = node.child_by_field_name("dimensions")

        return (
            _documentation_type_to_string(element, source)
            + "[]" * _count_dimensions(dimensions)
        )

    if node.type == "generic_type":
        children = _named_children(node)

        if len(children) >= 2:
            base = _documentation_type_to_string(
                children[0],
                source
            )

            arguments = _child(node, "type_arguments")

            if arguments is not None:
                parts = [
                    _documentation_type_to_string(
                        argument,
                        source
                    )
                    for argument in _named_children(arguments)
                ]

                return f"{base}<{', '.join(parts)}>"

    return _normalize_type(_text(node, source))


def _extract_type_list(
    node: Node | None,
    source: bytes
) -> list[str]:

    if node is None:
        return []

    result: list[str] = []

    for child in _named_children(node):
        if child.type == "type_list":
            result.extend(
                _extract_type_list(child, source)
            )
        else:
            result.append(
                _documentation_type_to_string(
                    child,
                    source
                )
            )

    return result


def _count_dimensions(node: Node | None) -> int:
    if node is None:
        return 0

    return sum(
        child.type == "["
        for child in node.children
    )


def _extract_return_type(
    method: Node,
    source: bytes
) -> str:

    return_type = _documentation_type_to_string(
        method.child_by_field_name("type"),
        source
    )

    dimensions = method.child_by_field_name("dimensions")

    return return_type + "[]" * _count_dimensions(dimensions)


def _extract_parameters(
    method: Node,
    source: bytes
) -> list[dict[str, str]]:

    parameters = method.child_by_field_name("parameters")

    return _parse_parameters(parameters, source)


def _parse_parameters(
    parameters: Node | None,
    source: bytes
) -> list[dict[str, str]]:

    result: list[dict[str, str]] = []

    for parameter in _named_children(parameters):
        if parameter.type == "formal_parameter":
            name = _field_text(parameter, "name", source)

            parameter_type = _documentation_type_to_string(
                parameter.child_by_field_name("type"),
                source
            )

            parameter_type += "[]" * _count_dimensions(
                parameter.child_by_field_name("dimensions")
            )

        elif parameter.type == "spread_parameter":
            declarator = _child(
                parameter,
                "variable_declarator"
            )

            if declarator is None:
                continue

            name = _field_text(
                declarator,
                "name",
                source
            )

            type_node = parameter.child_by_field_name("type")

            if type_node is None:
                type_node = next(
                    (
                        child
                        for child in _named_children(parameter)
                        if child.type not in {
                            "modifiers",
                            "variable_declarator",
                            *_ANNOTATION_TYPES,
                        }
                    ),
                    None
                )

            parameter_type = (
                _documentation_type_to_string(type_node, source)
                + "..."
            )

        else:
            continue

        if name:
            result.append({
                "name": name,
                "type": parameter_type,
            })

    return result


def _build_signature(
    method_name: str,
    modifiers: list[str],
    parameters: list[dict[str, str]],
    return_type: str,
    exceptions: list[str] | None = None
) -> str:

    parts = list(modifiers)

    if return_type:
        parts.append(return_type)

    params = ", ".join(
        f"{parameter['type']} {parameter['name']}"
        for parameter in parameters
    )

    parts.append(f"{method_name}({params})")

    if exceptions:
        parts.append(f"throws {', '.join(exceptions)}")

    return " ".join(parts)


# =========================================================
# EXTRACCION DE ATRIBUTOS Y TIPOS
# =========================================================


def _extract_class_fields(
    declaration: Node,
    source: bytes
) -> dict[str, str]:

    fields: dict[str, str] = {}

    if declaration.type == "record_declaration":
        for parameter in _extract_parameters(declaration, source):
            fields[parameter["name"]] = (
                parameter["type"].replace("...", "[]")
            )

    for member in _get_class_body(declaration):
        if member.type not in {
            "field_declaration",
            "constant_declaration",
        }:
            continue

        declared_type = _documentation_type_to_string(
            member.child_by_field_name("type"),
            source
        )

        for variable in member.children_by_field_name("declarator"):
            name = _field_text(variable, "name", source)

            dimensions = variable.child_by_field_name("dimensions")

            fields[name] = (
                declared_type
                + "[]" * _count_dimensions(dimensions)
            )

    return fields


def _extract_parameter_types(
    parameters: list[dict[str, str]]
) -> dict[str, str]:

    return {
        parameter["name"]: parameter["type"].replace("...", "[]")
        for parameter in parameters
    }


# =========================================================
# EXTRACCION DE REFERENCIAS ENTRE METODOS
# =========================================================


def _get_invocation_id(node: Node | None) -> str:
    if node is None:
        return ""

    return f"{node.start_byte}:{node.end_byte}"


def _get_expression_invocation_id(node: Node | None) -> str:
    while node is not None:
        if node.type == "method_invocation":
            return _get_invocation_id(node)

        if node.type != "parenthesized_expression":
            return ""

        children = _named_children(node)

        if len(children) != 1:
            return ""

        node = children[0]

    return ""


def _extract_method_references(
    method: Node,
    source: bytes,
    fields: dict[str, str] | None = None,
    parameters: list[dict[str, str]] | None = None
) -> list[MethodReference]:

    references: list[MethodReference] = []

    body = method.child_by_field_name("body")

    if body is None:
        return references

    fields = fields or {}

    if parameters is None:
        parameters = _extract_parameters(method, source)

    scopes = [_extract_parameter_types(parameters)]

    def visible_types() -> dict[str, str]:
        result = dict(fields)

        for scope in scopes:
            result.update(scope)

        return result

    def visit_children(node: Node) -> None:
        for child in _named_children(node):
            visit(child)

    def visit_scope(node: Node) -> None:
        scopes.append({})

        try:
            visit_children(node)
        finally:
            scopes.pop()

    def visit_declaration(node: Node) -> None:
        declared_type = _documentation_type_to_string(
            node.child_by_field_name("type"),
            source
        )

        for variable in node.children_by_field_name("declarator"):
            name = _field_text(variable, "name", source)
            initializer = variable.child_by_field_name("value")

            variable_type = (
                declared_type
                + "[]" * _count_dimensions(
                    variable.child_by_field_name("dimensions")
                )
            )

            if declared_type == "var":
                variable_type = _infer_argument_type(
                    initializer,
                    source,
                    visible_types(),
                    fields
                )

            scopes[-1][name] = variable_type

            visit(initializer)

    def visit_resource(node: Node) -> None:
        name = _field_text(node, "name", source)
        type_node = node.child_by_field_name("type")
        value = node.child_by_field_name("value")

        if name and type_node is not None:
            declared_type = _documentation_type_to_string(
                type_node,
                source
            )

            if declared_type == "var":
                declared_type = _infer_argument_type(
                    value,
                    source,
                    visible_types(),
                    fields
                )

            scopes[-1][name] = declared_type

            visit(value)
        else:
            visit_children(node)

    def visit_enhanced_for(node: Node) -> None:
        visit(node.child_by_field_name("value"))

        scopes.append({})

        try:
            name = _field_text(node, "name", source)

            declared_type = _documentation_type_to_string(
                node.child_by_field_name("type"),
                source
            )

            if declared_type == "var":
                declared_type = ""

            declared_type += "[]" * _count_dimensions(
                node.child_by_field_name("dimensions")
            )

            if name:
                scopes[-1][name] = declared_type

            visit(node.child_by_field_name("body"))
        finally:
            scopes.pop()

    def visit_catch(node: Node) -> None:
        scopes.append({})

        try:
            parameter = _child(
                node,
                "catch_formal_parameter"
            )

            if parameter is not None:
                name = _field_text(
                    parameter,
                    "name",
                    source
                )

                catch_type = _child(parameter, "catch_type")

                exception_types = _named_children(catch_type)

                scopes[-1][name] = (
                    _documentation_type_to_string(
                        exception_types[0],
                        source
                    )
                    if len(exception_types) == 1
                    else ""
                )

            visit(node.child_by_field_name("body"))
        finally:
            scopes.pop()

    def visit_try(node: Node) -> None:
        scopes.append({})

        try:
            resources = node.child_by_field_name("resources")

            if resources is None:
                resources = _child(
                    node,
                    "resource_specification"
                )

            visit(resources)
            visit(node.child_by_field_name("body"))
        finally:
            scopes.pop()

        for child in _named_children(node):
            if child.type in {
                "catch_clause",
                "finally_clause",
            }:
                visit(child)

    def visit_lambda(node: Node) -> None:
        scopes.append({})

        try:
            lambda_parameters = node.child_by_field_name(
                "parameters"
            )

            if lambda_parameters is not None:
                if lambda_parameters.type == "identifier":
                    scopes[-1][
                        _text(lambda_parameters, source)
                    ] = ""

                elif lambda_parameters.type == "inferred_parameters":
                    for parameter in _named_children(
                        lambda_parameters
                    ):
                        if parameter.type == "identifier":
                            scopes[-1][
                                _text(parameter, source)
                            ] = ""

                else:
                    for parameter in _parse_parameters(
                        lambda_parameters,
                        source
                    ):
                        parameter_type = parameter["type"]

                        if parameter_type == "var":
                            parameter_type = ""

                        scopes[-1][parameter["name"]] = (
                            parameter_type.replace("...", "[]")
                        )

            visit(node.child_by_field_name("body"))
        finally:
            scopes.pop()

    def visit_invocation(node: Node) -> None:
        object_node = node.child_by_field_name("object")

        qualifier = _extract_qualifier(
            object_node,
            source
        )

        if any(
            child.type == "super"
            for child in node.children
        ):
            qualifier = "super"

        if object_node is not None:
            visit(object_node)

        variables = visible_types()

        qualifier_type, qualifier_kind = _infer_qualifier_type(
            qualifier,
            variables,
            fields
        )

        arguments = _named_children(
            node.child_by_field_name("arguments")
        )

        references.append(
            MethodReference(
                name=_field_text(node, "name", source),
                qualifier=qualifier,
                qualifier_type=qualifier_type,
                qualifier_kind=qualifier_kind,
                argument_count=len(arguments),
                argument_types=[
                    _infer_argument_type(
                        argument,
                        source,
                        variables,
                        fields
                    )
                    for argument in arguments
                ],
                invocation_id=_get_invocation_id(node),
                argument_invocation_ids=[
                    _get_expression_invocation_id(argument)
                    for argument in arguments
                ],
                qualifier_invocation_id=(
                    _get_expression_invocation_id(object_node)
                ),
            )
        )

        for argument in arguments:
            visit(argument)

    def visit_switch_rule(node: Node) -> None:
        scopes.append({})

        try:
            visit_children(node)
        finally:
            scopes.pop()

    def visit_pattern(node: Node) -> None:
        # Pattern matching introduces flow-dependent scopes.
        # Do not infer a type without sufficient evidence.
        name = _field_text(node, "name", source)

        if name:
            scopes[-1][name] = ""

    def visit(node: Node | None) -> None:
        if node is None:
            return

        node_type = node.type

        if (
            node_type in _CLASS_KINDS
            or node_type in _METHOD_TYPES
            or node_type in _COMMENT_TYPES
            or node_type in _ANNOTATION_TYPES
        ):
            return

        if node_type in {
            "class_body",
            "enum_body",
            "interface_body",
            "annotation_type_body",
        }:
            return

        if node_type in {
            "block",
            "constructor_body",
            "for_statement",
            "switch_block",
        }:
            visit_scope(node)
            return

        if node_type == "local_variable_declaration":
            visit_declaration(node)
            return

        if node_type == "resource":
            visit_resource(node)
            return

        if node_type == "enhanced_for_statement":
            visit_enhanced_for(node)
            return

        if node_type == "catch_clause":
            visit_catch(node)
            return

        if node_type in {
            "try_statement",
            "try_with_resources_statement",
        }:
            visit_try(node)
            return

        if node_type == "lambda_expression":
            visit_lambda(node)
            return

        if node_type == "method_invocation":
            visit_invocation(node)
            return

        if node_type == "switch_rule":
            visit_switch_rule(node)
            return

        if node_type in {
            "type_pattern",
            "record_pattern",
        }:
            visit_pattern(node)
            return

        visit_children(node)

    visit(body)

    return references


def _extract_qualifier(
    node: Node | None,
    source: bytes
) -> str:

    if node is None:
        return ""

    if node.type in {
        "identifier",
        "scoped_identifier",
        "this",
        "super",
    }:
        return _normalize_qualified_name(
            _text(node, source)
        )

    if node.type == "field_access":
        object_node = node.child_by_field_name("object")

        qualifier = _extract_qualifier(
            object_node,
            source
        )

        if qualifier == "<expression>":
            return qualifier

        field_name = _field_text(node, "field", source)

        if qualifier and field_name:
            return f"{qualifier}.{field_name}"

    return "<expression>"


def _infer_qualifier_type(
    qualifier: str,
    variables: dict[str, str],
    fields: dict[str, str]
) -> tuple[str, str]:

    if qualifier in ("", "this"):
        return "", "current"

    if qualifier == "super":
        return "", "super"

    if qualifier == "<expression>":
        return "", "expression"

    if qualifier in variables:
        return variables[qualifier], "instance"

    if qualifier.startswith("this."):
        field_name = qualifier[5:]

        if field_name in fields:
            return fields[field_name], "instance"

    # A qualified name can identify a class, an inherited
    # field or an external object. Do not assume its type.
    return "", "unknown"


def _infer_argument_type(
    argument: Node | None,
    source: bytes,
    variables: dict[str, str],
    fields: dict[str, str] | None = None
) -> str:

    if argument is None:
        return ""

    fields = fields or {}

    node_type = argument.type

    if node_type == "identifier":
        return variables.get(
            _text(argument, source),
            ""
        )

    if node_type == "field_access":
        object_node = argument.child_by_field_name("object")

        if object_node is not None and object_node.type == "this":
            field_name = _field_text(
                argument,
                "field",
                source
            )

            return fields.get(field_name, "")

        return ""

    if node_type in {"true", "false", "boolean_literal"}:
        return "boolean"

    if node_type == "null_literal":
        return ""

    if node_type in {"string_literal", "text_block"}:
        return "String"

    if node_type == "character_literal":
        return "char"

    if node_type in {
        "decimal_integer_literal",
        "hex_integer_literal",
        "octal_integer_literal",
        "binary_integer_literal",
    }:
        value = _text(argument, source)

        return "long" if value.endswith(("l", "L")) else "int"

    if node_type in {
        "decimal_floating_point_literal",
        "hex_floating_point_literal",
    }:
        value = _text(argument, source)

        return "float" if value.endswith(("f", "F")) else "double"

    if node_type == "cast_expression":
        type_node = argument.child_by_field_name("type")

        if type_node is not None:
            return _documentation_type_to_string(
                type_node,
                source
            )

        return ""

    if node_type == "object_creation_expression":
        type_node = argument.child_by_field_name("type")

        if type_node is not None:
            return _documentation_type_to_string(
                type_node,
                source
            )

        return ""

    if node_type == "array_creation_expression":
        type_node = argument.child_by_field_name("type")

        declared_type = _documentation_type_to_string(
            type_node,
            source
        )

        dimensions = 0

        for child in argument.named_children:
            if child.type in {
                "dimensions",
                "dimensions_expr",
            }:
                dimensions += _count_dimensions(child)

        return declared_type + "[]" * dimensions

    if node_type == "parenthesized_expression":
        children = _named_children(argument)

        if len(children) == 1:
            return _infer_argument_type(
                children[0],
                source,
                variables,
                fields
            )

    # Complex expressions require additional type resolution.
    return ""


# =========================================================
# PARSER DE JAVADOC EXISTENTE
# =========================================================


def parse_javadoc(raw_javadoc: str | None) -> JavadocInfo:
    if not raw_javadoc:
        return JavadocInfo(
            exists=False,
            description="",
            params=[],
            return_value=""
        )

    lines = _clean_javadoc_lines(raw_javadoc)

    description_lines = []
    params = []
    return_value = ""

    tags = {
        "purpose": "",
        "inputs": "",
        "outputs": "",
        "example": "",
        "uses": [],
        "precondition": "",
        "postcondition": "",
        "sideEffects": "",
        "businessRule": "",
        "ticket": "",
        "requirements": "",
        "notes": "",
        "since": "",
        "deprecated": "",
        "author": "",
        "throws": []
    }

    current_tag = None
    current_buffer = []
    current_param_name = None

    def flush():
        nonlocal current_tag, current_buffer, current_param_name, return_value

        text = " ".join(current_buffer).strip()

        if not text:
            current_tag = None
            current_buffer = []
            return

        if current_tag == "param" and current_param_name:
            params.append(
                ParameterDoc(
                    name=current_param_name,
                    description=text
                )
            )

        elif current_tag == "return":
            return_value = text

        elif current_tag == "throws":
            tags["throws"].append(text)

        elif current_tag in tags:
            if isinstance(tags[current_tag], list):
                tags[current_tag].append(text)
            else:
                tags[current_tag] = text

        elif current_tag is None:
            description_lines.append(text)

        current_tag = None
        current_buffer = []
        current_param_name = None

    for line in lines:
        line = line.strip()

        if not line:
            continue

        if line.startswith("@param"):
            flush()

            match = re.match(r"@param\s+(\w+)\s*(.*)", line)

            current_tag = "param"
            current_param_name = match.group(1) if match else None
            current_buffer = [match.group(2)] if match and match.group(2) else []

            continue

        if line.startswith("@return"):
            flush()
            current_tag = "return"
            current_buffer = [line.replace("@return", "").strip()]
            continue

        if line.startswith("@throws"):
            flush()
            current_tag = "throws"
            current_buffer = [line.replace("@throws", "").strip()]
            continue

        match = re.match(r"@(\w+)\s*(.*)", line)

        if match:
            flush()

            tag_name = match.group(1)
            content = match.group(2)

            current_tag = tag_name
            current_buffer = [content] if content else []

            continue

        current_buffer.append(line)

    flush()

    description = " ".join(description_lines).strip()

    jd = JavadocInfo(
        exists=True,
        description=description,
        params=params,
        return_value=return_value
    )

    jd.extra_tags = tags

    return jd


def _clean_javadoc_lines(raw_javadoc: str) -> list[str]:
    content = raw_javadoc.strip()

    if content.startswith("/**"):
        content = content[3:]

    if content.endswith("*/"):
        content = content[:-2]

    result: list[str] = []

    for line in content.splitlines():
        stripped = line.strip()

        if stripped.startswith("*"):
            stripped = stripped[1:].lstrip()

        result.append(stripped)

    return result