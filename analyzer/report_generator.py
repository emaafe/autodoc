
from __future__ import annotations

import hashlib

from pathlib import Path
from typing import Any
from datetime import datetime
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, LETTER
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm

from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    PageBreak,
    LongTable,
    TableStyle,
    KeepTogether,
)

from reportlab.platypus.tableofcontents import TableOfContents

from analyzer.documentation_models import ProjectDocumentation
from analyzer.documentation_policy_loader import (
    load_documentation_policy,
    get_format_policy,
)


# =========================================================
# CONFIGURACION
# =========================================================


_PRIMARY = colors.HexColor("#18344e")
_ACCENT = colors.HexColor("#1769aa")
_TEXT = colors.HexColor("#263445")
_MUTED = colors.HexColor("#64748b")
_BORDER = colors.HexColor("#dce3eb")
_BACKGROUND = colors.HexColor("#f0f4f8")
_ALTERNATE = colors.HexColor("#f5f7fa")


_SECTION_TITLES = {
    "cover": "Portada",
    "index": "Índice general",
    "project_information": "Información del proyecto",
    "technologies": "Tecnologías",
    "project_structure": "Estructura del proyecto",
    "dependencies": "Dependencias",
    "components": "Componentes",
    "classes": "Documentación de clases",
    "methods": "Documentación de métodos",
    "git_history": "Historial de cambios",
}


_METHOD_TAGS = {
    "examples": ("example", "Ejemplos de uso"),
    "requirements": ("requirements", "Requerimientos"),
    "side_effects": ("sideEffects", "Efectos secundarios"),
    "preconditions": ("precondition", "Precondiciones"),
    "postconditions": ("postcondition", "Postcondiciones"),
    "business_rules": ("businessRule", "Reglas de negocio"),
    "tickets": ("ticket", "Trazabilidad"),
    "since": ("since", "Versión de incorporación"),
    "deprecated": ("deprecated", "Obsolescencia"),
    "notes": ("notes", "Notas"),
    "authors": ("author", "Autor declarado"),
    "purpose": ("purpose", "Propósito adicional"),
    "inputs": ("inputs", "Entradas"),
    "outputs": ("outputs", "Salidas"),
}


# =========================================================
# DOCUMENTO E INDICE DINAMICO
# =========================================================


class DocumentationPDF(SimpleDocTemplate):

    def __init__(
        self,
        filename,
        config,
        project_name,
        **kwargs
    ):
        super().__init__(filename, **kwargs)

        self.config = config
        self.project_name = project_name
        self._outline_level = -1

    def beforeDocument(self):
        self._outline_level = -1

        self.canv.setTitle(
            f"{self.project_name} - Manual técnico"
        )

        self.canv.setAuthor("AutoDoc")

        self.canv.setSubject(
            "Documentación técnica generada automáticamente"
        )

    def afterFlowable(self, flowable):

        if not isinstance(flowable, Paragraph):
            return

        anchor = getattr(
            flowable,
            "documentation_anchor",
            None
        )

        if not anchor:
            return

        level = getattr(
            flowable,
            "documentation_level",
            0
        )

        title = getattr(
            flowable,
            "documentation_title",
            flowable.getPlainText()
        )

        include_in_index = getattr(
            flowable,
            "documentation_index",
            True
        )

        if self.config["bookmarks"]:

            outline_level = min(
                level,
                self._outline_level + 1
            )

            self.canv.addOutlineEntry(
                title,
                anchor,
                level=outline_level,
                closed=outline_level > 0
            )

            self._outline_level = outline_level

        if (
            self.config["sections"]["index"]
            and include_in_index
        ):
            self.notify(
                "TOCEntry",
                (
                    level,
                    _text(title),
                    self.page,
                    anchor
                )
            )


# =========================================================
# ESTILOS
# =========================================================


def _build_styles() -> dict[str, ParagraphStyle]:

    styles = {}

    styles["body"] = ParagraphStyle(
        name="DocumentationBody",
        fontName="Helvetica",
        fontSize=10,
        leading=15,
        textColor=_TEXT,
        spaceAfter=7,
        splitLongWords=True
    )

    styles["muted"] = ParagraphStyle(
        name="DocumentationMuted",
        parent=styles["body"],
        fontSize=9,
        leading=13,
        textColor=_MUTED
    )

    styles["section"] = ParagraphStyle(
        name="DocumentationSection",
        fontName="Helvetica-Bold",
        fontSize=19,
        leading=24,
        textColor=_PRIMARY,
        spaceBefore=20,
        spaceAfter=12,
        keepWithNext=True
    )

    styles["package"] = ParagraphStyle(
        name="DocumentationPackage",
        fontName="Helvetica-Bold",
        fontSize=13,
        leading=18,
        textColor=_ACCENT,
        spaceBefore=14,
        spaceAfter=9,
        keepWithNext=True
    )

    styles["item"] = ParagraphStyle(
        name="DocumentationItem",
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=17,
        textColor=_PRIMARY,
        spaceBefore=13,
        spaceAfter=8,
        keepWithNext=True
    )

    styles["label"] = ParagraphStyle(
        name="DocumentationLabel",
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        textColor=_PRIMARY,
        spaceBefore=7,
        spaceAfter=5,
        keepWithNext=True
    )

    styles["code"] = ParagraphStyle(
        name="DocumentationCode",
        fontName="Courier",
        fontSize=8.5,
        leading=12,
        textColor=_PRIMARY,
        backColor=_BACKGROUND,
        borderColor=_BORDER,
        borderWidth=0.5,
        borderPadding=8,
        spaceBefore=5,
        spaceAfter=12,
        splitLongWords=True
    )

    styles["table_header"] = ParagraphStyle(
        name="DocumentationTableHeader",
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=12,
        textColor=colors.white
    )

    styles["table_cell"] = ParagraphStyle(
        name="DocumentationTableCell",
        fontName="Helvetica",
        fontSize=8.5,
        leading=12,
        textColor=_TEXT,
        splitLongWords=True
    )

    styles["cover_eyebrow"] = ParagraphStyle(
        name="DocumentationCoverEyebrow",
        fontName="Helvetica-Bold",
        fontSize=12,
        leading=17,
        textColor=colors.HexColor("#b9d8ef"),
        spaceAfter=18
    )

    styles["cover_title"] = ParagraphStyle(
        name="DocumentationCoverTitle",
        fontName="Helvetica-Bold",
        fontSize=30,
        leading=37,
        textColor=colors.white,
        spaceAfter=18,
        splitLongWords=True
    )

    styles["cover_text"] = ParagraphStyle(
        name="DocumentationCoverText",
        fontName="Helvetica",
        fontSize=12,
        leading=18,
        textColor=colors.white,
        spaceAfter=10
    )

    styles["warning"] = ParagraphStyle(
        name="DocumentationWarning",
        parent=styles["body"],
        fontSize=9,
        leading=13,
        textColor=colors.HexColor("#79551b"),
        backColor=colors.HexColor("#fff8e7"),
        borderPadding=8,
        spaceAfter=12
    )

    return styles


# =========================================================
# UTILIDADES
# =========================================================


def _text(value: Any) -> str:

    if value is None:
        return ""

    return escape(str(value)).replace(
        "\n",
        "<br/>"
    )


def _anchor(value: str) -> str:

    digest = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()

    return f"item-{digest}"


def _link(target: str, label: str) -> str:

    return (
        f'<link href="#{target}" color="#1769aa">'
        f'<u>{_text(label)}</u>'
        '</link>'
    )


def _format_date(value: str) -> str:

    if not value:
        return ""

    try:
        date = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        return date.strftime(
            "%d/%m/%Y %H:%M:%S %z"
        ).strip()

    except ValueError:
        return value


def _all_classes(
    documentation: ProjectDocumentation
) -> list:

    return [
        documented_class
        for package in documentation.packages
        for documented_class in package.classes
    ]


def _all_methods(
    documentation: ProjectDocumentation
) -> list:

    return [
        method
        for documented_class in _all_classes(documentation)
        for method in documented_class.methods
    ]


def _paragraph(
    value: Any,
    styles: dict,
    style: str = "body"
) -> Paragraph:

    return Paragraph(
        _text(value),
        styles[style]
    )


def _heading(
    title: str,
    anchor: str,
    level: int,
    styles: dict,
    include_in_index: bool = True
) -> Paragraph:

    style = {
        0: "section",
        1: "package",
        2: "item",
        3: "item",
    }.get(level, "item")

    paragraph = Paragraph(
        f'<a name="{anchor}"/>{_text(title)}',
        styles[style]
    )

    paragraph.documentation_anchor = anchor
    paragraph.documentation_level = level
    paragraph.documentation_title = title
    paragraph.documentation_index = include_in_index

    return paragraph


def _section(
    section_id: str,
    styles: dict
) -> Paragraph:

    return _heading(
        _SECTION_TITLES[section_id],
        section_id,
        0,
        styles
    )


def _field(
    content: list,
    label: str,
    value: Any,
    styles: dict
) -> None:

    if value is None or value == "":
        return

    content.append(
        Paragraph(
            f"<b>{_text(label)}:</b> {_text(value)}",
            styles["body"]
        )
    )


def _bullet(
    content: list,
    value: str,
    styles: dict,
    markup: bool = False
) -> None:

    text = value if markup else _text(value)

    content.append(
        Paragraph(
            text,
            styles["body"],
            bulletText="•"
        )
    )


def _code(
    value: str,
    styles: dict
) -> Paragraph:

    text = _text(value).replace(
        " ",
        "&#160;"
    )

    return Paragraph(
        text,
        styles["code"]
    )


def _table(
    headers: list[str],
    rows: list[list],
    widths: list[float],
    available_width: float,
    styles: dict
) -> list:

    if not rows:
        return [
            _paragraph(
                "Sin información disponible.",
                styles,
                "muted"
            )
        ]

    data = [
        [
            _paragraph(
                header,
                styles,
                "table_header"
            )
            for header in headers
        ]
    ]

    for row in rows:

        data.append([
            _paragraph(
                value,
                styles,
                "table_cell"
            )
            for value in row
        ])

    table = LongTable(
        data,
        colWidths=[
            available_width * width
            for width in widths
        ],
        repeatRows=1,
        splitByRow=1,
        splitInRow=1,
        hAlign="LEFT"
    )

    table.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, 0),
                _PRIMARY
            ),
            (
                "ROWBACKGROUNDS",
                (0, 1),
                (-1, -1),
                [colors.white, _ALTERNATE]
            ),
            (
                "LINEBELOW",
                (0, 0),
                (-1, -1),
                0.4,
                _BORDER
            ),
            (
                "VALIGN",
                (0, 0),
                (-1, -1),
                "MIDDLE"
            ),
            (
                "LEFTPADDING",
                (0, 0),
                (-1, -1),
                8
            ),
            (
                "RIGHTPADDING",
                (0, 0),
                (-1, -1),
                8
            ),
            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                7
            ),
            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                7
            ),
        ])
    )

    return [
        Spacer(1, 5),
        table,
        Spacer(1, 10)
    ]


# =========================================================
# PORTADA
# =========================================================


def _render_cover(
    documentation,
    styles,
    width
) -> list:

    metadata = documentation.metadata

    cover_content = [
        Paragraph(
            '<a name="cover"/>MANUAL TÉCNICO',
            styles["cover_eyebrow"]
        ),
        _paragraph(
            metadata.name,
            styles,
            "cover_title"
        )
    ]

    if metadata.version:
        cover_content.append(
            _paragraph(
                f"Versión {metadata.version}",
                styles,
                "cover_text"
            )
        )

    cover = LongTable(
        [[item] for item in cover_content],
        colWidths=[width],
        splitByRow=1,
        splitInRow=1
    )

    cover.setStyle(
        TableStyle([
            (
                "BACKGROUND",
                (0, 0),
                (-1, -1),
                _PRIMARY
            ),
            (
                "LEFTPADDING",
                (0, 0),
                (-1, -1),
                24
            ),
            (
                "RIGHTPADDING",
                (0, 0),
                (-1, -1),
                24
            ),
            (
                "TOPPADDING",
                (0, 0),
                (-1, -1),
                14
            ),
            (
                "BOTTOMPADDING",
                (0, 0),
                (-1, -1),
                14
            ),
        ])
    )

    content = [
        Spacer(1, 1.2 * cm),
        cover,
        Spacer(1, 0.8 * cm)
    ]

    if metadata.description:
        content.append(
            _paragraph(
                metadata.description,
                styles
            )
        )

    content.extend([
        Spacer(1, 0.5 * cm),
        _paragraph(
            "Información documental",
            styles,
            "item"
        )
    ])

    _field(
        content,
        "Repositorio",
        metadata.repository,
        styles
    )

    _field(
        content,
        "Commit analizado",
        metadata.commit_sha,
        styles
    )

    _field(
        content,
        "Fecha de generación",
        _format_date(metadata.generated_at),
        styles
    )

    content.extend([
        Spacer(1, 0.8 * cm),
        _paragraph(
            "AutoDoc",
            styles,
            "section"
        ),
        _paragraph(
            "Documentación generada automáticamente "
            "a partir del código fuente del proyecto.",
            styles,
            "muted"
        )
    ])

    return content


# =========================================================
# INDICE DINAMICO
# =========================================================


def _render_index(styles) -> list:

    toc = TableOfContents()

    toc.dotsMinLevel = 0

    toc.levelStyles = [

        ParagraphStyle(
            name="TOCSection",
            fontName="Helvetica-Bold",
            fontSize=11,
            leading=17,
            textColor=_PRIMARY,
            leftIndent=0,
            rightIndent=28,
            spaceBefore=8
        ),

        ParagraphStyle(
            name="TOCPackage",
            fontName="Helvetica",
            fontSize=10,
            leading=15,
            textColor=_ACCENT,
            leftIndent=14,
            rightIndent=28,
            spaceBefore=4
        ),

        ParagraphStyle(
            name="TOCClass",
            fontName="Helvetica",
            fontSize=9,
            leading=14,
            textColor=_TEXT,
            leftIndent=28,
            rightIndent=28
        ),

        ParagraphStyle(
            name="TOCMethod",
            fontName="Helvetica",
            fontSize=8.5,
            leading=13,
            textColor=_MUTED,
            leftIndent=42,
            rightIndent=28
        ),
    ]

    return [
        _heading(
            "Índice general",
            "index",
            0,
            styles,
            include_in_index=False
        ),
        toc
    ]


# =========================================================
# INFORMACION GENERAL
# =========================================================


def _render_project_information(
    documentation,
    styles,
    width
) -> list:

    metadata = documentation.metadata

    classes = _all_classes(documentation)
    methods = _all_methods(documentation)

    content = [
        _section(
            "project_information",
            styles
        )
    ]

    fields = [
        ("Nombre", metadata.name),
        ("Versión", metadata.version or "No informada"),
        ("Descripción", metadata.description or "No informada"),
        ("Repositorio", metadata.repository),
        ("URL del repositorio", metadata.repository_url),
        ("Commit analizado", metadata.commit_sha),
        (
            "Fecha de generación",
            _format_date(metadata.generated_at)
        ),
        (
            "Herramientas de construcción",
            ", ".join(metadata.build_tools)
        ),
    ]

    for label, value in fields:
        _field(
            content,
            label,
            value,
            styles
        )

    statistics = [
        ["Paquetes", len(documentation.packages)],
        ["Tipos Java", len(classes)],
        [
            "Métodos",
            sum(m.kind == "method" for m in methods)
        ],
        [
            "Constructores",
            sum(m.kind == "constructor" for m in methods)
        ],
        ["Dependencias", len(metadata.dependencies)],
        ["Tecnologías", len(metadata.technologies)],
    ]

    content.extend(
        _table(
            ["Indicador", "Cantidad"],
            statistics,
            [0.75, 0.25],
            width,
            styles
        )
    )

    return content


# =========================================================
# TECNOLOGIAS Y DEPENDENCIAS
# =========================================================


def _render_technologies(
    documentation,
    styles,
    width
) -> list:

    rows = [
        [
            technology.name,
            technology.version or "No informada",
            technology.source,
            "Inferida" if technology.inferred else "Identificada"
        ]
        for technology in documentation.metadata.technologies
    ]

    return [
        _section("technologies", styles),
        *_table(
            ["Tecnología", "Versión", "Fuente", "Origen"],
            rows,
            [0.26, 0.16, 0.40, 0.18],
            width,
            styles
        )
    ]


def _render_dependencies(
    documentation,
    styles,
    width
) -> list:

    rows = [
        [
            dependency.group,
            dependency.name,
            dependency.version or "No informada",
            dependency.scope,
            dependency.source,
            "Inferida" if dependency.inferred else "Declarada"
        ]
        for dependency in documentation.metadata.dependencies
    ]

    return [
        _section("dependencies", styles),
        *_table(
            [
                "Grupo",
                "Dependencia",
                "Versión",
                "Scope",
                "Fuente",
                "Origen"
            ],
            rows,
            [0.20, 0.25, 0.13, 0.12, 0.18, 0.12],
            width,
            styles
        )
    ]


# =========================================================
# ESTRUCTURA Y COMPONENTES
# =========================================================


def _render_project_structure(
    documentation,
    config,
    styles
) -> list:

    content = [
        _section("project_structure", styles)
    ]

    for package in documentation.packages:

        content.append(
            _paragraph(
                package.name or "Paquete por defecto",
                styles,
                "label"
            )
        )

        for documented_class in package.classes:

            if config["sections"]["classes"]:

                label = _link(
                    _anchor(documented_class.id),
                    documented_class.name
                )

            else:
                label = _text(documented_class.name)

            component = _text(
                documented_class.component_type
                or documented_class.kind
            )

            _bullet(
                content,
                f"{label} ({component})",
                styles,
                markup=True
            )

    if not documentation.packages:
        content.append(
            _paragraph(
                "No se identificaron paquetes Java.",
                styles,
                "muted"
            )
        )

    return content


def _render_components(
    documentation,
    config,
    styles
) -> list:

    groups = {}

    for documented_class in _all_classes(documentation):

        component = (
            documented_class.component_type
            or documented_class.kind
        )

        groups.setdefault(
            component,
            []
        ).append(documented_class)

    content = [
        _section("components", styles)
    ]

    for component in sorted(groups):

        classes = groups[component]

        content.append(
            _paragraph(
                f"{component} ({len(classes)})",
                styles,
                "label"
            )
        )

        for documented_class in classes:

            if config["sections"]["classes"]:

                label = _link(
                    _anchor(documented_class.id),
                    documented_class.qualified_name
                )

                _bullet(
                    content,
                    label,
                    styles,
                    markup=True
                )

            else:

                _bullet(
                    content,
                    documented_class.qualified_name,
                    styles
                )

    if not groups:
        content.append(
            _paragraph(
                "No se identificaron componentes.",
                styles,
                "muted"
            )
        )

    return content


# =========================================================
# DOCUMENTACION DE CLASES
# =========================================================


def _render_class(
    documented_class,
    config,
    styles
) -> list:

    settings = config["class_details"]

    content = [
        _heading(
            documented_class.name,
            _anchor(documented_class.id),
            2,
            styles
        )
    ]

    _field(
        content,
        "Componente",
        documented_class.component_type
        or documented_class.kind,
        styles
    )

    if settings["visibility"]:
        _field(
            content,
            "Visibilidad",
            documented_class.visibility,
            styles
        )

    if settings["package"]:
        _field(
            content,
            "Paquete",
            documented_class.package_name
            or "Paquete por defecto",
            styles
        )

    _field(
        content,
        "Archivo",
        documented_class.file_path,
        styles
    )

    if settings["description"]:
        _field(
            content,
            "Descripción",
            documented_class.description
            or "Sin descripción documentada.",
            styles
        )

    fields = [
        (
            "annotations",
            "Anotaciones",
            ", ".join(documented_class.annotations)
        ),
        (
            "modifiers",
            "Modificadores",
            ", ".join(documented_class.modifiers)
        ),
        (
            "inheritance",
            "Herencia",
            ", ".join(documented_class.extends)
        ),
        (
            "interfaces",
            "Interfaces implementadas",
            ", ".join(documented_class.implements)
        ),
        (
            "authors",
            "Autor declarado",
            documented_class.declared_author
        ),
        (
            "authors",
            "Autor original del archivo",
            documented_class.history.original_author
        ),
        (
            "authors",
            "Colaboradores",
            ", ".join(
                documented_class.history.contributors
            )
        ),
        (
            "history",
            "Fecha de incorporación",
            _format_date(
                documented_class.history.creation_date
            )
        ),
        (
            "history",
            "Última modificación",
            _format_date(
                documented_class.history.last_modified_date
            )
        ),
    ]

    for setting, label, value in fields:

        if settings[setting]:
            _field(
                content,
                label,
                value,
                styles
            )

    if (
        settings["history"]
        and config["sections"]["git_history"]
        and documented_class.history.changes
    ):

        content.append(
            Paragraph(
                _link(
                    _anchor(
                        f"history::{documented_class.file_path}"
                    ),
                    "Consultar historial del archivo"
                ),
                styles["body"]
            )
        )

    if config["sections"]["methods"]:

        content.append(
            _paragraph(
                "Métodos y constructores",
                styles,
                "label"
            )
        )

        if documented_class.methods:

            for method in documented_class.methods:

                _bullet(
                    content,
                    _link(
                        _anchor(method.id),
                        method.signature
                    ),
                    styles,
                    markup=True
                )

        else:

            content.append(
                _paragraph(
                    "No posee métodos o constructores declarados.",
                    styles,
                    "muted"
                )
            )

    content.append(Spacer(1, 8))

    return content


def _render_classes(
    documentation,
    config,
    styles
) -> list:

    content = [
        _section("classes", styles)
    ]

    for package in documentation.packages:

        content.append(
            _heading(
                package.name or "Paquete por defecto",
                _anchor(
                    f"classes::package::{package.name}"
                ),
                1,
                styles
            )
        )

        for documented_class in package.classes:

            content.extend(
                _render_class(
                    documented_class,
                    config,
                    styles
                )
            )

    if not documentation.packages:

        content.append(
            _paragraph(
                "No se identificaron clases.",
                styles,
                "muted"
            )
        )

    return content


# =========================================================
# DOCUMENTACION DE METODOS
# =========================================================


def _render_parameters(
    method,
    styles,
    width
) -> list:

    if not method.parameters:
        return []

    documented_parameters = {
        parameter.get("name", ""):
        parameter.get("description", "")
        for parameter in method.javadoc.get("params", [])
    }

    rows = [
        [
            parameter.get("name", ""),
            parameter.get("type", ""),
            documented_parameters.get(
                parameter.get("name", ""),
                ""
            ) or "Sin descripción documentada."
        ]
        for parameter in method.parameters
    ]

    return [
        _paragraph(
            "Parámetros",
            styles,
            "label"
        ),
        *_table(
            ["Nombre", "Tipo", "Descripción"],
            rows,
            [0.22, 0.25, 0.53],
            width,
            styles
        )
    ]


def _render_exceptions(
    method,
    styles
) -> list:

    declared = method.declared_exceptions

    documented = method.javadoc.get(
        "throws",
        []
    )

    if not declared and not documented:
        return []

    content = [
        _paragraph(
            "Excepciones",
            styles,
            "label"
        )
    ]

    if declared:

        content.append(
            _paragraph(
                "Declaradas en la firma:",
                styles
            )
        )

        for exception in declared:
            _bullet(
                content,
                exception,
                styles
            )

    if documented:

        content.append(
            _paragraph(
                "Documentadas mediante Javadoc:",
                styles
            )
        )

        for exception in documented:
            _bullet(
                content,
                exception,
                styles
            )

    return content


def _render_references(
    method,
    method_index,
    styles
) -> list:

    if not method.references:
        return []

    content = [
        _paragraph(
            "Métodos utilizados",
            styles,
            "label"
        )
    ]

    seen = set()

    for reference in method.references:

        key = (
            reference.name,
            reference.qualifier,
            reference.target_id,
            reference.argument_count,
            tuple(reference.argument_types)
        )

        if key in seen:
            continue

        seen.add(key)

        if (
            reference.resolved
            and reference.target_id in method_index
        ):

            target = method_index[
                reference.target_id
            ]

            _bullet(
                content,
                _link(
                    _anchor(target.id),
                    target.signature
                ),
                styles,
                markup=True
            )

        else:

            qualifier = (
                f"{reference.qualifier}."
                if reference.qualifier
                else ""
            )

            label = (
                f"{qualifier}{reference.name}"
            )

            if reference.argument_count is not None:

                arguments = ", ".join(
                    value or "?"
                    for value in reference.argument_types
                )

                label += f"({arguments})"

            _bullet(
                content,
                f"{label} (sin enlace interno)",
                styles
            )

    return content


def _render_method(
    method,
    documented_class,
    config,
    method_index,
    styles,
    width
) -> list:

    settings = config["method_details"]

    javadoc = method.javadoc

    content = [
        _heading(
            method.signature
            if settings["signature"]
            else method.name,
            _anchor(method.id),
            3,
            styles
        )
    ]

    if config["sections"]["classes"]:

        content.append(
            Paragraph(
                _link(
                    _anchor(documented_class.id),
                    documented_class.qualified_name
                ),
                styles["muted"]
            )
        )

    else:

        content.append(
            _paragraph(
                documented_class.qualified_name,
                styles,
                "muted"
            )
        )

    if method.kind == "constructor":
        _field(
            content,
            "Tipo",
            "Constructor",
            styles
        )

    if settings["visibility"]:
        _field(
            content,
            "Visibilidad",
            method.visibility,
            styles
        )

    if not method.has_body:

        content.append(
            _paragraph(
                "Método sin implementación.",
                styles,
                "muted"
            )
        )

    if settings["signature"]:

        content.append(
            _code(
                method.signature,
                styles
            )
        )

    if settings["description"]:
        _field(
            content,
            "Descripción",
            javadoc.get("description")
            or "Sin descripción documentada.",
            styles
        )

    if settings["annotations"]:
        _field(
            content,
            "Anotaciones",
            ", ".join(method.annotations),
            styles
        )

    if settings["modifiers"]:
        _field(
            content,
            "Modificadores",
            ", ".join(method.modifiers),
            styles
        )

    if settings["parameters"]:

        content.extend(
            _render_parameters(
                method,
                styles,
                width
            )
        )

    if (
        settings["return"]
        and method.kind != "constructor"
    ):

        _field(
            content,
            "Tipo de retorno",
            method.return_type,
            styles
        )

        if method.return_type != "void":

            _field(
                content,
                "Descripción del retorno",
                javadoc.get("return")
                or "Sin descripción documentada.",
                styles
            )

    if settings["exceptions"]:

        content.extend(
            _render_exceptions(
                method,
                styles
            )
        )

    if settings["method_references"]:

        content.extend(
            _render_references(
                method,
                method_index,
                styles
            )
        )

    for setting, (tag, label) in _METHOD_TAGS.items():

        value = javadoc.get(tag)

        if not settings.get(setting) or not value:
            continue

        if setting == "examples":

            content.append(
                _paragraph(
                    label,
                    styles,
                    "label"
                )
            )

            content.append(
                _code(
                    str(value),
                    styles
                )
            )

        elif isinstance(value, list):

            content.append(
                _paragraph(
                    label,
                    styles,
                    "label"
                )
            )

            for item in value:

                _bullet(
                    content,
                    str(item),
                    styles
                )

        else:

            _field(
                content,
                label,
                value,
                styles
            )

    content.append(Spacer(1, 12))

    return content


def _render_methods(
    documentation,
    config,
    styles,
    width
) -> list:

    content = [
        _section("methods", styles)
    ]

    method_index = {
        method.id: method
        for method in _all_methods(documentation)
    }

    for package in documentation.packages:

        classes = [
            documented_class
            for documented_class in package.classes
            if documented_class.methods
        ]

        if not classes:
            continue

        content.append(
            _heading(
                package.name or "Paquete por defecto",
                _anchor(
                    f"methods::package::{package.name}"
                ),
                1,
                styles
            )
        )

        for documented_class in classes:

            content.append(
                _heading(
                    documented_class.name,
                    _anchor(
                        f"methods::class::{documented_class.id}"
                    ),
                    2,
                    styles
                )
            )

            for method in documented_class.methods:

                content.extend(
                    _render_method(
                        method,
                        documented_class,
                        config,
                        method_index,
                        styles,
                        width
                    )
                )

    if not method_index:

        content.append(
            _paragraph(
                "No se identificaron métodos.",
                styles,
                "muted"
            )
        )

    return content


# =========================================================
# HISTORIAL GIT
# =========================================================


def _render_history_entries(
    history,
    styles,
    width
) -> list:

    if not history.changes:

        return [
            _paragraph(
                "Sin historial disponible.",
                styles,
                "muted"
            )
        ]

    content = []

    if not history.complete:

        content.append(
            _paragraph(
                "El historial disponible puede ser incompleto.",
                styles,
                "muted"
            )
        )

    rows = [
        [
            _format_date(change.date),
            change.author,
            change.message,
            change.commit_sha
        ]
        for change in history.changes
    ]

    content.extend(
        _table(
            ["Fecha", "Autor", "Cambio", "Commit"],
            rows,
            [0.21, 0.20, 0.37, 0.22],
            width,
            styles
        )
    )

    return content


def _render_git_history(
    documentation,
    styles,
    width
) -> list:

    history = documentation.history

    content = [
        _section("git_history", styles),
        _paragraph(
            "Historial general del proyecto",
            styles,
            "item"
        )
    ]

    fields = [
        ("Autor original", history.original_author),
        (
            "Fecha de incorporación",
            _format_date(history.creation_date)
        ),
        (
            "Última modificación",
            _format_date(history.last_modified_date)
        ),
        (
            "Colaboradores",
            ", ".join(history.contributors)
        )
    ]

    for label, value in fields:

        _field(
            content,
            label,
            value,
            styles
        )

    content.extend(
        _render_history_entries(
            history,
            styles,
            width
        )
    )

    processed_files = set()

    for documented_class in _all_classes(documentation):

        file_path = documented_class.file_path

        if file_path in processed_files:
            continue

        processed_files.add(file_path)

        if not documented_class.history.changes:
            continue

        content.append(
            _heading(
                file_path,
                _anchor(f"history::{file_path}"),
                1,
                styles
            )
        )

        content.extend(
            _render_history_entries(
                documented_class.history,
                styles,
                width
            )
        )

    return content


# =========================================================
# ADVERTENCIAS
# =========================================================


def _render_warnings(
    documentation,
    styles
) -> list:

    if not documentation.warnings:
        return []

    content = [
        _paragraph(
            "Advertencias de generación",
            styles,
            "item"
        )
    ]

    for warning in documentation.warnings:

        content.append(
            _paragraph(
                warning,
                styles,
                "warning"
            )
        )

    return content


# =========================================================
# ENCABEZADOS Y PIES DE PAGINA
# =========================================================


def _draw_page(
    canvas,
    document
) -> None:

    canvas.saveState()

    width, height = document.pagesize

    config = document.config

    is_cover = (
        document.page == 1
        and bool(config["section_order"])
        and config["section_order"][0] == "cover"
    )

    if config["headers"] and not is_cover:

        canvas.setFillColor(_PRIMARY)

        canvas.rect(
            0,
            height - 5,
            width,
            5,
            fill=1,
            stroke=0
        )

        canvas.setFont(
            "Helvetica",
            8
        )

        canvas.setFillColor(_MUTED)

        project_name = document.project_name

        max_width = (
            width
            - document.leftMargin
            - document.rightMargin
        )

        if canvas.stringWidth(
            project_name,
            "Helvetica",
            8
        ) > max_width:

            while project_name and canvas.stringWidth(
                project_name + "...",
                "Helvetica",
                8
            ) > max_width:

                project_name = project_name[:-1]

            project_name += "..."

        canvas.drawString(
            document.leftMargin,
            height - 1.1 * cm,
            project_name
        )

    if config["footers"] and not is_cover:

        canvas.setStrokeColor(_BORDER)

        canvas.line(
            document.leftMargin,
            1.45 * cm,
            width - document.rightMargin,
            1.45 * cm
        )

        canvas.setFont(
            "Helvetica",
            8
        )

        canvas.setFillColor(_MUTED)

        canvas.drawString(
            document.leftMargin,
            0.95 * cm,
            "AutoDoc | Manual técnico"
        )

    if config["page_numbers"] and not is_cover:

        canvas.setFont(
            "Helvetica",
            8
        )

        canvas.setFillColor(_MUTED)

        canvas.drawRightString(
            width - document.rightMargin,
            0.95 * cm,
            str(document.page)
        )

    canvas.restoreState()


# =========================================================
# GENERADOR PRINCIPAL
# =========================================================


def generate_pdf(
    documentation: ProjectDocumentation,
    policy: dict[str, Any] | None = None,
    output_path: str | Path = "reports/output.pdf"
) -> Path | None:

    if policy is None:
        policy = load_documentation_policy()

    config = get_format_policy(
        policy,
        "pdf"
    )

    if not config["enabled"]:

        print(
            "PDF documentation generation disabled."
        )

        return None

    page_size = (
        A4
        if config["page_size"] == "A4"
        else LETTER
    )

    path = Path(output_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    document = DocumentationPDF(
        str(path),
        config=config,
        project_name=documentation.metadata.name,
        pagesize=page_size,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.9 * cm,
        bottomMargin=1.9 * cm,
        allowSplitting=1
    )

    styles = _build_styles()

    width = document.width - 12

    renderers = {
        "cover": lambda: _render_cover(
            documentation,
            styles,
            width
        ),

        "index": lambda: _render_index(
            styles
        ),

        "project_information": lambda: _render_project_information(
            documentation,
            styles,
            width
        ),

        "technologies": lambda: _render_technologies(
            documentation,
            styles,
            width
        ),

        "project_structure": lambda: _render_project_structure(
            documentation,
            config,
            styles
        ),

        "dependencies": lambda: _render_dependencies(
            documentation,
            styles,
            width
        ),

        "components": lambda: _render_components(
            documentation,
            config,
            styles
        ),

        "classes": lambda: _render_classes(
            documentation,
            config,
            styles
        ),

        "methods": lambda: _render_methods(
            documentation,
            config,
            styles,
            width
        ),

        "git_history": lambda: _render_git_history(
            documentation,
            styles,
            width
        ),
    }

    content = []

    section_order = config["section_order"]

    warnings_rendered = False

    for index, section_id in enumerate(section_order):

        if (
            not warnings_rendered
            and section_id not in ("cover", "index")
        ):

            content.extend(
                _render_warnings(
                    documentation,
                    styles
                )
            )

            warnings_rendered = True

        if (
            section_id in ("cover", "index")
            and content
            and not isinstance(content[-1], PageBreak)
        ):

            content.append(PageBreak())

        content.extend(
            renderers[section_id]()
        )

        if (
            section_id in ("cover", "index")
            and index < len(section_order) - 1
        ):

            content.append(PageBreak())

    if not warnings_rendered:

        content.extend(
            _render_warnings(
                documentation,
                styles
            )
        )

    if not content:

        content.append(
            _paragraph(
                "No hay secciones habilitadas.",
                styles,
                "muted"
            )
        )

    document.multiBuild(
        content,
        maxPasses=20,
        onFirstPage=_draw_page,
        onLaterPages=_draw_page
    )

    print(
        f"PDF documentation generated: {path}"
    )

    return path
