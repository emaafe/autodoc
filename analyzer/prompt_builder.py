from __future__ import annotations

from typing import Any


_LANGUAGES = {
    "ES": "Spanish",
    "EN": "English",
}


def build_prompt(method: dict[str, Any], language: str = "ES") -> str:
    if language not in _LANGUAGES:
        raise ValueError(f"Unsupported AI language: {language}")

    jd = method["javadoc"]

    description = jd["description"] or "No description"
    params = _format_params(jd["params"])
    return_text = jd["return"] or "None"
    throws = "\n".join(jd.get("throws", []))
    throws_section = f"\n\nTHROWS:\n{throws}" if throws else ""
    code = method["method_body"]

    return f"""
Evaluate consistency between Javadoc and Java method implementation.

Return ONLY one of the following formats:

CONSISTENT
INCONSISTENT: <short explanation>
UNCERTAIN: <short explanation>

No extra text. Explain briefly in {_LANGUAGES[language]} only when required.
Evaluate only the provided documentation. Do not penalize missing tags.
If the available code is insufficient to verify a documented claim,
return UNCERTAIN rather than assuming an inconsistency.

---

JAVADOC:
{description}

PARAMS:
{params}

RETURN:
{return_text}{throws_section}

---

CODE:
{code}
""".strip()


def _format_params(params: list[dict[str, Any]]) -> str:
    if not params:
        return "None"

    return "\n".join(
        f"{p['name']}: {p['description']}" for p in params
    )