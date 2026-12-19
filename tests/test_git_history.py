
import shutil
import subprocess

import pytest

from analyzer.git_history import (
    extract_project_history,
    extract_file_history,
    enrich_project_history,
)

from analyzer.project_extractor import (
    extract_project_packages,
)


@pytest.fixture
def git_repository(tmp_path):
    if shutil.which("git") is None:
        pytest.skip("Git is not available")

    def git(*args):
        subprocess.run(
            ["git", "-C", str(tmp_path), *args],
            check=True,
            capture_output=True
        )

    git("init")
    git("config", "user.name", "Autor Original")
    git("config", "user.email", "autor@example.com")
    git("config", "commit.gpgsign", "false")

    java_file = tmp_path / "TestService.java"

    java_file.write_text(
        "package com.example; public class TestService {}",
        encoding="utf-8"
    )

    git("add", ".")
    git("commit", "-m", "Initial Java class")

    git("config", "user.name", "Segundo Autor")
    git("config", "user.email", "segundo@example.com")

    java_file.write_text(
        "package com.example; public class TestService "
        "{ public void execute() {} }",
        encoding="utf-8"
    )

    git("add", ".")
    git("commit", "-m", "Add execute method")

    return tmp_path, git


def test_directory_without_git(tmp_path):
    history, warnings = enrich_project_history([], tmp_path)

    assert not history.complete
    assert history.changes == []
    assert warnings


def test_project_history(git_repository):
    root, git = git_repository

    history = extract_project_history(root)

    assert history.complete
    assert history.original_author == "Autor Original"
    assert history.creation_date
    assert history.last_modified_date
    assert len(history.changes) == 2

    assert history.changes[0].message == "Add execute method"

    assert set(history.contributors) == {
        "Autor Original",
        "Segundo Autor"
    }


def test_file_history(git_repository):
    root, git = git_repository

    history = extract_file_history(
        root,
        "TestService.java"
    )

    assert history.complete
    assert history.original_author == "Autor Original"
    assert len(history.changes) == 2


def test_class_history(git_repository):
    root, git = git_repository

    packages, extraction_warnings = (
        extract_project_packages(root)
    )

    history, history_warnings = (
        enrich_project_history(packages, root)
    )

    assert extraction_warnings == []
    assert history_warnings == []

    expected = extract_file_history(
        root,
        "TestService.java"
    )

    assert packages[0].classes[0].history == expected


def test_renamed_file_history(git_repository):
    root, git = git_repository

    git("mv", "TestService.java", "RenamedService.java")
    git("commit", "-m", "Rename Java file")

    history = extract_file_history(
        root,
        "RenamedService.java"
    )

    assert history.complete
    assert history.original_author == "Autor Original"
    assert len(history.changes) == 3

    assert history.changes[0].message == "Rename Java file"


def test_shallow_history_simulation(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "analyzer.git_history._is_git_repository",
        lambda root: True
    )

    monkeypatch.setattr(
        "analyzer.git_history._is_shallow_repository",
        lambda root: True
    )

    record = (
        "abc123\x1f"
        "Segundo Autor\x1f"
        "2026-12-18T17:00:00-03:00\x1f"
        "Last change\x1e"
    )

    monkeypatch.setattr(
        "analyzer.git_history._run_git",
        lambda root, *args: record
    )

    history = extract_project_history(tmp_path)

    assert not history.complete
    assert history.original_author == ""
    assert history.creation_date == ""
    assert len(history.changes) == 1
    assert history.last_modified_date
