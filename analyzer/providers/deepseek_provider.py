
from __future__ import annotations

from typing import Any

import requests

from analyzer.utils import getenv_required


_API_URL = "https://api.deepseek.com/chat/completions"


def generate_response(prompt: str, config: dict[str, Any]) -> dict[str, str]:
    api_key = getenv_required("DEEPSEEK_API_KEY")

    response = requests.post(
        _API_URL,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": config["model"],
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": config["temperature"],
            "max_tokens": config["max_output_tokens"],
            "thinking": {
                "type": "enabled" if config["thinking"] else "disabled"
            },
            "stream": False,
        },
        timeout=config["timeout"],
        allow_redirects=False
    )

    response.raise_for_status()

    if response.status_code != 200:
        raise RuntimeError(f"Unexpected DeepSeek HTTP status: {response.status_code}")

    data = response.json()

    if not isinstance(data, dict):
        raise ValueError("Invalid DeepSeek response structure")

    choices = data.get("choices") or []

    if not choices:
        return {"text": "", "finish_reason": ""}

    choice = choices[0]
    message = choice.get("message") or {}

    text = message.get("content")
    finish_reason = choice.get("finish_reason")

    return {
        "text": text.strip() if isinstance(text, str) else "",
        "finish_reason": finish_reason if isinstance(finish_reason, str) else "",
    }
