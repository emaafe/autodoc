from __future__ import annotations

import re
from pathlib import Path

import javalang

from analyzer.models import ExtractedMethod, JavadocInfo, MethodParameter, ParameterDoc
from analyzer.documentation_models import (
    DocumentedClass,
    DocumentedMethod,
    MethodReference,
)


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


# =========================================================
# EXTRACCION PARA VALIDACION DOCUMENTAL
# =========================================================


def extract_methods_from_file(file_path: str) -> list[ExtractedMethod]:
    """
    Extract analyzable methods from a Java file.

    Current rules:
    - include methods with body
    - exclude constructors
    - exclude interface methods without body
    - include public/private/protected methods
    """
    source = Path(file_path).read_text(encoding="utf-8")
    return extract_methods_from_source(source=source, file_path=file_path)


def extract_methods_from_source(
    source: str,
    file_path: str = "<memory>"
) -> list[ExtractedMethod]:

    tree = javalang.parse.parse(source)
    tokens = list(javalang.tokenizer.tokenize(source))

    lines = source.splitlines()
    methods: list[ExtractedMethod] = []

    for class_decl in tree.types:
        if not isinstance(
            class_decl,
            (
                javalang.tree.ClassDeclaration,
                javalang.tree.EnumDeclaration,
            )
        ):
            continue

        class_name = class_decl.name

        for method in class_decl.methods:
            if not _is_analyzable_method(method):
                continue

            line_start = _find_method_start_line(lines, method)
            line_end = _find_method_end_line(tokens, method)

            method_body = _extract_block_from_lines(
                lines,
                line_start,
                line_end
            )

            javadoc_info = parse_javadoc(
                getattr(method, "documentation", None)
            )

            parameters = [
                MethodParameter(
                    name=param.name,
                    type=_type_to_string(param.type),
                )
                for param in method.parameters
            ]

            return_type = (
                _type_to_string(method.return_type)
                if method.return_type
                else "void"
            )

            extracted = ExtractedMethod(
                file_path=file_path,
                class_name=class_name,
                method_name=method.name,
                signature=_build_signature(method, return_type),
                parameters=parameters,
                return_type=return_type,
                javadoc=javadoc_info,
                method_body=method_body,
                line_start=line_start,
                line_end=line_end,
            )

            methods.append(extracted)

    return methods


# =========================================================
# EXTRACCION PARA EL MANUAL TECNICO
# =========================================================


def extract_classes_from_file(file_path: str) -> list[DocumentedClass]:
    """
    Extract structural and documentary information from a Java file.
    """
    source = Path(file_path).read_text(encoding="utf-8")
    return extract_classes_from_source(source, file_path)


def extract_classes_from_source(
    source: str,
    file_path: str = "<memory>"
) -> list[DocumentedClass]:

    tree = javalang.parse.parse(source)
    package_name = tree.package.name if tree.package else ""

    classes: list[DocumentedClass] = []

    for declaration in tree.types:
        classes.extend(
            _extract_documented_class(
                declaration,
                package_name,
                file_path
            )
        )

    return classes


def _extract_documented_class(
    declaration,
    package_name: str,
    file_path: str,
    parent_name: str = ""
) -> list[DocumentedClass]:

    supported_types = (
        javalang.tree.ClassDeclaration,
        javalang.tree.InterfaceDeclaration,
        javalang.tree.EnumDeclaration,
        javalang.tree.AnnotationDeclaration,
    )

    if not isinstance(declaration, supported_types):
        return []

    class_name = declaration.name

    local_name = (
        f"{parent_name}.{class_name}"
        if parent_name else class_name
    )

    qualified_name = (
        f"{package_name}.{local_name}"
        if package_name else local_name
    )

    class_id = f"{file_path}::{qualified_name}"

    modifiers = sorted(declaration.modifiers or [])
    annotations = _extract_annotations(declaration)

    javadoc = parse_javadoc(
        getattr(declaration, "documentation", None)
    ).to_dict()

    documented_class = DocumentedClass(
        id=class_id,
        name=class_name,
        qualified_name=qualified_name,
        package_name=package_name,
        file_path=file_path,
        kind=_detect_class_kind(declaration),
        visibility=_extract_visibility(modifiers),
        description=javadoc.get("description", ""),
        declared_author=javadoc.get("author", ""),
        javadoc=javadoc,
        annotations=annotations,
        modifiers=modifiers,
        extends=_extract_type_list(
            getattr(declaration, "extends", None)
        ),
        implements=_extract_type_list(
            getattr(declaration, "implements", None)
        ),
    )

    body = _get_class_body(declaration)

    for member in body:
        if isinstance(
            member,
            (
                javalang.tree.MethodDeclaration,
                javalang.tree.ConstructorDeclaration,
                javalang.tree.AnnotationMethod,
            )
        ):
            documented_class.methods.append(
                _extract_documented_method(
                    member,
                    class_id,
                    declaration
                )
            )

    classes = [documented_class]

    for member in body:
        if isinstance(member, supported_types):
            classes.extend(
                _extract_documented_class(
                    member,
                    package_name,
                    file_path,
                    local_name
                )
            )

    return classes


def _extract_documented_method(
    method,
    class_id: str,
    declaration
) -> DocumentedMethod:

    is_constructor = isinstance(
        method,
        javalang.tree.ConstructorDeclaration
    )

    modifiers = sorted(method.modifiers or [])
    parameters = []

    for param in getattr(method, "parameters", []) or []:
        param_type = _documentation_type_to_string(param.type)

        if getattr(param, "varargs", False):
            param_type += "..."

        parameters.append({
            "name": param.name,
            "type": param_type
        })

    return_type = ""

    if not is_constructor:
        return_type = _documentation_type_to_string(
            getattr(method, "return_type", None)
        )

    signature = _build_documentation_signature(
        method,
        modifiers,
        parameters,
        return_type,
        is_constructor
    )

    parameter_types = ",".join(
        parameter["type"]
        for parameter in parameters
    )

    method_kind = "constructor" if is_constructor else "method"

    method_id = (
        f"{class_id}::{method_kind}:"
        f"{method.name}({parameter_types})"
    )

    visibility = _extract_visibility(modifiers)

    if isinstance(
        declaration,
        (
            javalang.tree.InterfaceDeclaration,
            javalang.tree.AnnotationDeclaration,
        )
    ) and visibility == "package":
        visibility = "public"

    return DocumentedMethod(
        id=method_id,
        name=method.name,
        signature=signature,
        visibility=visibility,
        kind=method_kind,
        return_type=return_type,
        parameters=parameters,
        javadoc=parse_javadoc(
            getattr(method, "documentation", None)
        ).to_dict(),
        annotations=_extract_annotations(method),
        modifiers=modifiers,
        declared_exceptions=_extract_type_list(
            getattr(method, "throws", None)
        ),
        references=_extract_method_references(method),
        line_start=method.position.line if method.position else None,
        line_end=None,
        has_body=getattr(method, "body", None) is not None,
    )


# =========================================================
# HELPERS DE EXTRACCION DOCUMENTAL
# =========================================================


def _get_class_body(declaration) -> list:
    body = getattr(declaration, "body", None)

    if isinstance(body, list):
        return body

    return getattr(body, "declarations", []) or []


def _detect_class_kind(declaration) -> str:
    if isinstance(declaration, javalang.tree.InterfaceDeclaration):
        return "interface"

    if isinstance(declaration, javalang.tree.EnumDeclaration):
        return "enum"

    if isinstance(declaration, javalang.tree.AnnotationDeclaration):
        return "annotation"

    return "class"


def _extract_visibility(modifiers: list[str]) -> str:
    for visibility in ("public", "protected", "private"):
        if visibility in modifiers:
            return visibility

    return "package"


def _extract_annotations(node) -> list[str]:
    return [
        annotation.name
        for annotation in getattr(node, "annotations", []) or []
    ]


def _extract_type_list(value) -> list[str]:
    if value is None:
        return []

    if not isinstance(value, list):
        value = [value]

    return [
        _documentation_type_to_string(item)
        for item in value
    ]


def _documentation_type_to_string(type_node) -> str:
    if type_node is None:
        return "void"

    if isinstance(type_node, str):
        return type_node

    name = getattr(type_node, "name", None)

    if not name:
        return str(type_node)

    arguments = getattr(type_node, "arguments", None)

    if arguments:
        parts = []

        for argument in arguments:
            argument_type = getattr(argument, "type", None)
            pattern = getattr(argument, "pattern_type", None)

            if argument_type is None:
                parts.append("?")
            else:
                text = _documentation_type_to_string(argument_type)

                if pattern in ("extends", "super"):
                    text = f"? {pattern} {text}"

                parts.append(text)

        name += f"<{', '.join(parts)}>"

    sub_type = getattr(type_node, "sub_type", None)

    if sub_type is not None:
        name += "." + _documentation_type_to_string(sub_type)

    dimensions = getattr(type_node, "dimensions", None) or []

    return name + "[]" * len(dimensions)


def _build_documentation_signature(
    method,
    modifiers: list[str],
    parameters: list[dict],
    return_type: str,
    is_constructor: bool
) -> str:

    parts = list(modifiers)

    if not is_constructor:
        parts.append(return_type)

    params = ", ".join(
        f"{parameter['type']} {parameter['name']}"
        for parameter in parameters
    )

    parts.append(f"{method.name}({params})")

    exceptions = _extract_type_list(
        getattr(method, "throws", None)
    )

    if exceptions:
        parts.append(f"throws {', '.join(exceptions)}")

    return " ".join(parts)


def _extract_method_references(method) -> list[MethodReference]:
    references: list[MethodReference] = []

    if getattr(method, "body", None) is None:
        return references

    invocation_types = (
        javalang.tree.MethodInvocation,
        javalang.tree.SuperMethodInvocation,
    )

    parameter_types = {
        param.name: _documentation_type_to_string(param.type)
        for param in getattr(method, "parameters", []) or []
    }

    for path, node in method:
        if not isinstance(node, invocation_types):
            continue

        if any(
            isinstance(
                parent,
                (
                    javalang.tree.TypeDeclaration,
                    javalang.tree.MethodDeclaration,
                    javalang.tree.ConstructorDeclaration,
                    javalang.tree.ClassCreator,
                )
            )
            and parent is not method
            for parent in path
        ):
            continue

        qualifier = getattr(node, "qualifier", "") or ""

        if isinstance(node, javalang.tree.SuperMethodInvocation):
            qualifier = "super"

        # Selector invocations can belong to chained expressions.
        # Do not interpret them as calls to the current class.
        if any(
            isinstance(parent, javalang.tree.Primary)
            and node in (getattr(parent, "selectors", None) or [])
            for parent in path
        ):
            qualifier = "<expression>"

        arguments = getattr(node, "arguments", []) or []

        references.append(
            MethodReference(
                name=node.member,
                qualifier=qualifier,
                argument_count=len(arguments),
                argument_types=[
                    _infer_argument_type(argument, parameter_types)
                    for argument in arguments
                ],
            )
        )

    return references


def _infer_argument_type(
    argument,
    parameter_types: dict[str, str]
) -> str:

    if isinstance(argument, javalang.tree.Literal):
        value = argument.value

        if value in ("true", "false"):
            return "boolean"

        if value == "null":
            return ""

        if value.startswith('"'):
            return "String"

        if value.startswith("'"):
            return "char"

        normalized = value.replace("_", "")

        if re.fullmatch(r"[0-9]+[lL]", normalized):
            return "long"

        if re.fullmatch(r"[0-9]+", normalized):
            return "int"

        if re.fullmatch(
            r"(?:\d+\.\d*|\.\d+|\d+)[fF]",
            normalized
        ):
            return "float"

        if re.fullmatch(
            r"(?:\d+\.\d*|\.\d+)(?:[dD])?",
            normalized
        ):
            return "double"

    if isinstance(argument, javalang.tree.Cast):
        return _documentation_type_to_string(argument.type)

    # Other expressions require additional type resolution.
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
            params.append(ParameterDoc(name=current_param_name, description=text))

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


# =========================================================
# HELPERS DE VALIDACION
# =========================================================


def _is_analyzable_method(method: javalang.tree.MethodDeclaration) -> bool:
    if method.body is None:
        return False

    return True


def _find_method_start_line(
    lines: list[str],
    method: javalang.tree.MethodDeclaration
) -> int:
    """
    Finds the first line of the method declaration,
    including annotations.
    """

    if method.position is None:
        raise ValueError(
            f"Missing source position for method: {method.name}"
        )

    start_line = method.position.line

    for annotation in method.annotations or []:
        if annotation.position is not None:
            start_line = min(
                start_line,
                annotation.position.line
            )

    # Include modifiers placed on preceding lines.

    index = start_line - 2

    while index >= 0:
        previous = lines[index].strip()

        if previous and all(
            part in _METHOD_MODIFIERS
            for part in previous.split()
        ):
            start_line = index + 1
            index -= 1
            continue

        break

    return start_line


def _find_method_end_line(
    tokens: list,
    method: javalang.tree.MethodDeclaration
) -> int:
    """
    Finds the closing brace of a Java method using
    lexical tokens instead of raw characters.
    """

    if method.position is None:
        raise ValueError(
            f"Missing source position for method: {method.name}"
        )

    method_position = (
        method.position.line,
        method.position.column,
    )

    brace_count = 0
    parenthesis_count = 0
    started = False

    for token in tokens:
        if token.position is None:
            continue

        token_position = (
            token.position.line,
            token.position.column,
        )

        if token_position < method_position:
            continue

        if not isinstance(
            token,
            javalang.tokenizer.Separator
        ):
            continue

        value = token.value

        if not started:
            if value == "(":
                parenthesis_count += 1

            elif value == ")":
                parenthesis_count -= 1

            elif value == "{" and parenthesis_count == 0:
                started = True
                brace_count = 1

            continue

        if value == "{":
            brace_count += 1

        elif value == "}":
            brace_count -= 1

            if brace_count == 0:
                return token.position.line

    raise ValueError(
        f"Could not determine method end: {method.name}"
    )


def _extract_block_from_lines(
    lines: list[str],
    start_line: int,
    end_line: int
) -> str:
    return "\n".join(lines[start_line - 1 : end_line])


def _extract_javadoc_before_line(
    lines: list[str],
    start_line: int
) -> str | None:
    """
    Extract the Javadoc block immediately preceding the method, ignoring annotations
    and blank lines between the Javadoc and the method.
    """
    idx = start_line - 2

    while idx >= 0 and not lines[idx].strip():
        idx -= 1

    while idx >= 0 and lines[idx].strip().startswith("@"):
        idx -= 1

    if idx < 0 or "*/" not in lines[idx]:
        return None

    end_idx = idx

    while idx >= 0 and "/**" not in lines[idx]:
        idx -= 1

    if idx < 0:
        return None

    start_idx = idx

    return "\n".join(lines[start_idx : end_idx + 1])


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


def _type_to_string(type_node: object | None) -> str:
    if type_node is None:
        return "void"

    if isinstance(type_node, str):
        return type_node

    name = getattr(type_node, "name", None)

    if not name:
        return str(type_node)

    dimensions = getattr(type_node, "dimensions", None) or []
    suffix = "[]" * len(dimensions)

    arguments = getattr(type_node, "arguments", None)

    if arguments:
        parts = []

        for arg in arguments:
            arg_type = getattr(arg, "type", None)

            if arg_type is not None:
                parts.append(_type_to_string(arg_type))
            else:
                parts.append(str(arg))

        return f"{name}<{', '.join(parts)}>{suffix}"

    return f"{name}{suffix}"


def _build_signature(
    method: javalang.tree.MethodDeclaration,
    return_type: str
) -> str:
    modifiers = sorted(method.modifiers.intersection(_METHOD_MODIFIERS))
    modifiers_part = " ".join(modifiers)

    params = []

    for param in method.parameters:
        param_type = _type_to_string(param.type)

        if getattr(param, "varargs", False):
            param_type = f"{param_type}..."

        params.append(f"{param_type} {param.name}")

    signature_parts = []

    if modifiers_part:
        signature_parts.append(modifiers_part)

    signature_parts.append(return_type)
    signature_parts.append(f"{method.name}({', '.join(params)})")

    return " ".join(signature_parts)
