
from __future__ import annotations

import subprocess
from copy import deepcopy
from pathlib import Path

from analyzer.documentation_models import (
    GitChange,
    GitHistory,
    DocumentedPackage,
)


# =========================================================
# CONFIGURACION
# =========================================================


_FIELD_SEPARATOR = "\x1f"
_RECORD_SEPARATOR = "\x1e"

_LOG_FORMAT = "%H%x1f%an%x1f%aI%x1f%s%x1e"

_GIT_TIMEOUT = 60


# =========================================================
# EJECUCION DE GIT
# =========================================================


def _run_git(root: Path, *args: str) -> str:

    result = subprocess.run(
        ["git", "--no-pager", "-C", str(root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=_GIT_TIMEOUT,
        check=False
    )

    if result.returncode != 0:
        raise RuntimeError(
            result.stderr.strip()
            or "Git command failed"
        )

    return result.stdout.strip()


def _is_git_repository(root: Path) -> bool:

    try:
        repository_root = _run_git(
            root,
            "rev-parse",
            "--show-toplevel"
        )

        return Path(repository_root).resolve() == root.resolve()

    except (
        RuntimeError,
        OSError,
        subprocess.TimeoutExpired
    ):
        return False


def _is_shallow_repository(root: Path) -> bool:

    result = _run_git(
        root,
        "rev-parse",
        "--is-shallow-repository"
    )

    if result not in ("true", "false"):
        raise RuntimeError(
            "Could not determine Git history completeness"
        )

    return result == "true"


# =========================================================
# PROCESAMIENTO DEL HISTORIAL
# =========================================================


def _parse_git_log(output: str) -> list[GitChange]:

    changes: list[GitChange] = []

    if not output:
        return changes

    for record in output.split(_RECORD_SEPARATOR):
        record = record.strip("\r\n")

        if not record:
            continue

        fields = record.split(
            _FIELD_SEPARATOR,
            3
        )

        if len(fields) != 4:
            raise ValueError(
                "Unexpected Git history record"
            )

        commit_sha, author, date, message = fields

        changes.append(
            GitChange(
                commit_sha=commit_sha,
                author=author,
                date=date,
                message=message
            )
        )

    return changes


def _build_history(
    changes: list[GitChange],
    complete: bool,
    creation_changes: list[GitChange]
) -> GitHistory:

    if not changes:
        return GitHistory(
            complete=complete
        )

    contributors = list(
        dict.fromkeys(
            change.author
            for change in changes
            if change.author
        )
    )

    original_author = ""
    creation_date = ""

    if complete and len(creation_changes) == 1:
        original_author = creation_changes[0].author
        creation_date = creation_changes[0].date

    return GitHistory(
        original_author=original_author,
        creation_date=creation_date,
        last_modified_date=changes[0].date,
        contributors=contributors,
        changes=changes,
        complete=complete
    )


# =========================================================
# HISTORIAL GENERAL DEL PROYECTO
# =========================================================


def extract_project_history(
    project_root: str | Path = "."
) -> GitHistory:

    root = Path(project_root).resolve()

    if not _is_git_repository(root):
        return GitHistory()

    shallow = _is_shallow_repository(root)

    output = _run_git(
        root,
        "log",
        "--topo-order",
        f"--format={_LOG_FORMAT}",
        "HEAD"
    )

    changes = _parse_git_log(output)

    creation_changes: list[GitChange] = []

    if not shallow:
        creation_output = _run_git(
            root,
            "log",
            "--max-parents=0",
            f"--format={_LOG_FORMAT}",
            "HEAD"
        )

        creation_changes = _parse_git_log(
            creation_output
        )

    return _build_history(
        changes,
        complete=not shallow,
        creation_changes=creation_changes
    )


# =========================================================
# HISTORIAL DE ARCHIVOS
# =========================================================


def extract_file_history(
    project_root: str | Path,
    file_path: str
) -> GitHistory:

    root = Path(project_root).resolve()

    if not _is_git_repository(root):
        return GitHistory()

    path = (root / file_path).resolve()

    if not path.is_relative_to(root):
        raise ValueError(
            f"File is outside project root: {file_path}"
        )

    relative_path = path.relative_to(root).as_posix()

    shallow = _is_shallow_repository(root)

    output = _run_git(
        root,
        "--literal-pathspecs",
        "log",
        "--follow",
        "--find-renames",
        f"--format={_LOG_FORMAT}",
        "HEAD",
        "--",
        relative_path
    )

    changes = _parse_git_log(output)

    creation_changes: list[GitChange] = []

    if not shallow and changes:
        creation_output = _run_git(
            root,
            "--literal-pathspecs",
            "log",
            "--follow",
            "--find-renames",
            "--diff-filter=A",
            f"--format={_LOG_FORMAT}",
            "HEAD",
            "--",
            relative_path
        )

        creation_changes = _parse_git_log(
            creation_output
        )

    return _build_history(
        changes,
        complete=(
            not shallow
            and len(creation_changes) == 1
        ),
        creation_changes=creation_changes
    )


# =========================================================
# ENRIQUECIMIENTO DEL MODELO DOCUMENTAL
# =========================================================


def enrich_project_history(
    packages: list[DocumentedPackage],
    project_root: str | Path = "."
) -> tuple[GitHistory, list[str]]:

    root = Path(project_root).resolve()

    warnings: list[str] = []

    if not _is_git_repository(root):
        warnings.append(
            "Git repository not available. "
            "Project history could not be extracted."
        )

        return GitHistory(), warnings

    try:
        project_history = extract_project_history(root)

    except (
        RuntimeError,
        OSError,
        ValueError,
        subprocess.TimeoutExpired
    ) as error:

        project_history = GitHistory()

        warnings.append(
            f"Could not extract project Git history: {error}"
        )

    if project_history.changes and not project_history.complete:
        warnings.append(
            "Git history is incomplete. "
            "Original authors and creation dates "
            "may not be available."
        )

    history_cache: dict[str, GitHistory] = {}

    for package in packages:
        for documented_class in package.classes:

            file_path = documented_class.file_path

            if file_path not in history_cache:

                try:
                    history_cache[file_path] = (
                        extract_file_history(
                            root,
                            file_path
                        )
                    )

                    if not history_cache[file_path].complete:
                        warnings.append(
                            f"Incomplete Git history for {file_path}"
                        )

                except (
                    RuntimeError,
                    OSError,
                    ValueError,
                    subprocess.TimeoutExpired
                ) as error:

                    history_cache[file_path] = GitHistory()

                    warnings.append(
                        f"Could not extract Git history "
                        f"for {file_path}: {error}"
                    )

            documented_class.history = deepcopy(
                history_cache[file_path]
            )

    return project_history, warnings
