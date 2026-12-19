
import pytest

from analyzer.project_metadata import (
    extract_project_metadata,
    _normalize_repository_url,
)


@pytest.fixture(autouse=True)
def clean_github_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("GITHUB_SERVER_URL", raising=False)


def test_conventional_java_project(tmp_path):
    (tmp_path / "TestService.java").write_text(
        "package com.example; public class TestService {}",
        encoding="utf-8"
    )

    (tmp_path / "README.md").write_text(
        "# TestService\n\nProyecto Java de prueba.",
        encoding="utf-8"
    )

    metadata, warnings = extract_project_metadata(tmp_path)

    assert metadata.name == tmp_path.name
    assert metadata.description == "Proyecto Java de prueba."
    assert metadata.version == ""
    assert metadata.build_tools == []
    assert metadata.dependencies == []
    assert warnings == []

    assert metadata.technologies[0].name == "Java"


def test_maven_project(tmp_path):
    (tmp_path / "pom.xml").write_text(
        """
<project>
    <modelVersion>4.0.0</modelVersion>
    <groupId>com.example</groupId>
    <artifactId>test-service</artifactId>
    <version>1.0.0</version>
    <name>Test Service</name>
    <description>Proyecto Maven de prueba.</description>

    <properties>
        <java.version>17</java.version>
    </properties>

    <dependencies>
        <dependency>
            <groupId>org.springframework.boot</groupId>
            <artifactId>spring-boot-starter-web</artifactId>
            <version>3.4.0</version>
        </dependency>
    </dependencies>
</project>
""",
        encoding="utf-8"
    )

    metadata, warnings = extract_project_metadata(tmp_path)

    assert metadata.name == "Test Service"
    assert metadata.version == "1.0.0"
    assert metadata.description == "Proyecto Maven de prueba."
    assert metadata.build_tools == ["Maven"]
    assert warnings == []

    technologies = {
        item.name: item
        for item in metadata.technologies
    }

    assert technologies["Java"].version == "17"
    assert technologies["Spring Boot"].inferred

    dependency = metadata.dependencies[0]

    assert dependency.name == "spring-boot-starter-web"
    assert dependency.version == "3.4.0"
    assert dependency.scope == "compile"


def test_gradle_project(tmp_path):
    (tmp_path / "settings.gradle").write_text(
        "rootProject.name = 'gradle-test'",
        encoding="utf-8"
    )

    (tmp_path / "build.gradle").write_text(
        """
version = '2.0.0'

dependencies {
    implementation 'org.slf4j:slf4j-api:2.0.16'
}
""",
        encoding="utf-8"
    )

    metadata, warnings = extract_project_metadata(tmp_path)

    assert metadata.name == "gradle-test"
    assert metadata.version == "2.0.0"
    assert metadata.build_tools == ["Gradle"]
    assert warnings == []

    assert metadata.technologies[0].name == "SLF4J"

    dependency = metadata.dependencies[0]

    assert dependency.name == "slf4j-api"
    assert dependency.version == "2.0.16"
    assert dependency.scope == "implementation"


def test_github_repository_information(tmp_path, monkeypatch):
    monkeypatch.setenv(
        "GITHUB_REPOSITORY",
        "example/test-project"
    )

    monkeypatch.setenv(
        "GITHUB_SERVER_URL",
        "https://github.com"
    )

    metadata, warnings = extract_project_metadata(tmp_path)

    assert metadata.repository == "example/test-project"
    assert metadata.repository_url == (
        "https://github.com/example/test-project"
    )

    assert metadata.name == "test-project"


def test_repository_url_normalization():
    assert _normalize_repository_url(
        "git@github.com:example/project.git"
    ) == "https://github.com/example/project"

    assert _normalize_repository_url(
        "https://user:token@github.com/example/project.git"
    ) == "https://github.com/example/project"


def test_invalid_maven_configuration(tmp_path):
    (tmp_path / "pom.xml").write_text(
        "<project>",
        encoding="utf-8"
    )

    metadata, warnings = extract_project_metadata(tmp_path)

    assert warnings
    assert "pom.xml" in warnings[0]
