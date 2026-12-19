
from __future__ import annotations

import hashlib
from html import escape
from pathlib import Path
from typing import Any

from analyzer.documentation_models import ProjectDocumentation
from analyzer.documentation_policy_loader import (
    load_documentation_policy,
    get_format_policy,
)


# =========================================================
# CONFIGURACION
# =========================================================


_SECTION_TITLES = {
    "cover": "Portada",
    "index": "Indice general",
    "project_information": "Informacion del proyecto",
    "technologies": "Tecnologias",
    "project_structure": "Estructura del proyecto",
    "dependencies": "Dependencias",
    "components": "Componentes",
    "classes": "Documentacion de clases",
    "methods": "Documentacion de metodos",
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
    "since": ("since", "Version de incorporacion"),
    "deprecated": ("deprecated", "Obsolescencia"),
    "notes": ("notes", "Notas"),
    "authors": ("author", "Autor declarado"),
    "purpose": ("purpose", "Proposito adicional"),
    "inputs": ("inputs", "Entradas"),
    "outputs": ("outputs", "Salidas"),
}


# =========================================================
# ESTILOS
# =========================================================


_CSS = """
:root {
    --primary: #18344e;
    --accent: #1769aa;
    --background: #f5f7fa;
    --surface: #ffffff;
    --sidebar: #eef2f6;
    --text: #263445;
    --muted: #64748b;
    --border: #dce3eb;
    --code: #f0f4f8;
}

* {
    box-sizing: border-box;
}

html {
    scroll-behavior: smooth;
    scroll-padding-top: 100px;
}

body {
    margin: 0;
    background: var(--background);
    color: var(--text);
    font-family: Arial, Helvetica, sans-serif;
    font-size: 15px;
    line-height: 1.65;
}

header {
    position: sticky;
    top: 0;
    z-index: 100;
    background: var(--primary);
    color: white;
    padding: 16px 28px;
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 20px;
}

.brand {
    font-size: 21px;
    font-weight: 700;
    overflow-wrap: anywhere;
}

.brand-subtitle {
    font-size: 12px;
    color: #cbd5e1;
}

.layout {
    display: grid;
    grid-template-columns: 280px minmax(0, 1fr);
    min-height: calc(100vh - 80px);
}

.layout.no-sidebar {
    grid-template-columns: minmax(0, 1fr);
}

.sidebar {
    position: sticky;
    top: 85px;
    height: calc(100vh - 85px);
    overflow-y: auto;
    background: var(--sidebar);
    border-right: 1px solid var(--border);
    padding: 24px 18px;
}

.sidebar-title {
    color: var(--muted);
    font-size: 11px;
    text-transform: uppercase;
    font-weight: bold;
    letter-spacing: 1px;
    margin: 22px 0 8px;
}

.sidebar a {
    display: block;
    padding: 5px 8px;
    color: var(--text);
    text-decoration: none;
    font-size: 13px;
    border-radius: 5px;
    overflow-wrap: anywhere;
}

.sidebar a:hover,
.sidebar a.active {
    background: #dbe8f5;
    color: var(--accent);
}

.sidebar details {
    margin-left: 8px;
}

.sidebar summary {
    cursor: pointer;
    font-size: 13px;
    font-weight: bold;
    overflow-wrap: anywhere;
}

main {
    width: 100%;
    max-width: 1350px;
    margin: 0 auto;
    padding: 32px;
    min-width: 0;
}

section {
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 28px;
    margin-bottom: 26px;
    scroll-margin-top: 100px;
}

h1, h2, h3, h4 {
    color: var(--primary);
    line-height: 1.3;
    overflow-wrap: anywhere;
}

h1 {
    font-size: 34px;
    margin-top: 0;
}

h2 {
    font-size: 25px;
    border-bottom: 1px solid var(--border);
    padding-bottom: 12px;
    margin-top: 0;
}

h3 {
    font-size: 20px;
}

h4 {
    font-size: 16px;
}

a {
    color: var(--accent);
    overflow-wrap: anywhere;
}

.cover {
    padding: 48px 32px;
    background: linear-gradient(135deg, #18344e, #28577d);
    color: white;
}

.cover h1 {
    color: white;
}

.cover .muted {
    color: #dbe5ef;
}

.cover a {
    color: white;
}

.eyebrow {
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 2px;
    margin-bottom: 15px;
}

.muted {
    color: var(--muted);
}

.badge {
    display: inline-block;
    background: #e7eef6;
    color: #234d73;
    border-radius: 5px;
    font-size: 12px;
    padding: 3px 9px;
    margin: 3px 4px 3px 0;
}

.stats {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(125px, 1fr));
    gap: 12px;
    margin: 20px 0;
}

.stat {
    background: var(--code);
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 16px;
}

.stat-value {
    font-size: 26px;
    font-weight: bold;
    color: var(--primary);
}

.stat-label {
    font-size: 12px;
    color: var(--muted);
}

.table-wrap {
    overflow-x: auto;
}

table {
    border-collapse: collapse;
    width: 100%;
    margin: 15px 0;
    font-size: 14px;
}

th, td {
    padding: 11px;
    border-bottom: 1px solid var(--border);
    text-align: left;
    vertical-align: top;
    overflow-wrap: anywhere;
}

th {
    background: var(--sidebar);
    color: var(--primary);
}

.class-card,
.method-card {
    border: 1px solid var(--border);
    border-radius: 8px;
    padding: 22px;
    margin: 20px 0;
    scroll-margin-top: 100px;
    overflow-wrap: anywhere;
}

.class-card h3,
.method-card h3 {
    margin-top: 0;
}

.method-card {
    border-left: 4px solid var(--accent);
}

.breadcrumb {
    font-size: 12px;
    color: var(--muted);
    margin-bottom: 12px;
}

.field {
    margin: 12px 0;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

.field-label {
    font-weight: bold;
    color: var(--primary);
}

pre {
    background: var(--code);
    border: 1px solid var(--border);
    padding: 15px;
    border-radius: 6px;
    overflow-x: auto;
    white-space: pre-wrap;
    overflow-wrap: anywhere;
}

code {
    font-family: Consolas, Monaco, monospace;
    font-size: 13px;
    overflow-wrap: anywhere;
}

.warning-panel {
    background: #fff8e7;
    border: 1px solid #ead9a5;
    border-radius: 8px;
    padding: 18px;
    margin-bottom: 24px;
}

.warning-panel h2 {
    font-size: 19px;
    border: none;
    padding: 0;
}

.search-container {
    position: relative;
    width: 320px;
    max-width: 100%;
}

#search-input {
    width: 100%;
    border: 1px solid #688198;
    border-radius: 6px;
    padding: 11px 14px;
    background: #294760;
    color: white;
    font-size: 14px;
}

#search-input::placeholder {
    color: #d1dbe5;
}

#search-results {
    position: absolute;
    top: 48px;
    right: 0;
    width: 100%;
    max-height: 350px;
    overflow-y: auto;
    background: white;
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 8px;
    box-shadow: 0 8px 24px #0002;
}

#search-results a {
    display: block;
    padding: 12px;
    text-decoration: none;
    border-bottom: 1px solid var(--border);
}

#search-results a:hover {
    background: var(--sidebar);
}

.search-empty {
    padding: 12px;
    color: var(--muted);
}

[hidden] {
    display: none !important;
}

footer {
    text-align: center;
    padding: 24px;
    color: var(--muted);
    font-size: 12px;
}

.history-entry {
    border-bottom: 1px solid var(--border);
    padding: 12px 0;
}

.history-entry:last-child {
    border-bottom: none;
}

@media print {
    header, .sidebar, .search-container {
        display: none !important;
    }

    .layout {
        display: block;
    }

    main {
        padding: 0;
    }

    section {
        border: none;
    }
}
"""


_RESPONSIVE_CSS = """
@media (max-width: 850px) {
    header {
        position: relative;
        flex-direction: column;
        align-items: stretch;
        padding: 16px;
    }

    .layout {
        grid-template-columns: minmax(0, 1fr);
    }

    .sidebar {
        position: relative;
        top: 0;
        height: auto;
        max-height: 300px;
        border-right: none;
        border-bottom: 1px solid var(--border);
    }

    main {
        padding: 14px;
    }

    section {
        padding: 18px;
    }

    .class-card,
    .method-card {
        padding: 15px;
    }

    h1 {
        font-size: 28px;
    }

    .search-container {
        width: 100%;
    }
}
"""


# =========================================================
# JAVASCRIPT
# =========================================================


_JS = """
document.addEventListener("DOMContentLoaded", function () {
    const input = document.getElementById("search-input");
    const results = document.getElementById("search-results");

    if (input && results) {
        const items = Array.from(
            document.querySelectorAll("[data-search-label]")
        );

        input.addEventListener("input", function () {
            const query = input.value.trim().toLowerCase();

            results.replaceChildren();

            if (!query) {
                results.hidden = true;
                return;
            }

            const matches = items.filter(function (item) {
                return item.dataset.searchLabel
                    .toLowerCase()
                    .includes(query);
            }).slice(0, 30);

            if (!matches.length) {
                const empty = document.createElement("div");
                empty.className = "search-empty";
                empty.textContent = "No se encontraron resultados.";
                results.appendChild(empty);
            }

            matches.forEach(function (item) {
                const link = document.createElement("a");

                link.href = "#" + item.id;
                link.textContent = item.dataset.searchLabel;

                link.addEventListener("click", function () {
                    results.hidden = true;
                    input.value = "";
                });

                results.appendChild(link);
            });

            results.hidden = false;
        });

        document.addEventListener("click", function (event) {
            if (!event.target.closest(".search-container")) {
                results.hidden = true;
            }
        });

        input.addEventListener("keydown", function (event) {
            if (event.key === "Escape") {
                results.hidden = true;
            }
        });
    }

    function updateNavigation() {
        const current = window.location.hash;

        document.querySelectorAll(".sidebar a").forEach(
            function (link) {
                const active = link.getAttribute("href") === current;

                link.classList.toggle("active", active);

                if (active) {
                    let parent = link.parentElement;

                    while (parent) {
                        if (parent.tagName === "DETAILS") {
                            parent.open = true;
                        }

                        parent = parent.parentElement;
                    }
                }
            }
        );
    }

    window.addEventListener("hashchange", updateNavigation);
    updateNavigation();
});
"""


# =========================================================
# UTILIDADES
# =========================================================


def _text(value: Any) -> str:
    if value is None:
        return ""

    return escape(str(value), quote=True)


def _anchor(value: str) -> str:
    digest = hashlib.sha256(
        value.encode("utf-8")
    ).hexdigest()

    return f"item-{digest}"


def _link(target: str, label: str) -> str:
    return (
        f'<a href="#{_text(target)}">'
        f'{_text(label)}</a>'
    )


def _field(label: str, value: Any) -> str:
    if value is None or value == "":
        return ""

    return (
        '<div class="field">'
        f'<span class="field-label">{_text(label)}:</span> '
        f'{_text(value)}'
        '</div>'
    )


def _list(values: list[str]) -> str:
    if not values:
        return '<p class="muted">Sin informacion disponible.</p>'

    return (
        "<ul>"
        + "".join(
            f"<li>{_text(value)}</li>"
            for value in values
        )
        + "</ul>"
    )


def _table(headers: list[str], rows: list[list[str]]) -> str:
    if not rows:
        return '<p class="muted">Sin informacion disponible.</p>'

    parts = [
        '<div class="table-wrap">',
        "<table>",
        "<thead><tr>",
    ]

    parts.extend(
        f"<th>{_text(header)}</th>"
        for header in headers
    )

    parts.append("</tr></thead><tbody>")

    for row in rows:
        parts.append("<tr>")

        parts.extend(
            f"<td>{_text(value)}</td>"
            for value in row
        )

        parts.append("</tr>")

    parts.append("</tbody></table></div>")

    return "".join(parts)


def _section(section_id: str, content: str) -> str:
    return (
        f'<section id="{_text(section_id)}">'
        f'<h2>{_text(_SECTION_TITLES[section_id])}</h2>'
        f'{content}'
        '</section>'
    )


def _all_classes(documentation: ProjectDocumentation) -> list:
    return [
        documented_class
        for package in documentation.packages
        for documented_class in package.classes
    ]


def _all_methods(documentation: ProjectDocumentation) -> list:
    return [
        method
        for documented_class in _all_classes(documentation)
        for method in documented_class.methods
    ]


def _package_anchor(package_name: str, section: str) -> str:
    return _anchor(f"{section}::package::{package_name}")


# =========================================================
# PORTADA E INFORMACION GENERAL
# =========================================================


def _render_cover(documentation: ProjectDocumentation) -> str:
    metadata = documentation.metadata

    parts = [
        '<section class="cover" id="cover">',
        '<div class="eyebrow">Manual tecnico</div>',
        f'<h1>{_text(metadata.name)}</h1>',
    ]

    if metadata.version:
        parts.append(
            f'<p>Version {_text(metadata.version)}</p>'
        )

    if metadata.description:
        parts.append(
            f'<p>{_text(metadata.description)}</p>'
        )

    if metadata.repository:
        parts.append(
            f'<p>Repositorio: {_text(metadata.repository)}</p>'
        )

    parts.extend([
        f'<p class="muted">Generado: {_text(metadata.generated_at)}</p>',
        '<p class="muted">Documentacion generada mediante AutoDoc</p>',
        '</section>',
    ])

    return "".join(parts)


def _render_project_information(
    documentation: ProjectDocumentation
) -> str:

    metadata = documentation.metadata
    classes = _all_classes(documentation)
    methods = _all_methods(documentation)

    statistics = {
        "Paquetes": len(documentation.packages),
        "Tipos Java": len(classes),
        "Metodos": sum(m.kind == "method" for m in methods),
        "Constructores": sum(m.kind == "constructor" for m in methods),
        "Dependencias": len(metadata.dependencies),
        "Tecnologias": len(metadata.technologies),
    }

    parts = [
        _field("Nombre", metadata.name),
        _field("Version", metadata.version or "No informada"),
        _field("Descripcion", metadata.description or "No informada"),
        _field("Repositorio", metadata.repository),
        _field("URL del repositorio", metadata.repository_url),
        _field("Commit analizado", metadata.commit_sha),
        _field("Fecha de generacion", metadata.generated_at),
        _field(
            "Herramientas de construccion",
            ", ".join(metadata.build_tools)
        ),
        '<div class="stats">',
    ]

    for label, value in statistics.items():
        parts.append(
            '<div class="stat">'
            f'<div class="stat-value">{value}</div>'
            f'<div class="stat-label">{_text(label)}</div>'
            '</div>'
        )

    parts.append("</div>")

    return _section(
        "project_information",
        "".join(parts)
    )


# =========================================================
# INDICE Y NAVEGACION
# =========================================================


def _render_index(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    parts = ["<ol>"]

    for section in config["section_order"]:
        if section == "index":
            continue

        parts.append(
            f'<li>{_link(section, _SECTION_TITLES[section])}</li>'
        )

    parts.append("</ol>")

    if config["sections"]["classes"] or config["sections"]["methods"]:
        parts.append("<h3>Indice de clases y metodos</h3><ul>")

        for package in documentation.packages:
            parts.append(
                f'<li><strong>{_text(package.name or "Paquete por defecto")}</strong><ul>'
            )

            for documented_class in package.classes:
                if config["sections"]["classes"]:
                    label = _link(
                        _anchor(documented_class.id),
                        documented_class.name
                    )
                else:
                    label = _text(documented_class.name)

                parts.append(f"<li>{label}")

                if config["sections"]["methods"] and documented_class.methods:
                    parts.append("<ul>")

                    for method in documented_class.methods:
                        parts.append(
                            f'<li>{_link(_anchor(method.id), method.signature)}</li>'
                        )

                    parts.append("</ul>")

                parts.append("</li>")

            parts.append("</ul></li>")

        parts.append("</ul>")

    return _section("index", "".join(parts))


def _render_sidebar(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    parts = [
        '<aside class="sidebar">',
        '<nav aria-label="Navegacion del manual">',
        '<div class="sidebar-title">Contenido</div>',
    ]

    for section in config["section_order"]:
        parts.append(
            _link(section, _SECTION_TITLES[section])
        )

    if config["sections"]["classes"] or config["sections"]["methods"]:
        parts.append(
            '<div class="sidebar-title">Codigo fuente</div>'
        )

        for package in documentation.packages:
            parts.append(
                '<details open>'
                f'<summary>{_text(package.name or "Paquete por defecto")}</summary>'
            )

            for documented_class in package.classes:
                parts.append(
                    '<details>'
                    f'<summary>{_text(documented_class.name)}</summary>'
                )

                if config["sections"]["classes"]:
                    parts.append(
                        _link(
                            _anchor(documented_class.id),
                            "Informacion de la clase"
                        )
                    )

                if config["sections"]["methods"]:
                    for method in documented_class.methods:
                        parts.append(
                            _link(
                                _anchor(method.id),
                                method.signature
                            )
                        )

                parts.append("</details>")

            parts.append("</details>")

    parts.append("</nav></aside>")

    return "".join(parts)


# =========================================================
# TECNOLOGIAS Y DEPENDENCIAS
# =========================================================


def _render_technologies(
    documentation: ProjectDocumentation
) -> str:

    rows = [
        [
            technology.name,
            technology.version or "No informada",
            technology.source,
            "Inferida" if technology.inferred else "Identificada",
        ]
        for technology in documentation.metadata.technologies
    ]

    return _section(
        "technologies",
        _table(
            ["Tecnologia", "Version", "Fuente", "Origen"],
            rows
        )
    )


def _render_dependencies(
    documentation: ProjectDocumentation
) -> str:

    rows = [
        [
            dependency.group,
            dependency.name,
            dependency.version or "No informada",
            dependency.scope,
            dependency.source,
            "Inferida" if dependency.inferred else "Declarada",
        ]
        for dependency in documentation.metadata.dependencies
    ]

    return _section(
        "dependencies",
        _table(
            [
                "Grupo",
                "Dependencia",
                "Version",
                "Scope",
                "Fuente",
                "Origen",
            ],
            rows
        )
    )


# =========================================================
# ESTRUCTURA Y COMPONENTES
# =========================================================


def _render_project_structure(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    parts = ["<ul>"]

    for package in documentation.packages:
        parts.append(
            f'<li><strong>{_text(package.name or "Paquete por defecto")}</strong><ul>'
        )

        for documented_class in package.classes:
            if config["sections"]["classes"]:
                label = _link(
                    _anchor(documented_class.id),
                    documented_class.name
                )
            else:
                label = _text(documented_class.name)

            parts.append(
                f'<li>{label} '
                f'<span class="muted">({_text(documented_class.component_type)})</span>'
                '</li>'
            )

        parts.append("</ul></li>")

    parts.append("</ul>")

    if not documentation.packages:
        parts = [
            '<p class="muted">No se identificaron paquetes Java.</p>'
        ]

    return _section(
        "project_structure",
        "".join(parts)
    )


def _render_components(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    groups: dict[str, list] = {}

    for documented_class in _all_classes(documentation):
        component = documented_class.component_type or documented_class.kind

        groups.setdefault(
            component,
            []
        ).append(documented_class)

    parts = []

    for component in sorted(groups):
        classes = groups[component]

        parts.append(
            f'<h3>{_text(component)} ({len(classes)})</h3><ul>'
        )

        for documented_class in classes:
            if config["sections"]["classes"]:
                label = _link(
                    _anchor(documented_class.id),
                    documented_class.qualified_name
                )
            else:
                label = _text(documented_class.qualified_name)

            parts.append(f"<li>{label}</li>")

        parts.append("</ul>")

    if not parts:
        parts.append(
            '<p class="muted">No se identificaron componentes.</p>'
        )

    return _section("components", "".join(parts))


# =========================================================
# DOCUMENTACION DE CLASES
# =========================================================


def _render_class(
    documented_class,
    config: dict[str, Any]
) -> str:

    settings = config["class_details"]

    parts = [
        f'<article class="class-card" id="{_anchor(documented_class.id)}" '
        f'data-search-label="{_text(documented_class.qualified_name)}">',
        f'<h3>{_text(documented_class.name)}</h3>',
        f'<span class="badge">{_text(documented_class.component_type or documented_class.kind)}</span>',
    ]

    if settings["visibility"]:
        parts.append(
            f'<span class="badge">{_text(documented_class.visibility)}</span>'
        )

    if settings["package"]:
        parts.append(
            _field(
                "Paquete",
                documented_class.package_name or "Paquete por defecto"
            )
        )

    parts.append(
        _field("Archivo", documented_class.file_path)
    )

    if settings["description"]:
        parts.append(
            _field(
                "Descripcion",
                documented_class.description
                or "Sin descripcion documentada."
            )
        )

    if settings["annotations"]:
        parts.append(
            _field(
                "Anotaciones",
                ", ".join(documented_class.annotations)
            )
        )

    if settings["modifiers"]:
        parts.append(
            _field(
                "Modificadores",
                ", ".join(documented_class.modifiers)
            )
        )

    if settings["inheritance"]:
        parts.append(
            _field(
                "Herencia",
                ", ".join(documented_class.extends)
            )
        )

    if settings["interfaces"]:
        parts.append(
            _field(
                "Interfaces implementadas",
                ", ".join(documented_class.implements)
            )
        )

    if settings["authors"]:
        parts.append(
            _field(
                "Autor declarado",
                documented_class.declared_author
            )
        )

        parts.append(
            _field(
                "Autor original del archivo",
                documented_class.history.original_author
            )
        )

        parts.append(
            _field(
                "Colaboradores",
                ", ".join(documented_class.history.contributors)
            )
        )

    if settings["history"]:
        parts.append(
            _field(
                "Fecha de incorporacion",
                documented_class.history.creation_date
            )
        )

        parts.append(
            _field(
                "Ultima modificacion",
                documented_class.history.last_modified_date
            )
        )

        if config["sections"]["git_history"] and documented_class.history.changes:
            parts.append(
                _link(
                    _anchor(f"history::{documented_class.file_path}"),
                    "Consultar historial del archivo"
                )
            )

    if config["sections"]["methods"]:
        parts.append("<h4>Metodos y constructores</h4>")

        if documented_class.methods:
            parts.append("<ul>")

            for method in documented_class.methods:
                parts.append(
                    f'<li>{_link(_anchor(method.id), method.signature)}</li>'
                )

            parts.append("</ul>")

        else:
            parts.append(
                '<p class="muted">No posee metodos o constructores declarados.</p>'
            )

    parts.append("</article>")

    return "".join(parts)


def _render_classes(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    parts = []

    for package in documentation.packages:
        parts.append(
            f'<h3 id="{_package_anchor(package.name, "classes")}">'
            f'{_text(package.name or "Paquete por defecto")}</h3>'
        )

        for documented_class in package.classes:
            parts.append(
                _render_class(
                    documented_class,
                    config
                )
            )

    if not parts:
        parts.append(
            '<p class="muted">No se identificaron clases.</p>'
        )

    return _section("classes", "".join(parts))


# =========================================================
# DOCUMENTACION DE METODOS
# =========================================================


def _render_parameters(method) -> str:
    documented_parameters = {
        parameter.get("name", ""): parameter.get("description", "")
        for parameter in method.javadoc.get("params", [])
    }

    if not method.parameters:
        return ""

    rows = [
        [
            parameter.get("name", ""),
            parameter.get("type", ""),
            documented_parameters.get(
                parameter.get("name", ""),
                ""
            ) or "Sin descripcion documentada.",
        ]
        for parameter in method.parameters
    ]

    return (
        "<h4>Parametros</h4>"
        + _table(
            ["Nombre", "Tipo", "Descripcion"],
            rows
        )
    )


def _render_exceptions(method) -> str:
    declared = method.declared_exceptions
    documented = method.javadoc.get("throws", [])

    if not declared and not documented:
        return ""

    parts = ["<h4>Excepciones</h4>"]

    if declared:
        parts.append("<strong>Declaradas en la firma</strong>")
        parts.append(_list(declared))

    if documented:
        parts.append("<strong>Documentadas mediante Javadoc</strong>")
        parts.append(_list(documented))

    return "".join(parts)


def _render_references(
    method,
    method_index: dict[str, Any]
) -> str:

    if not method.references:
        return ""

    parts = ["<h4>Metodos utilizados</h4><ul>"]

    seen = set()

    for reference in method.references:
        key = (
            reference.name,
            reference.qualifier,
            reference.target_id,
            reference.argument_count,
            tuple(reference.argument_types),
        )

        if key in seen:
            continue

        seen.add(key)

        qualifier = (
            f"{reference.qualifier}."
            if reference.qualifier
            else ""
        )

        label = f"{qualifier}{reference.name}"

        if reference.argument_count is not None:
            arguments = ", ".join(
                item or "?"
                for item in reference.argument_types
            )

            label += f"({arguments})"

        if reference.resolved and reference.target_id in method_index:
            target = method_index[reference.target_id]

            parts.append(
                f'<li>{_link(_anchor(target.id), target.signature)}</li>'
            )

        else:
            parts.append(
                f'<li><code>{_text(label)}</code> '
                '<span class="muted">(sin enlace interno)</span></li>'
            )

    parts.append("</ul>")

    return "".join(parts)


def _render_method(
    method,
    documented_class,
    config: dict[str, Any],
    method_index: dict[str, Any]
) -> str:

    settings = config["method_details"]
    javadoc = method.javadoc

    search_label = (
        f"{documented_class.qualified_name} - "
        f"{method.signature}"
    )

    parts = [
        f'<article class="method-card" id="{_anchor(method.id)}" '
        f'data-search-label="{_text(search_label)}">',
        '<div class="breadcrumb">',
    ]

    if config["sections"]["classes"]:
        parts.append(
            _link(
                _anchor(documented_class.id),
                documented_class.qualified_name
            )
        )
    else:
        parts.append(
            _text(documented_class.qualified_name)
        )

    parts.extend([
        '</div>',
        f'<h3>{_text(method.name)}</h3>',
    ])

    if method.kind == "constructor":
        parts.append('<span class="badge">Constructor</span>')

    if settings["visibility"]:
        parts.append(
            f'<span class="badge">{_text(method.visibility)}</span>'
        )

    if not method.has_body:
        parts.append(
            '<span class="badge">Sin implementacion</span>'
        )

    if settings["signature"]:
        parts.append(
            f'<pre><code>{_text(method.signature)}</code></pre>'
        )

    if settings["description"]:
        parts.append(
            _field(
                "Descripcion",
                javadoc.get("description")
                or "Sin descripcion documentada."
            )
        )

    if settings["annotations"]:
        parts.append(
            _field(
                "Anotaciones",
                ", ".join(method.annotations)
            )
        )

    if settings["modifiers"]:
        parts.append(
            _field(
                "Modificadores",
                ", ".join(method.modifiers)
            )
        )

    if settings["parameters"]:
        parts.append(_render_parameters(method))

    if settings["return"] and method.kind != "constructor":
        parts.append(
            _field("Tipo de retorno", method.return_type)
        )

        if method.return_type != "void":
            parts.append(
                _field(
                    "Descripcion del retorno",
                    javadoc.get("return")
                    or "Sin descripcion documentada."
                )
            )

    if settings["exceptions"]:
        parts.append(_render_exceptions(method))

    if settings["method_references"]:
        parts.append(
            _render_references(
                method,
                method_index
            )
        )

    for setting, (tag, label) in _METHOD_TAGS.items():
        value = javadoc.get(tag)

        if not settings.get(setting) or not value:
            continue

        if setting == "examples":
            parts.append(
                f'<h4>{_text(label)}</h4>'
                f'<pre><code>{_text(value)}</code></pre>'
            )

        elif isinstance(value, list):
            parts.append(
                f'<h4>{_text(label)}</h4>'
                + _list(value)
            )

        else:
            parts.append(_field(label, value))

    parts.append("</article>")

    return "".join(parts)


def _render_methods(
    documentation: ProjectDocumentation,
    config: dict[str, Any]
) -> str:

    method_index = {
        method.id: method
        for method in _all_methods(documentation)
    }

    parts = []

    for package in documentation.packages:
        package_parts = []

        for documented_class in package.classes:
            for method in documented_class.methods:
                package_parts.append(
                    _render_method(
                        method,
                        documented_class,
                        config,
                        method_index
                    )
                )

        if package_parts:
            parts.append(
                f'<h3 id="{_package_anchor(package.name, "methods")}">'
                f'{_text(package.name or "Paquete por defecto")}</h3>'
            )

            parts.extend(package_parts)

    if not parts:
        parts.append(
            '<p class="muted">No se identificaron metodos.</p>'
        )

    return _section("methods", "".join(parts))


# =========================================================
# HISTORIAL GIT
# =========================================================


def _render_history_entries(history) -> str:
    if not history.changes:
        return '<p class="muted">Sin historial disponible.</p>'

    parts = []

    if not history.complete:
        parts.append(
            '<p class="muted">El historial disponible puede ser incompleto.</p>'
        )

    for change in history.changes:
        parts.append(
            '<div class="history-entry">'
            f'<strong>{_text(change.message)}</strong>'
            f'<div class="muted">{_text(change.author)} | {_text(change.date)}</div>'
            f'<code>{_text(change.commit_sha)}</code>'
            '</div>'
        )

    return "".join(parts)


def _render_git_history(
    documentation: ProjectDocumentation
) -> str:

    history = documentation.history

    parts = [
        "<h3>Historial general del proyecto</h3>",
        _field("Autor original", history.original_author),
        _field("Fecha de incorporacion", history.creation_date),
        _field("Ultima modificacion", history.last_modified_date),
        _field("Colaboradores", ", ".join(history.contributors)),
        _render_history_entries(history),
    ]

    processed_files = set()

    for documented_class in _all_classes(documentation):
        file_path = documented_class.file_path

        if file_path in processed_files:
            continue

        processed_files.add(file_path)

        if not documented_class.history.changes:
            continue

        parts.append(
            f'<article class="class-card" '
            f'id="{_anchor(f"history::{file_path}")}">'
            f'<h3>{_text(file_path)}</h3>'
        )

        parts.append(
            _render_history_entries(
                documented_class.history
            )
        )

        parts.append("</article>")

    return _section("git_history", "".join(parts))


# =========================================================
# ADVERTENCIAS
# =========================================================


def _render_warnings(
    documentation: ProjectDocumentation
) -> str:

    if not documentation.warnings:
        return ""

    return (
        '<aside class="warning-panel">'
        '<h2>Advertencias de generacion</h2>'
        '<p>La siguiente informacion puede afectar '
        'la completitud del manual.</p>'
        + _list(documentation.warnings)
        + '</aside>'
    )


# =========================================================
# GENERADOR PRINCIPAL
# =========================================================


def generate_html(
    documentation: ProjectDocumentation,
    policy: dict[str, Any] | None = None,
    output_path: str | Path = "docs/index.html"
) -> Path | None:

    if policy is None:
        policy = load_documentation_policy()

    config = get_format_policy(policy, "html")

    if not config["enabled"]:
        print("HTML documentation generation disabled.")
        return None

    renderers = {
        "cover": lambda: _render_cover(documentation),
        "index": lambda: _render_index(documentation, config),
        "project_information": lambda: _render_project_information(documentation),
        "technologies": lambda: _render_technologies(documentation),
        "project_structure": lambda: _render_project_structure(documentation, config),
        "dependencies": lambda: _render_dependencies(documentation),
        "components": lambda: _render_components(documentation, config),
        "classes": lambda: _render_classes(documentation, config),
        "methods": lambda: _render_methods(documentation, config),
        "git_history": lambda: _render_git_history(documentation),
    }

    css = _CSS

    if config["responsive"]:
        css += _RESPONSIVE_CSS

    parts = [
        "<!DOCTYPE html>",
        '<html lang="es">',
        "<head>",
        '<meta charset="UTF-8">',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
        f'<title>{_text(documentation.metadata.name)} - Documentacion tecnica</title>',
        f"<style>{css}</style>",
        "</head>",
        "<body>",
        "<header>",
        "<div>",
        f'<div class="brand">{_text(documentation.metadata.name)}</div>',
        '<div class="brand-subtitle">Documentacion tecnica | AutoDoc</div>',
        "</div>",
    ]

    if config["search"]:
        parts.append(
            '<div class="search-container">'
            '<input id="search-input" type="search" '
            'aria-label="Buscar clases y metodos" '
            'placeholder="Buscar clases y metodos..." '
            'autocomplete="off">'
            '<div id="search-results" hidden></div>'
            '</div>'
        )

    parts.append("</header>")

    layout_class = (
        "layout"
        if config["sidebar"]
        else "layout no-sidebar"
    )

    parts.append(
        f'<div class="{layout_class}">'
    )

    if config["sidebar"]:
        parts.append(
            _render_sidebar(
                documentation,
                config
            )
        )

    parts.append("<main>")

    parts.append(
        _render_warnings(documentation)
    )

    for section in config["section_order"]:
        parts.append(
            renderers[section]()
        )

    parts.extend([
        "<footer>",
        "Documentacion generada automaticamente mediante AutoDoc.",
        "</footer>",
        "</main>",
        "</div>",
        f"<script>{_JS}</script>",
        "</body>",
        "</html>",
    ])

    path = Path(output_path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    path.write_text(
        "\n".join(parts),
        encoding="utf-8"
    )

    print(f"HTML documentation generated: {path}")

    return path
