
from unittest.mock import Mock

import pytest
import requests

from google.api_core import exceptions as google_exceptions

from analyzer import ai_evaluator
from analyzer.decision_engine import decide


@pytest.fixture
def environment(monkeypatch):
    config = {
        "provider": "deepseek",
        "language": "ES",
        "model": "deepseek-flash",
        "temperature": 0,
        "max_output_tokens": 2048,
        "timeout": 60,
        "max_retries": 2,
        "retry_delay": 2,
        "thinking": False,
    }

    response = {
        "text": "CONSISTENT",
        "finish_reason": "stop",
    }

    deepseek = Mock(return_value=response)
    gemini = Mock(return_value=response)
    sleep = Mock()
    prompt = Mock(return_value="Test prompt")

    monkeypatch.setattr(ai_evaluator, "_get_config", lambda: config)
    monkeypatch.setattr(ai_evaluator, "_provider_unavailable_reason", None)
    monkeypatch.setattr(ai_evaluator, "build_prompt", prompt)
    monkeypatch.setattr(ai_evaluator.deepseek_provider, "generate_response", deepseek)
    monkeypatch.setattr(ai_evaluator.gemini_provider, "generate_response", gemini)
    monkeypatch.setattr(ai_evaluator.time, "sleep", sleep)

    return {
        "config": config,
        "response": response,
        "deepseek": deepseek,
        "gemini": gemini,
        "sleep": sleep,
        "prompt": prompt,
    }


def http_error(status, retry_after=None):
    response = requests.Response()
    response.status_code = status

    if retry_after is not None:
        response.headers["Retry-After"] = str(retry_after)

    return requests.HTTPError(f"HTTP {status}", response=response)


@pytest.mark.parametrize("provider", ["gemini", "deepseek"])
def test_provider_selection(environment, provider):
    environment["config"]["provider"] = provider

    result = ai_evaluator.evaluate_with_ai({})

    assert result == {
        "result": "CONSISTENT",
        "explanation": "",
    }

    environment[provider].assert_called_once()

    other = "gemini" if provider == "deepseek" else "deepseek"
    environment[other].assert_not_called()


@pytest.mark.parametrize("text,expected,explanation", [
    ("CONSISTENT", "CONSISTENT", ""),
    ("INCONSISTENT: Incorrect return.", "INCONSISTENT", "Incorrect return."),
    ("UNCERTAIN: Insufficient information.", "UNCERTAIN", "Insufficient information."),
])
def test_semantic_results(environment, text, expected, explanation):
    environment["response"]["text"] = text

    assert ai_evaluator.evaluate_with_ai({}) == {
        "result": expected,
        "explanation": explanation,
    }

    environment["sleep"].assert_not_called()


@pytest.mark.parametrize("text", [
    "",
    "UNKNOWN",
    "CONSISTENT_BUT_NOT_SURE",
    "CONSISTENT: Additional text",
    "INCONSISTENT",
    "UNCERTAIN:",
])
def test_invalid_response(environment, text):
    environment["response"]["text"] = text

    result = ai_evaluator.evaluate_with_ai({})

    assert result["result"] == "UNCERTAIN"
    assert set(result) == {"result", "explanation"}


@pytest.mark.parametrize("reason", [
    "length", "MAX_TOKENS", "SAFETY", "content_filter", ""
])
def test_incomplete_response(environment, reason):
    environment["response"]["finish_reason"] = reason

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    environment["sleep"].assert_not_called()


def test_retry_success(environment):
    environment["deepseek"].side_effect = [
        requests.Timeout("Test timeout"),
        environment["response"],
    ]

    assert ai_evaluator.evaluate_with_ai({})["result"] == "CONSISTENT"

    assert environment["deepseek"].call_count == 2
    environment["sleep"].assert_called_once_with(2)


def test_exhausted_retries(environment):
    environment["deepseek"].side_effect = requests.Timeout("Test timeout")

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    assert environment["deepseek"].call_count == 3

    assert [
        call.args[0]
        for call in environment["sleep"].call_args_list
    ] == [2, 4]


def test_retries_disabled(environment):
    environment["config"]["max_retries"] = 0
    environment["deepseek"].side_effect = requests.Timeout("Test timeout")

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    assert environment["deepseek"].call_count == 1
    environment["sleep"].assert_not_called()


@pytest.mark.parametrize("status", [408, 429, 500, 502, 503, 504])
def test_retryable_http_errors(environment, status):
    environment["deepseek"].side_effect = [
        http_error(status),
        environment["response"],
    ]

    assert ai_evaluator.evaluate_with_ai({})["result"] == "CONSISTENT"

    assert environment["deepseek"].call_count == 2


@pytest.mark.parametrize("status", [401, 402, 403, 404])
def test_fatal_errors(environment, status):
    environment["deepseek"].side_effect = http_error(status)

    first = ai_evaluator.evaluate_with_ai({})
    second = ai_evaluator.evaluate_with_ai({})

    assert first["result"] == "UNCERTAIN"
    assert second == first

    assert environment["deepseek"].call_count == 1

    environment["gemini"].assert_not_called()
    environment["sleep"].assert_not_called()


@pytest.mark.parametrize("status", [400, 422])
def test_invalid_request(environment, status):
    environment["deepseek"].side_effect = [
        http_error(status),
        environment["response"],
    ]

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"
    assert ai_evaluator.evaluate_with_ai({})["result"] == "CONSISTENT"

    environment["sleep"].assert_not_called()


def test_retry_after(environment):
    environment["deepseek"].side_effect = [
        http_error(429, retry_after=10),
        environment["response"],
    ]

    assert ai_evaluator.evaluate_with_ai({})["result"] == "CONSISTENT"

    environment["sleep"].assert_called_once_with(10)


def test_excessive_retry_after(environment):
    environment["deepseek"].side_effect = http_error(429, retry_after=120)

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    assert environment["deepseek"].call_count == 1
    environment["sleep"].assert_not_called()


def test_gemini_daily_quota(environment):
    environment["config"]["provider"] = "gemini"

    environment["gemini"].side_effect = google_exceptions.ResourceExhausted(
        "GenerateRequestsPerDay quota exceeded"
    )

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"
    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    assert environment["gemini"].call_count == 1


def test_gemini_rate_limit(environment):
    environment["config"]["provider"] = "gemini"

    environment["gemini"].side_effect = [
        google_exceptions.ResourceExhausted("Requests per minute exceeded"),
        environment["response"],
    ]

    assert ai_evaluator.evaluate_with_ai({})["result"] == "CONSISTENT"

    assert environment["gemini"].call_count == 2


def test_missing_api_key(environment):
    environment["deepseek"].side_effect = RuntimeError(
        "Missing required environment variable: DEEPSEEK_API_KEY"
    )

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"
    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    assert environment["deepseek"].call_count == 1


def test_configuration_error(environment, monkeypatch):
    def invalid_config():
        raise ValueError("Invalid configuration")

    monkeypatch.setattr(ai_evaluator, "_get_config", invalid_config)

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    environment["deepseek"].assert_not_called()
    environment["gemini"].assert_not_called()


def test_prompt_error(environment, monkeypatch):
    def invalid_prompt(method, language="ES"):
        raise ValueError("Invalid method")

    monkeypatch.setattr(ai_evaluator, "build_prompt", invalid_prompt)

    assert ai_evaluator.evaluate_with_ai({})["result"] == "UNCERTAIN"

    environment["deepseek"].assert_not_called()


def test_no_secret_exposure(environment):
    environment["deepseek"].side_effect = RuntimeError("secret-test-key")

    result = ai_evaluator.evaluate_with_ai({})

    assert "secret-test-key" not in str(result)


@pytest.mark.parametrize("text,expected", [
    ("CONSISTENT", "PASS"),
    ("INCONSISTENT: Incorrect documentation.", "NEEDS REVIEW"),
    ("UNCERTAIN: Insufficient information.", "NEEDS REVIEW"),
])
def test_decision_engine_compatibility(environment, text, expected):
    environment["response"]["text"] = text

    ai_result = ai_evaluator.evaluate_with_ai({})

    rules_result = {
        "status": "PASS",
        "issues": [],
        "exempted": False,
    }

    final = decide(rules_result, ai_result)

    assert final["final_status"] == expected
    assert set(ai_result) == {"result", "explanation"}


# =========================================================
# IDIOMA CONFIGURABLE
# =========================================================


@pytest.mark.parametrize("provider", ["gemini", "deepseek"])
@pytest.mark.parametrize("language", ["ES", "EN"])
def test_language_sent_to_prompt(environment, provider, language):
    environment["config"]["provider"] = provider
    environment["config"]["language"] = language

    method = {"method_name": "execute"}

    result = ai_evaluator.evaluate_with_ai(method)

    assert result["result"] == "CONSISTENT"

    environment["prompt"].assert_called_once_with(
        method,
        language=language
    )

    environment[provider].assert_called_once()


@pytest.mark.parametrize("language,text,expected", [
    (
        "ES",
        "INCONSISTENT: El valor retornado es incorrecto.",
        "El valor retornado es incorrecto."
    ),
    (
        "EN",
        "INCONSISTENT: Incorrect return value.",
        "Incorrect return value."
    ),
    (
        "ES",
        "UNCERTAIN: Información insuficiente.",
        "Información insuficiente."
    ),
    (
        "EN",
        "UNCERTAIN: Insufficient information.",
        "Insufficient information."
    ),
])
def test_explanation_language(environment, language, text, expected):
    environment["config"]["language"] = language
    environment["response"]["text"] = text

    result = ai_evaluator.evaluate_with_ai({})

    assert result["explanation"] == expected

    environment["deepseek"].assert_called_once()


def test_retry_preserves_prompt_language(environment):
    environment["config"]["language"] = "EN"

    environment["deepseek"].side_effect = [
        requests.Timeout("Test timeout"),
        environment["response"],
    ]

    result = ai_evaluator.evaluate_with_ai({})

    assert result["result"] == "CONSISTENT"

    environment["prompt"].assert_called_once_with(
        {},
        language="EN"
    )

    assert environment["deepseek"].call_count == 2
