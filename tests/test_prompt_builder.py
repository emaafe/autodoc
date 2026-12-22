
import pytest

from analyzer.prompt_builder import build_prompt
from analyzer.java_extractor import extract_methods_from_source
from analyzer.normalizer import normalize_methods


def create_method():
    return {
        "method_body": "public int doubleValue(int a) { return a * 2; }",
        "javadoc": {
            "description": "Retorna el doble del valor recibido.",
            "params": [
                {"name": "a", "description": "valor de entrada"}
            ],
            "return": "el doble del valor ingresado",
            "throws": [],
        }
    }


def test_prompt_contains_description():
    prompt = build_prompt(create_method())

    assert "Retorna el doble del valor recibido." in prompt


def test_prompt_contains_parameters():
    prompt = build_prompt(create_method())

    assert "a: valor de entrada" in prompt


def test_prompt_contains_return():
    prompt = build_prompt(create_method())

    assert "el doble del valor ingresado" in prompt


def test_prompt_contains_code():
    prompt = build_prompt(create_method())

    assert "public int doubleValue(int a) { return a * 2; }" in prompt


def test_prompt_contains_throws():
    method = create_method()

    method["javadoc"]["throws"] = [
        "IllegalArgumentException si el valor es inválido"
    ]

    prompt = build_prompt(method)

    assert "THROWS:" in prompt
    assert "IllegalArgumentException si el valor es inválido" in prompt


def test_prompt_contains_multiple_exceptions():
    method = create_method()

    method["javadoc"]["throws"] = [
        "IllegalArgumentException si el valor es inválido",
        "IllegalStateException si el estado es incorrecto",
    ]

    prompt = build_prompt(method)

    assert "THROWS:" in prompt
    assert "IllegalArgumentException si el valor es inválido" in prompt
    assert "IllegalStateException si el estado es incorrecto" in prompt


def test_prompt_without_exceptions():
    prompt = build_prompt(create_method())

    assert "THROWS:" not in prompt


def test_prompt_without_throws_key():
    method = create_method()
    method["javadoc"].pop("throws")

    prompt = build_prompt(method)

    assert "THROWS:" not in prompt


def test_prompt_without_parameters():
    method = create_method()
    method["javadoc"]["params"] = []

    prompt = build_prompt(method)

    assert "PARAMS:\nNone" in prompt


def test_prompt_without_return():
    method = create_method()
    method["javadoc"]["return"] = ""

    prompt = build_prompt(method)

    assert "RETURN:\nNone" in prompt


def test_prompt_without_description():
    method = create_method()
    method["javadoc"]["description"] = ""

    prompt = build_prompt(method)

    assert "JAVADOC:\nNo description" in prompt


def test_prompt_response_formats():
    prompt = build_prompt(create_method())

    assert "CONSISTENT" in prompt
    assert "INCONSISTENT: <short explanation>" in prompt
    assert "UNCERTAIN: <short explanation>" in prompt


def test_prompt_excludes_other_tags():
    method = create_method()

    method["javadoc"].update({
        "author": "TEST_AUTHOR",
        "since": "TEST_VERSION",
        "ticket": "TEST_TICKET",
        "purpose": "TEST_PURPOSE",
        "inputs": "TEST_INPUTS",
        "outputs": "TEST_OUTPUTS",
        "example": "TEST_EXAMPLE",
        "uses": ["TEST_USES"],
        "precondition": "TEST_PRECONDITION",
        "postcondition": "TEST_POSTCONDITION",
        "sideEffects": "TEST_SIDE_EFFECTS",
        "businessRule": "TEST_BUSINESS_RULE",
        "requirements": "TEST_REQUIREMENTS",
        "notes": "TEST_NOTES",
        "deprecated": "TEST_DEPRECATED",
    })

    prompt = build_prompt(method)

    for value in method["javadoc"].values():
        if isinstance(value, str) and value.startswith("TEST_"):
            assert value not in prompt

    assert "TEST_USES" not in prompt


def test_throws_is_optional():
    prompt = build_prompt(create_method())

    assert "Evaluate only the provided documentation." in prompt
    assert "Do not penalize missing tags." in prompt
    assert "THROWS:" not in prompt


def test_uncertainty_instruction():
    prompt = build_prompt(create_method())

    assert "return UNCERTAIN rather than assuming an inconsistency." in prompt


def test_throws_extraction_normalization_and_prompt():
    source = """
public class TestService {

    /**
     * Divide dos números.
     *
     * @param a dividendo
     * @param b divisor
     * @return resultado de la división
     * @throws IllegalArgumentException si el divisor es cero
     */
    public double divide(int a, int b) {
        if (b == 0) {
            throw new IllegalArgumentException("Divisor inválido");
        }

        return (double) a / b;
    }
}
"""

    extracted = extract_methods_from_source(source)
    normalized = normalize_methods(extracted)

    assert len(normalized) == 1

    method = normalized[0]

    assert method["javadoc"]["throws"] == [
        "IllegalArgumentException si el divisor es cero"
    ]

    prompt = build_prompt(method)

    assert "THROWS:\nIllegalArgumentException si el divisor es cero" in prompt


def test_method_with_undocumented_exception():
    source = """
public class TestService {

    /**
     * Valida un número.
     *
     * @param value número recibido
     */
    public void validate(int value) {
        if (value < 0) {
            throw new IllegalArgumentException("Valor inválido");
        }
    }
}
"""

    extracted = extract_methods_from_source(source)
    normalized = normalize_methods(extracted)

    assert len(normalized) == 1

    method = normalized[0]
    prompt = build_prompt(method)

    assert "THROWS:" not in prompt
    assert "throw new IllegalArgumentException" in prompt
    assert "Do not penalize missing tags." in prompt


# =========================================================
# IDIOMA CONFIGURABLE
# =========================================================


def test_default_language():
    prompt = build_prompt(create_method())

    assert "Explain briefly in Spanish only when required." in prompt


@pytest.mark.parametrize("language,expected", [
    ("ES", "Spanish"),
    ("EN", "English"),
])
def test_supported_languages(language, expected):
    prompt = build_prompt(create_method(), language=language)

    assert f"Explain briefly in {expected} only when required." in prompt


@pytest.mark.parametrize("language", [
    "FR",
    "PT",
    "es",
    "en",
    "",
    None,
])
def test_invalid_language(language):
    with pytest.raises(ValueError, match="Unsupported AI language"):
        build_prompt(create_method(), language=language)


@pytest.mark.parametrize("language", ["ES", "EN"])
def test_language_preserves_response_formats(language):
    prompt = build_prompt(create_method(), language=language)

    assert "CONSISTENT" in prompt
    assert "INCONSISTENT: <short explanation>" in prompt
    assert "UNCERTAIN: <short explanation>" in prompt


def test_language_does_not_modify_documentation():
    method = create_method()

    spanish = build_prompt(method, language="ES")
    english = build_prompt(method, language="EN")

    assert spanish.replace(
        "Explain briefly in Spanish",
        "Explain briefly in English"
    ) == english


def test_language_does_not_add_extra_sections():
    method = create_method()

    spanish = build_prompt(method, language="ES")
    english = build_prompt(method, language="EN")

    assert len(spanish.splitlines()) == len(english.splitlines())
