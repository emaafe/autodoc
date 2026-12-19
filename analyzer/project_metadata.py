
from __future__ import annotations

import os
import re
import subprocess
import xml.etree.ElementTree as ET

from datetime import datetime, timezone
from pathlib import Path

from analyzer.documentation_models import (
    ProjectMetadata,
    Dependency,
    Technology,
)
from analyzer.project_extractor import find_java_files


# =========================================================
# CONFIGURACION
# =========================================================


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


_FRAMEWORK_PREFIXES = {
    "org.springframework.boot": "Spring Boot",
    "org.springframework": "Spring Framework",
    "org.hibernate": "Hibernate",
    "jakarta.persistence": "Jakarta Persistence",
    "javax.persistence": "Java Persistence API",
    "jakarta.ws.rs": "Jakarta REST",
    "javax.ws.rs": "JAX-RS",
    "jakarta.servlet": "Jakarta Servlet",
    "javax.servlet": "Java Servlet",
    "io.quarkus": "Quarkus",
    "io.micronaut": "Micronaut",
    "org.apache.struts": "Apache Struts",
    "org.apache.camel": "Apache Camel",
    "org.apache.kafka": "Apache Kafka",
    "org.apache.logging.log4j": "Log4j",
    "org.slf4j": "SLF4J",
    "com.fasterxml.jackson": "Jackson",
    "com.google.gson": "Gson",
    "lombok": "Lombok",
    "org.projectlombok": "Lombok",
}


# =========================================================
# API PRINCIPAL
# =========================================================


def extract_project_metadata(
    project_root: str | Path = "."
) -> tuple[ProjectMetadata, list[str]]:

    root = Path(project_root).resolve()

    if not root.is_dir():
        raise NotADirectoryError(
            f"Project directory not found: {root}"
        )

    warnings: list[str] = []

    repository, repository_url = _get_repository_information(root)

    metadata = ProjectMetadata(
        name=repository.split("/")[-1] if repository else root.name,
        repository=repository,
        repository_url=repository_url,
        commit_sha=_run_git(root, "rev-parse", "HEAD"),
        generated_at=datetime.now(timezone.utc).isoformat(),
    )

    java_files = find_java_files(root)

    if java_files:
        metadata.technologies.append(
            Technology(
                name="Java",
                source="Java source files",
                inferred=False
            )
        )

    build_files = _find_build_files(root)

    maven_files = build_files["maven"]
    gradle_files = build_files["gradle"]
    gradle_settings = build_files["gradle_settings"]
    gradle_properties = build_files["gradle_properties"]

    # Maven
    if maven_files:
        metadata.build_tools.append("Maven")

        for path in maven_files:
            try:
                _inspect_maven_file(
                    path,
                    root,
                    metadata
                )

            except (ET.ParseError, OSError, UnicodeError) as error:
                warnings.append(
                    f"Could not inspect {path.relative_to(root).as_posix()}: {error}"
                )

    # Gradle
    if gradle_files or gradle_settings:
        metadata.build_tools.append("Gradle")

        for path in gradle_settings:
            try:
                _inspect_gradle_settings(
                    path,
                    root,
                    metadata
                )

            except (OSError, UnicodeError) as error:
                warnings.append(
                    f"Could not inspect {path.relative_to(root).as_posix()}: {error}"
                )

        for path in gradle_files:
            try:
                _inspect_gradle_file(
                    path,
                    root,
                    metadata
                )

            except (OSError, UnicodeError) as error:
                warnings.append(
                    f"Could not inspect {path.relative_to(root).as_posix()}: {error}"
                )

        for path in gradle_properties:
            try:
                _inspect_gradle_properties(
                    path,
                    root,
                    metadata
                )

            except (OSError, UnicodeError) as error:
                warnings.append(
                    f"Could not inspect {path.relative_to(root).as_posix()}: {error}"
                )

    # Dependencias locales
    for path in build_files["jars"]:
        metadata.dependencies.append(
            Dependency(
                name=path.name,
                source=path.relative_to(root).as_posix(),
                scope="local",
                inferred=False
            )
        )

    # Descripcion alternativa
    if not metadata.description:
        metadata.description = _read_project_description(
            root,
            warnings
        )

    # Tecnologias y frameworks
    _detect_dependency_technologies(metadata)

    _detect_source_technologies(
        java_files,
        root,
        metadata,
        warnings
    )

    metadata.dependencies = _deduplicate_dependencies(
        metadata.dependencies
    )

    metadata.technologies.sort(
        key=lambda item: item.name.lower()
    )

    metadata.build_tools.sort()

    return metadata, warnings


# =========================================================
# INFORMACION DEL REPOSITORIO
# =========================================================


def _run_git(root: Path, *args: str) -> str:
    try:
        result = subprocess.run(
            ["git", "-C", str(root), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False
        )

        if result.returncode != 0:
            return ""

        return result.stdout.strip()

    except (OSError, subprocess.TimeoutExpired):
        return ""


def _get_repository_information(
    root: Path
) -> tuple[str, str]:

    repository = os.getenv("GITHUB_REPOSITORY", "").strip()

    if repository:
        server_url = os.getenv(
            "GITHUB_SERVER_URL",
            "https://github.com"
        ).rstrip("/")

        return repository, f"{server_url}/{repository}"

    remote = _run_git(
        root,
        "remote",
        "get-url",
        "origin"
    )

    if not remote:
        return "", ""

    repository_url = _normalize_repository_url(remote)

    match = re.match(
        r"https?://[^/]+/(.+)",
        repository_url
    )

    repository = match.group(1) if match else ""

    return repository, repository_url


def _normalize_repository_url(remote: str) -> str:
    remote = remote.strip()

    match = re.match(
        r"[^@]+@([^:]+):(.+)",
        remote
    )

    if match:
        remote = f"https://{match.group(1)}/{match.group(2)}"

    elif remote.startswith("ssh://"):
        match = re.match(
            r"ssh://(?:[^@/]+@)?([^/]+)/(.+)",
            remote
        )

        if match:
            remote = f"https://{match.group(1)}/{match.group(2)}"

    # Avoid exposing credentials embedded in remote URLs.
    remote = re.sub(
        r"(https?://)[^/]+@",
        r"\1",
        remote
    )

    if not remote.startswith(("https://", "http://")):
        return ""

    remote = remote.split("?", 1)[0].split("#", 1)[0]

    if remote.endswith(".git"):
        remote = remote[:-4]

    return remote.rstrip("/")


# =========================================================
# DETECCION DE ARCHIVOS DE CONFIGURACION
# =========================================================


def _find_build_files(root: Path) -> dict[str, list[Path]]:
    result: dict[str, list[Path]] = {
        "maven": [],
        "gradle": [],
        "gradle_settings": [],
        "gradle_properties": [],
        "jars": [],
    }

    autodoc_root = Path(__file__).resolve().parent.parent

    for current_dir, directories, files in os.walk(
        root,
        followlinks=False
    ):
        current_path = Path(current_dir)

        directories[:] = sorted(
            directory
            for directory in directories
            if directory not in _EXCLUDED_DIRECTORIES
            and not (current_path / directory).is_symlink()
            and (current_path / directory).resolve() != autodoc_root
        )

        for filename in sorted(files):
            path = current_path / filename

            if path.is_symlink():
                continue

            if filename == "pom.xml":
                result["maven"].append(path)

            elif filename in ("build.gradle", "build.gradle.kts"):
                result["gradle"].append(path)

            elif filename in ("settings.gradle", "settings.gradle.kts"):
                result["gradle_settings"].append(path)

            elif filename == "gradle.properties":
                result["gradle_properties"].append(path)

            elif filename.lower().endswith(".jar"):
                if path.relative_to(root).as_posix().endswith(
                    "gradle/wrapper/gradle-wrapper.jar"
                ):
                    continue

                result["jars"].append(path)

    for paths in result.values():
        paths.sort(
            key=lambda path: (
                len(path.relative_to(root).parts),
                path.as_posix()
            )
        )

    return result


# =========================================================
# MAVEN
# =========================================================


def _xml_text(
    element: ET.Element,
    path: str
) -> str:

    node = element.find(path)

    if node is None or node.text is None:
        return ""

    return node.text.strip()


def _resolve_maven_value(
    value: str,
    properties: dict[str, str]
) -> str:

    result = value

    for _ in range(10):
        updated = re.sub(
            r"\$\{([^}]+)\}",
            lambda match: properties.get(
                match.group(1),
                match.group(0)
            ),
            result
        )

        if updated == result:
            break

        result = updated

    return result


def _inspect_maven_file(
    path: Path,
    root: Path,
    metadata: ProjectMetadata
) -> None:

    xml_root = ET.parse(path).getroot()

    # Remove XML namespaces.
    for element in xml_root.iter():
        if isinstance(element.tag, str):
            element.tag = element.tag.split("}")[-1]

    source = path.relative_to(root).as_posix()

    properties: dict[str, str] = {}

    properties_node = xml_root.find("properties")

    if properties_node is not None:
        for element in properties_node:
            properties[element.tag] = (
                element.text or ""
            ).strip()

    artifact_id = _xml_text(xml_root, "artifactId")

    group_id = (
        _xml_text(xml_root, "groupId")
        or _xml_text(xml_root, "parent/groupId")
    )

    version = (
        _xml_text(xml_root, "version")
        or _xml_text(xml_root, "parent/version")
    )

    properties.update({
        "project.artifactId": artifact_id,
        "project.groupId": group_id,
        "project.version": version,
        "pom.artifactId": artifact_id,
        "pom.groupId": group_id,
        "pom.version": version,
    })

    version = _resolve_maven_value(
        version,
        properties
    )

    if path.parent == root:
        name = (
            _xml_text(xml_root, "name")
            or artifact_id
        )

        if name:
            metadata.name = _resolve_maven_value(
                name,
                properties
            )

        if version:
            metadata.version = version

        description = _xml_text(
            xml_root,
            "description"
        )

        if description:
            metadata.description = _resolve_maven_value(
                description,
                properties
            )

    java_version = (
        properties.get("maven.compiler.release")
        or properties.get("java.version")
        or properties.get("maven.compiler.source")
        or ""
    )

    if java_version:
        _add_technology(
            metadata,
            Technology(
                name="Java",
                version=_resolve_maven_value(
                    java_version,
                    properties
                ),
                source=source,
                inferred=False
            )
        )

    parent_group = _xml_text(
        xml_root,
        "parent/groupId"
    )

    parent_artifact = _xml_text(
        xml_root,
        "parent/artifactId"
    )

    if (
        parent_group == "org.springframework.boot"
        and parent_artifact == "spring-boot-starter-parent"
    ):
        _add_technology(
            metadata,
            Technology(
                name="Spring Boot",
                version=_resolve_maven_value(
                    _xml_text(xml_root, "parent/version"),
                    properties
                ),
                source=source,
                inferred=False
            )
        )

    managed_versions: dict[tuple[str, str], str] = {}

    for dependency in xml_root.findall(
        "./dependencyManagement/dependencies/dependency"
    ):
        group = _resolve_maven_value(
            _xml_text(dependency, "groupId"),
            properties
        )

        name = _resolve_maven_value(
            _xml_text(dependency, "artifactId"),
            properties
        )

        managed_version = _resolve_maven_value(
            _xml_text(dependency, "version"),
            properties
        )

        if group and name and managed_version:
            managed_versions[(group, name)] = managed_version

    for dependency in xml_root.findall(
        "./dependencies/dependency"
    ):
        group = _resolve_maven_value(
            _xml_text(dependency, "groupId"),
            properties
        )

        name = _resolve_maven_value(
            _xml_text(dependency, "artifactId"),
            properties
        )

        if not name:
            continue

        dependency_version = _resolve_maven_value(
            _xml_text(dependency, "version"),
            properties
        )

        if not dependency_version:
            dependency_version = managed_versions.get(
                (group, name),
                ""
            )

        metadata.dependencies.append(
            Dependency(
                name=name,
                group=group,
                version=dependency_version,
                scope=_xml_text(dependency, "scope") or "compile",
                source=source,
                inferred=False
            )
        )


# =========================================================
# GRADLE
# =========================================================


def _inspect_gradle_settings(
    path: Path,
    root: Path,
    metadata: ProjectMetadata
) -> None:

    if path.parent != root:
        return

    content = path.read_text(encoding="utf-8")

    match = re.search(
        r"""rootProject\.name\s*=\s*["']([^"']+)["']""",
        content
    )

    if match:
        metadata.name = match.group(1)


def _inspect_gradle_properties(
    path: Path,
    root: Path,
    metadata: ProjectMetadata
) -> None:

    if path.parent != root or metadata.version:
        return

    content = path.read_text(encoding="utf-8")

    match = re.search(
        r"(?m)^\s*version\s*=\s*(.+?)\s*$",
        content
    )

    if match:
        metadata.version = match.group(1).strip()


def _inspect_gradle_file(
    path: Path,
    root: Path,
    metadata: ProjectMetadata
) -> None:

    content = path.read_text(encoding="utf-8")
    source = path.relative_to(root).as_posix()

    if path.parent == root:
        match = re.search(
            r"""(?m)^\s*version\s*=\s*["']([^"']+)["']""",
            content
        )

        if match:
            metadata.version = match.group(1)

        match = re.search(
            r"""(?m)^\s*description\s*=\s*["']([^"']+)["']""",
            content
        )

        if match and not metadata.description:
            metadata.description = match.group(1)

    java_match = re.search(
        r"JavaLanguageVersion\.of\(\s*(\d+)\s*\)",
        content
    )

    if not java_match:
        java_match = re.search(
            r"JavaVersion\.VERSION_(?:1_)?(\d+)",
            content
        )

    if java_match:
        _add_technology(
            metadata,
            Technology(
                name="Java",
                version=java_match.group(1),
                source=source,
                inferred=False
            )
        )

    spring_match = re.search(
        r"""id\s*\(?\s*["']org\.springframework\.boot["']\s*\)?(?:\s+version\s*\(?\s*["']([^"']+)["'])?""",
        content
    )

    if spring_match:
        _add_technology(
            metadata,
            Technology(
                name="Spring Boot",
                version=spring_match.group(1) or "",
                source=source,
                inferred=False
            )
        )

    dependency_pattern = re.compile(
        r"""(?m)^\s*(implementation|api|compileOnly|runtimeOnly|testImplementation|testRuntimeOnly|testCompileOnly|annotationProcessor|compile|runtime|providedCompile)\s*\(?\s*["']([^"'\n]+)["']"""
    )

    for match in dependency_pattern.finditer(content):
        scope = match.group(1)
        coordinate = match.group(2)

        parts = coordinate.split(":")

        if len(parts) < 2:
            continue

        metadata.dependencies.append(
            Dependency(
                name=parts[1],
                group=parts[0],
                version=parts[2] if len(parts) > 2 else "",
                scope=scope,
                source=source,
                inferred=False
            )
        )


# =========================================================
# DESCRIPCION DEL PROYECTO
# =========================================================


def _read_project_description(
    root: Path,
    warnings: list[str]
) -> str:

    candidates = (
        "README.md",
        "README.MD",
        "README.txt",
        "README",
        "readme.md",
    )

    for filename in candidates:
        path = root / filename

        if not path.is_file() or path.is_symlink():
            continue

        try:
            content = path.read_text(encoding="utf-8")

        except (OSError, UnicodeError) as error:
            warnings.append(
                f"Could not read {filename}: {error}"
            )
            continue

        paragraph: list[str] = []

        for line in content.splitlines():
            stripped = line.strip()

            if not stripped:
                if paragraph:
                    return " ".join(paragraph)

                continue

            if stripped.startswith((
                "#",
                "![",
                "[![",
                "<",
                "```",
                "---",
                "===",
                "|",
                "- ",
                "* ",
            )):
                if paragraph:
                    return " ".join(paragraph)

                continue

            paragraph.append(stripped)

        if paragraph:
            return " ".join(paragraph)

    return ""


# =========================================================
# TECNOLOGIAS Y FRAMEWORKS
# =========================================================


def _detect_dependency_technologies(
    metadata: ProjectMetadata
) -> None:

    for dependency in metadata.dependencies:
        if dependency.scope.lower().startswith("test"):
            continue

        technology_name = _match_framework(
            dependency.group
        )

        if not technology_name:
            continue

        _add_technology(
            metadata,
            Technology(
                name=technology_name,
                source=dependency.source,
                inferred=True
            )
        )


def _detect_source_technologies(
    java_files: list[Path],
    root: Path,
    metadata: ProjectMetadata,
    warnings: list[str]
) -> None:

    import_pattern = re.compile(
        r"(?m)^\s*import\s+(?:static\s+)?([\w.]+)(?:\.\*)?\s*;"
    )

    for path in java_files:
        try:
            content = path.read_text(encoding="utf-8")

        except (OSError, UnicodeError) as error:
            warnings.append(
                f"Could not inspect imports in {path.relative_to(root).as_posix()}: {error}"
            )
            continue

        for imported_name in import_pattern.findall(content):
            technology_name = _match_framework(
                imported_name.rstrip(".")
            )

            if not technology_name:
                continue

            _add_technology(
                metadata,
                Technology(
                    name=technology_name,
                    source=path.relative_to(root).as_posix(),
                    inferred=True
                )
            )


def _match_framework(value: str) -> str:
    prefixes = sorted(
        _FRAMEWORK_PREFIXES,
        key=len,
        reverse=True
    )

    for prefix in prefixes:
        if value == prefix or value.startswith(prefix + "."):
            return _FRAMEWORK_PREFIXES[prefix]

    return ""


def _add_technology(
    metadata: ProjectMetadata,
    technology: Technology
) -> None:

    for existing in metadata.technologies:
        if existing.name != technology.name:
            continue

        if existing.inferred and not technology.inferred:
            existing.source = technology.source
            existing.inferred = False

        if technology.version and not existing.version:
            existing.version = technology.version
            existing.source = technology.source

        elif (
            technology.version
            and existing.version
            and technology.version != existing.version
        ):
            metadata.technologies.append(technology)

        return

    metadata.technologies.append(technology)


def _deduplicate_dependencies(
    dependencies: list[Dependency]
) -> list[Dependency]:

    result: dict[tuple[str, ...], Dependency] = {}

    for dependency in dependencies:
        key = (
            dependency.group,
            dependency.name,
            dependency.version,
            dependency.scope,
            dependency.source
        )

        result[key] = dependency

    return sorted(
        result.values(),
        key=lambda item: (
            item.group.lower(),
            item.name.lower(),
            item.version,
            item.scope,
            item.source
        )
    )
