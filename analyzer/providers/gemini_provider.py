
from __future__ import annotations

from typing import Any

import google.generativeai as genai

from analyzer.utils import getenv_required


def generate_response(prompt: str, config: dict[str, Any]) -> dict[str, str]:
    api_key = getenv_required("GEMINI_API_KEY")

    genai.configure(api_key=api_key)

    model = genai.GenerativeModel(config["model"])

    response = model.generate_content(
        prompt,
        generation_config={
            "temperature": config["temperature"],
            "max_output_tokens": config["max_output_tokens"],
        },
        request_options={
            "timeout": config["timeout"],
            "retry": None,
        }
    )

    finish_reason = ""

    if response.candidates:
        reason = response.candidates[0].finish_reason
        finish_reason = getattr(reason, "name", str(reason))

    try:
        text = response.text.strip()
    except (ValueError, AttributeError):
        text = ""

    return {
        "text": text,
        "finish_reason": finish_reason,
    }
