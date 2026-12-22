
import json

from unittest.mock import Mock

import pytest

from analyzer import pr_commenter


# =========================================================
# DATOS DE PRUEBA
# =========================================================


@pytest.fixture(autouse=True)
def isolated_github_context(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    variables = [
        "GITHUB_TOKEN",
        "GITHUB_REPOSITORY",
        "GITHUB_SERVER_URL",
        "GITHUB_EVENT_PATH",
        "PR_NUMBER",
    ]

    for variable in variables:
        monkeypatch.delenv(variable, raising=False)


def create_entry(status="NEEDS REVIEW"):
    return {
        "file": "src/main/java/com/example/CustomerController.java",
        "method": {
            "file_path": "src/main/java/com/example/CustomerController.java",
            "class_name": "CustomerController",
            "method_name": "find",
            "signature": "public CustomerDTO find(Long id)",
            "line_start": 26,
            "line_end": 29,
            "javadoc": {
                "description": "Delega la búsqueda de un cliente al servicio."
            }
        },
        "final_status": status,
        "details": {
            "final_status": status,
            "reason": "Información insuficiente.",
            "details": {
                "result": "UNCERTAIN",
                "explanation": "Información insuficiente."
            }
        }
    }


@pytest.fixture
def github_context(tmp_path, monkeypatch):
    event_path = tmp_path / "event.json"

    event_path.write_text(
        json.dumps({
            "pull_request": {
                "number": 45,
                "head": {
                    "sha": "abc123"
                }
            }
        }),
        encoding="utf-8"
    )

    monkeypatch.setenv("GITHUB_TOKEN", "test-token")
    monkeypatch.setenv("GITHUB_REPOSITORY", "emaafe/test-autodoc-java")
    monkeypatch.setenv("GITHUB_SERVER_URL", "https://github.com")
    monkeypatch.setenv("GITHUB_EVENT_PATH", str(event_path))
    monkeypatch.setenv("PR_NUMBER", "45")

    return event_path


# =========================================================
# RESUMEN DEL PR
# =========================================================


def test_summary_header():
    summary = pr_commenter.build_summary([
        create_entry()
    ])

    assert summary.startswith("## Resultados de AutoDoc\n\n")


def test_all_pass():
    summary = pr_commenter.build_summary([
        create_entry("PASS"),
        create_entry("PASS"),
    ])

    assert "Todos los métodos evaluados superaron la validación." in summary
    assert "**FAIL" not in summary
    assert "**NEEDS REVIEW" not in summary


def test_empty_report():
    summary = pr_commenter.build_summary([])

    assert "No se encontraron métodos Java evaluables." in summary
    assert "Todos los métodos evaluados superaron la validación." not in summary


def test_fail_summary():
    summary = pr_commenter.build_summary([
        create_entry("FAIL")
    ])

    assert "**FAIL (incumplimientos bloqueantes):**" in summary
    assert "**NEEDS REVIEW:**" not in summary


def test_review_summary():
    summary = pr_commenter.build_summary([
        create_entry("NEEDS REVIEW")
    ])

    assert "**NEEDS REVIEW:**" in summary
    assert "**FAIL" not in summary


def test_mixed_summary():
    summary = pr_commenter.build_summary([
        create_entry("PASS"),
        create_entry("FAIL"),
        create_entry("NEEDS REVIEW"),
    ])

    assert "**FAIL (incumplimientos bloqueantes):**" in summary
    assert "**NEEDS REVIEW:**" in summary

    assert summary.index("**FAIL") < summary.index("**NEEDS REVIEW")


def test_generated_footer():
    summary = pr_commenter.build_summary([
        create_entry()
    ])

    assert summary.endswith("_Generado por AutoDoc_")


# =========================================================
# IDENTIFICACION DEL METODO
# =========================================================


def test_method_class():
    result = pr_commenter.format_method(create_entry())

    assert "**CustomerController**" in result


def test_method_signature():
    result = pr_commenter.format_method(create_entry())

    assert "`public CustomerDTO find(Long id)`" in result


def test_method_file():
    result = pr_commenter.format_method(create_entry())

    assert (
        "src/main/java/com/example/CustomerController.java"
        in result
    )


def test_method_lines():
    result = pr_commenter.format_method(create_entry())

    assert "Líneas: 26-29" in result


def test_single_method_line():
    entry = create_entry()
    entry["method"]["line_end"] = 26

    result = pr_commenter.format_method(entry)

    assert "Línea: 26" in result
    assert "Líneas:" not in result


def test_method_without_line_end():
    entry = create_entry()
    entry["method"].pop("line_end")

    result = pr_commenter.format_method(entry)

    assert "Línea: 26" in result


def test_method_without_line_information():
    entry = create_entry()

    entry["method"].pop("line_start")
    entry["method"].pop("line_end")

    result = pr_commenter.format_method(entry)

    assert "Línea:" not in result
    assert "Líneas:" not in result


def test_method_description():
    result = pr_commenter.format_method(create_entry())

    assert "Delega la búsqueda de un cliente al servicio." in result


def test_method_reason():
    result = pr_commenter.format_method(create_entry())

    assert "Problema: Información insuficiente." in result


def test_method_without_description():
    entry = create_entry()
    entry["method"]["javadoc"]["description"] = ""

    result = pr_commenter.format_method(entry)

    assert "Descripción:" not in result
    assert "Problema:" in result


def test_method_without_signature():
    entry = create_entry()
    entry["method"].pop("signature")

    result = pr_commenter.format_method(entry)

    assert "`find`" in result


def test_method_without_class():
    entry = create_entry()
    entry["method"].pop("class_name")

    result = pr_commenter.format_method(entry)

    assert result.startswith("- `public CustomerDTO find(Long id)`")


def test_file_path_fallback():
    entry = create_entry()
    entry["method"].pop("file_path")

    result = pr_commenter.format_method(entry)

    assert entry["file"] in result


def test_method_without_file_path():
    entry = create_entry()

    entry.pop("file")
    entry["method"].pop("file_path")

    result = pr_commenter.format_method(entry)

    assert "Archivo:" not in result
    assert "`public CustomerDTO find(Long id)`" in result


def test_overloaded_methods():
    first = create_entry()
    second = create_entry()

    second["method"]["signature"] = (
        "public CustomerDTO find(String email)"
    )

    summary = pr_commenter.build_summary([
        first,
        second
    ])

    assert "find(Long id)" in summary
    assert "find(String email)" in summary


def test_same_method_in_different_classes():
    first = create_entry()
    second = create_entry()

    second["method"]["class_name"] = "CustomerService"
    second["method"]["file_path"] = (
        "src/main/java/com/example/CustomerService.java"
    )

    summary = pr_commenter.build_summary([
        first,
        second
    ])

    assert "**CustomerController**" in summary
    assert "**CustomerService**" in summary
    assert "CustomerController.java" in summary
    assert "CustomerService.java" in summary


# =========================================================
# ENLACES AL CODIGO FUENTE
# =========================================================


def test_source_link(github_context):
    result = pr_commenter.format_method(create_entry())

    expected = (
        "https://github.com/emaafe/test-autodoc-java"
        "/blob/abc123/"
        "src/main/java/com/example/CustomerController.java"
        "#L26-L29"
    )

    assert expected in result


def test_source_link_single_line(github_context):
    entry = create_entry()
    entry["method"]["line_end"] = 26

    result = pr_commenter.format_method(entry)

    assert "#L26)" in result
    assert "#L26-L26" not in result


def test_source_link_without_lines(github_context):
    entry = create_entry()

    entry["method"].pop("line_start")
    entry["method"].pop("line_end")

    result = pr_commenter.format_method(entry)

    assert "/blob/abc123/" in result
    assert "#L" not in result


def test_source_link_without_github_context():
    result = pr_commenter.format_method(create_entry())

    assert "Archivo:" in result
    assert "/blob/" not in result


def test_source_link_with_windows_path(github_context):
    entry = create_entry()

    entry["method"]["file_path"] = (
        r"src\main\java\com\example\CustomerController.java"
    )

    result = pr_commenter.format_method(entry)

    assert (
        "/blob/abc123/src/main/java/com/example/CustomerController.java"
        in result
    )


def test_source_link_with_spaces(github_context):
    entry = create_entry()

    entry["method"]["file_path"] = (
        "src/main/java/my package/Example.java"
    )

    result = pr_commenter.format_method(entry)

    assert "my%20package/Example.java" in result


def test_source_link_enterprise(github_context, monkeypatch):
    monkeypatch.setenv(
        "GITHUB_SERVER_URL",
        "https://github.empresa.com"
    )

    result = pr_commenter.format_method(create_entry())

    assert (
        "https://github.empresa.com/emaafe/test-autodoc-java/blob/abc123/"
        in result
    )


def test_pr_head_sha(github_context):
    assert pr_commenter._get_pr_head_sha() == "abc123"


def test_pr_head_sha_not_available():
    assert pr_commenter._get_pr_head_sha() == ""


def test_invalid_event_json(github_context):
    github_context.write_text(
        "invalid json",
        encoding="utf-8"
    )

    assert pr_commenter._get_pr_head_sha() == ""


def test_event_without_pull_request(github_context):
    github_context.write_text(
        "{}",
        encoding="utf-8"
    )

    assert pr_commenter._get_pr_head_sha() == ""


def test_missing_event_file(github_context):
    github_context.unlink()

    assert pr_commenter._get_pr_head_sha() == ""


def test_does_not_use_merge_sha(github_context, monkeypatch):
    monkeypatch.setenv("GITHUB_SHA", "merge-sha")

    result = pr_commenter.format_method(create_entry())

    assert "/blob/abc123/" in result
    assert "merge-sha" not in result


# =========================================================
# RAZONES DE VALIDACION
# =========================================================


def test_direct_reason():
    entry = create_entry()

    assert (
        pr_commenter.extract_reason(entry)
        == "Información insuficiente."
    )


def test_nested_explanation():
    entry = create_entry()
    entry["details"].pop("reason")

    assert (
        pr_commenter.extract_reason(entry)
        == "Información insuficiente."
    )


def test_fail_with_rule_issue():
    entry = create_entry("FAIL")

    entry["details"] = {
        "reason": "Reglas no cumplidas",
        "details": {
            "status": "FAIL",
            "issues": [
                {"message": "Missing Javadoc"}
            ]
        }
    }

    assert (
        pr_commenter.extract_reason(entry)
        == "Missing Javadoc"
    )


def test_fail_with_multiple_rule_issues():
    entry = create_entry("FAIL")

    entry["details"] = {
        "reason": "Reglas no cumplidas",
        "details": {
            "status": "FAIL",
            "issues": [
                {"message": "Missing Javadoc"},
                {"message": "Missing @param id"},
            ]
        }
    }

    assert (
        pr_commenter.extract_reason(entry)
        == "Missing Javadoc; Missing @param id"
    )


def test_fail_with_string_issues():
    entry = create_entry("FAIL")

    entry["details"] = {
        "reason": "Reglas no cumplidas",
        "details": {
            "issues": [
                "Missing Javadoc",
                "Missing @return"
            ]
        }
    }

    assert (
        pr_commenter.extract_reason(entry)
        == "Missing Javadoc; Missing @return"
    )


def test_fail_without_specific_issues():
    entry = create_entry("FAIL")

    entry["details"] = {
        "reason": "Reglas no cumplidas",
        "details": {
            "issues": []
        }
    }

    assert (
        pr_commenter.extract_reason(entry)
        == "Reglas no cumplidas"
    )


@pytest.mark.parametrize("result,expected", [
    ("CONSISTENT", "Consistente según IA"),
    ("INCONSISTENT", "Inconsistencia detectada"),
    ("UNCERTAIN", "La IA no pudo determinar la consistencia"),
])
def test_ai_result_fallback(result, expected):
    entry = create_entry()

    entry["details"] = {
        "details": {
            "result": result
        }
    }

    assert pr_commenter.extract_reason(entry) == expected


def test_rules_evaluation_fallback():
    entry = create_entry("FAIL")

    entry["details"] = {
        "rules_evaluation": {
            "issues": [
                {"message": "Missing description"}
            ]
        }
    }

    assert (
        pr_commenter.extract_reason(entry)
        == "Missing description"
    )


def test_missing_reason():
    entry = create_entry()
    entry["details"] = {}

    assert (
        pr_commenter.extract_reason(entry)
        == "El análisis no proporcionó un motivo explícito"
    )


# =========================================================
# PUBLICACION DEL COMENTARIO
# =========================================================


def test_post_comment_success(
    tmp_path, github_context, monkeypatch
):
    report = tmp_path / "output.json"

    report.write_text(
        json.dumps([create_entry()]),
        encoding="utf-8"
    )

    post = Mock(return_value=Mock(status_code=201))

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment(str(report))

    post.assert_called_once()

    args, kwargs = post.call_args

    assert args[0] == (
        f"{pr_commenter.GITHUB_API_URL}"
        "/repos/emaafe/test-autodoc-java/issues/45/comments"
    )

    assert kwargs["headers"]["Authorization"] == "Bearer test-token"
    assert "CustomerController" in kwargs["json"]["body"]
    assert "#L26-L29" in kwargs["json"]["body"]
    assert "Resultados de AutoDoc" in kwargs["json"]["body"]


def test_post_comment_without_context(monkeypatch):
    post = Mock()

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment()

    post.assert_not_called()


def test_post_comment_without_report(
    tmp_path, github_context, monkeypatch
):
    post = Mock()

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment(
        str(tmp_path / "missing.json")
    )

    post.assert_not_called()


def test_post_comment_http_error(
    tmp_path, github_context, monkeypatch, capsys
):
    report = tmp_path / "output.json"

    report.write_text(
        json.dumps([create_entry()]),
        encoding="utf-8"
    )

    post = Mock(return_value=Mock(
        status_code=403,
        text="Forbidden"
    ))

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment(str(report))

    assert "Failed to post comment:" in capsys.readouterr().out


def test_post_comment_enterprise_api(
    tmp_path, github_context, monkeypatch
):
    report = tmp_path / "output.json"

    report.write_text(
        json.dumps([create_entry()]),
        encoding="utf-8"
    )

    monkeypatch.setattr(
        pr_commenter,
        "GITHUB_API_URL",
        "https://github.empresa.com/api/v3"
    )

    post = Mock(return_value=Mock(status_code=201))

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment(str(report))

    assert post.call_args.args[0] == (
        "https://github.empresa.com/api/v3"
        "/repos/emaafe/test-autodoc-java/issues/45/comments"
    )


# =========================================================
# IDIOMA CONFIGURABLE
# =========================================================


def test_default_language():
    assert pr_commenter._get_language() == "ES"


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_consumer_language(tmp_path, language):
    path = tmp_path / ".github/autodoc/ai-policy.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        f"ai:\n  language: {language}\n",
        encoding="utf-8"
    )

    assert pr_commenter._get_language() == language


def test_invalid_policy_language_fallback(tmp_path):
    path = tmp_path / ".github/autodoc/ai-policy.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)

    path.write_text(
        "ai:\n  language: FR\n",
        encoding="utf-8"
    )

    assert pr_commenter._get_language() == "ES"


def test_policy_error_fallback(monkeypatch):
    monkeypatch.setattr(
        pr_commenter,
        "load_ai_policy",
        Mock(side_effect=ValueError("Invalid policy"))
    )

    assert pr_commenter._get_language() == "ES"


@pytest.mark.parametrize("language,title,message,footer", [
    (
        "ES",
        "Resultados de AutoDoc",
        "Todos los métodos evaluados superaron la validación.",
        "Generado por AutoDoc"
    ),
    (
        "EN",
        "AutoDoc Results",
        "All evaluated methods passed validation.",
        "Generated by AutoDoc"
    ),
])
def test_localized_success(language, title, message, footer):
    summary = pr_commenter.build_summary(
        [create_entry("PASS")],
        language
    )

    assert summary.startswith(f"## {title}\n\n")
    assert message in summary
    assert summary.endswith(f"_{footer}_")


@pytest.mark.parametrize("language,expected", [
    ("ES", "No se encontraron métodos Java evaluables."),
    ("EN", "No applicable Java methods found."),
])
def test_localized_empty_report(language, expected):
    assert expected in pr_commenter.build_summary([], language)


@pytest.mark.parametrize("language,expected", [
    ("ES", "FAIL (incumplimientos bloqueantes)"),
    ("EN", "FAIL (blocking issues)"),
])
def test_localized_fail(language, expected):
    summary = pr_commenter.build_summary(
        [create_entry("FAIL")],
        language
    )

    assert f"**{expected}:**" in summary


@pytest.mark.parametrize("language,labels", [
    ("ES", ["Archivo:", "Líneas:", "Descripción:", "Problema:"]),
    ("EN", ["File:", "Lines:", "Description:", "Issue:"]),
])
def test_localized_method_labels(language, labels):
    result = pr_commenter.format_method(
        create_entry(),
        language
    )

    for label in labels:
        assert label in result


@pytest.mark.parametrize("language,expected", [
    ("ES", "Línea: 26"),
    ("EN", "Line: 26"),
])
def test_localized_single_line(language, expected):
    entry = create_entry()
    entry["method"]["line_end"] = 26

    assert expected in pr_commenter.format_method(entry, language)


@pytest.mark.parametrize("result,expected", [
    ("CONSISTENT", "Consistent according to AI"),
    ("INCONSISTENT", "Inconsistency detected"),
    ("UNCERTAIN", "AI could not determine consistency"),
])
def test_english_ai_result_fallback(result, expected):
    entry = create_entry()
    entry["details"] = {
        "details": {
            "result": result
        }
    }

    assert pr_commenter.extract_reason(entry, "EN") == expected


def test_english_missing_reason():
    entry = create_entry()
    entry["details"] = {}

    assert (
        pr_commenter.extract_reason(entry, "EN")
        == "No explicit reason provided by analysis"
    )


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_language_preserves_original_content(language):
    entry = create_entry()

    result = pr_commenter.format_method(entry, language)

    assert entry["method"]["javadoc"]["description"] in result
    assert entry["details"]["reason"] in result
    assert entry["method"]["signature"] in result


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_language_preserves_source_link(github_context, language):
    result = pr_commenter.format_method(
        create_entry(),
        language
    )

    assert "/blob/abc123/" in result
    assert "#L26-L29" in result


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_language_preserves_statuses(language):
    summary = pr_commenter.build_summary(
        [
            create_entry("FAIL"),
            create_entry("NEEDS REVIEW")
        ],
        language
    )

    assert "**FAIL" in summary
    assert "**NEEDS REVIEW:**" in summary


@pytest.mark.parametrize("language,expected", [
    ("ES", "Resultados de AutoDoc"),
    ("EN", "AutoDoc Results"),
])
def test_post_comment_uses_consumer_language(
    tmp_path, github_context, monkeypatch, language, expected
):
    policy = tmp_path / ".github/autodoc/ai-policy.yaml"
    policy.parent.mkdir(parents=True, exist_ok=True)

    policy.write_text(
        f"ai:\n  language: {language}\n",
        encoding="utf-8"
    )

    report = tmp_path / "output.json"

    report.write_text(
        json.dumps([create_entry("PASS")]),
        encoding="utf-8"
    )

    post = Mock(return_value=Mock(status_code=201))

    monkeypatch.setattr(
        pr_commenter.requests,
        "post",
        post
    )

    pr_commenter.post_comment(str(report))

    post.assert_called_once()

    assert expected in post.call_args.kwargs["json"]["body"]
