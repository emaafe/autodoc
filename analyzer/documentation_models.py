from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class GitChange:
    commit_sha: str
    author: str
    date: str
    message: str


@dataclass
class GitHistory:
    original_author: str = ""
    creation_date: str = ""
    last_modified_date: str = ""
    contributors: list[str] = field(default_factory=list)
    changes: list[GitChange] = field(default_factory=list)
    complete: bool = False


@dataclass
class Dependency:
    name: str
    group: str = ""
    version: str = ""
    scope: str = ""
    source: str = ""
    inferred: bool = False


@dataclass
class Technology:
    name: str
    version: str = ""
    source: str = ""
    inferred: bool = False


@dataclass
class MethodReference:
    name: str
    qualifier: str = ""
    target_id: str = ""
    resolved: bool = False
    argument_count: int | None = None
    argument_types: list[str] = field(default_factory=list)
    resolution_reason: str = ""
    qualifier_type: str = ""
    qualifier_kind: str = ""
    invocation_id: str = ""
    argument_invocation_ids: list[str] = field(default_factory=list)
    qualifier_invocation_id: str = ""


@dataclass
class DocumentedMethod:
    id: str
    name: str
    signature: str
    visibility: str = ""
    kind: str = "method"
    return_type: str = ""
    parameters: list[dict[str, Any]] = field(default_factory=list)
    javadoc: dict[str, Any] = field(default_factory=dict)
    annotations: list[str] = field(default_factory=list)
    modifiers: list[str] = field(default_factory=list)
    declared_exceptions: list[str] = field(default_factory=list)
    references: list[MethodReference] = field(default_factory=list)
    line_start: int | None = None
    line_end: int | None = None
    has_body: bool = True


@dataclass
class DocumentedClass:
    id: str
    name: str
    qualified_name: str
    package_name: str
    file_path: str
    kind: str = "class"
    component_type: str = ""
    visibility: str = ""
    description: str = ""
    declared_author: str = ""
    javadoc: dict[str, Any] = field(default_factory=dict)
    annotations: list[str] = field(default_factory=list)
    modifiers: list[str] = field(default_factory=list)
    extends: list[str] = field(default_factory=list)
    implements: list[str] = field(default_factory=list)
    methods: list[DocumentedMethod] = field(default_factory=list)
    history: GitHistory = field(default_factory=GitHistory)
    imports: list[str] = field(default_factory=list)
    static_imports: list[str] = field(default_factory=list)
    fields: dict[str, str] = field(default_factory=dict)


@dataclass
class DocumentedPackage:
    name: str
    classes: list[DocumentedClass] = field(default_factory=list)


@dataclass
class ProjectMetadata:
    name: str
    version: str = ""
    description: str = ""
    repository: str = ""
    repository_url: str = ""
    commit_sha: str = ""
    generated_at: str = ""
    build_tools: list[str] = field(default_factory=list)
    technologies: list[Technology] = field(default_factory=list)
    dependencies: list[Dependency] = field(default_factory=list)


@dataclass
class ProjectDocumentation:
    metadata: ProjectMetadata
    packages: list[DocumentedPackage] = field(default_factory=list)
    history: GitHistory = field(default_factory=GitHistory)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)