from __future__ import annotations

import re
import time

from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from functools import lru_cache
from typing import Any

import requests

from google.api_core import exceptions as google_exceptions

from analyzer.ai_policy_loader import load_ai_policy, get_ai_config
from analyzer.prompt_builder import build_prompt
from analyzer.providers import gemini_provider, deepseek_provider


_PROVIDERS = {
    "gemini": gemini_provider,
    "deepseek": deepseek_provider,
}

_provider_unavailable_reason: str | None = None


@lru_cache(maxsize=1)
def _get_config() -> dict[str, Any]:
    return get_ai_config(load_ai_policy())


def evaluate_with_ai(method: dict[str, Any]) -> dict[str, str]:
    global _provider_unavailable_reason

    try:
        config = _get_config()
    except Exception:
        return _uncertain("Configuración de IA inválida.")

    if _provider_unavailable_reason:
        return _uncertain(_provider_unavailable_reason)

    try:
        prompt = build_prompt(method, language=config["language"])
    except Exception:
        return _uncertain("No se pudo construir el prompt.")

    provider = _PROVIDERS[config["provider"]]
    max_attempts = config["max_retries"] + 1

    for attempt in range(max_attempts):
        try:
            response = provider.generate_response(prompt, config)

            finish_reason = response["finish_reason"].upper()

            if finish_reason in ("LENGTH", "MAX_TOKENS"):
                return _uncertain("La respuesta de IA fue truncada.")

            if finish_reason != "STOP":
                return _uncertain("La IA no completó normalmente la respuesta.")

            return _parse_response(response["text"])

        except Exception as error:
            message, retryable, fatal = _classify_error(error)

            if fatal:
                _provider_unavailable_reason = message

            if retryable and attempt < max_attempts - 1:
                delay = _retry_delay(error, config, attempt)

                if delay is not None:
                    time.sleep(delay)
                    continue

            return _uncertain(message)

    return _uncertain("No se pudo completar la evaluación de IA.")


# -------------------------
# Parseo de respuesta
# -------------------------

def _parse_response(text: str) -> dict[str, str]:
    text = text.strip()

    if text == "CONSISTENT":
        return {"result": "CONSISTENT", "explanation": ""}

    match = re.fullmatch(
        r"(INCONSISTENT|UNCERTAIN):\s*(.+)",
        text,
        flags=re.DOTALL
    )

    if match and match.group(2).strip():
        return {
            "result": match.group(1),
            "explanation": match.group(2).strip()
        }

    return _uncertain("Respuesta inesperada de la IA.")


def _uncertain(explanation: str) -> dict[str, str]:
    return {
        "result": "UNCERTAIN",
        "explanation": explanation
    }


# -------------------------
# Tratamiento de errores
# -------------------------

def _classify_error(error: Exception) -> tuple[str, bool, bool]:
    # Retorna: mensaje, reintentar, interrumpir proveedor

    if isinstance(error, requests.HTTPError):
        status = error.response.status_code if error.response is not None else None

        if status == 402:
            return "Saldo insuficiente en DeepSeek.", False, True

        if status in (401, 403):
            return "Error de autenticación en DeepSeek.", False, True

        if status == 404:
            return "Modelo o recurso de DeepSeek no disponible.", False, True

        if status == 429:
            return "Límite de solicitudes de DeepSeek alcanzado.", True, False

        if status in (408, 500, 502, 503, 504):
            return f"Error temporal de DeepSeek (HTTP {status}).", True, False

        return f"Error de DeepSeek (HTTP {status}).", False, False

    if isinstance(error, google_exceptions.ResourceExhausted):
        message = str(error).lower()

        if any(marker in message for marker in (
            "perday", "per_day", "per day", "daily quota",
            "requests/day", "tokens/day"
        )):
            return "Cuota diaria de Gemini agotada.", False, True

        return "Límite de solicitudes de Gemini alcanzado.", True, False

    if isinstance(error, (
        google_exceptions.Unauthenticated,
        google_exceptions.PermissionDenied,
    )):
        return "Error de autenticación en Gemini.", False, True

    if isinstance(error, google_exceptions.NotFound):
        return "Modelo o recurso de Gemini no disponible.", False, True

    if isinstance(error, (
        requests.Timeout,
        requests.ConnectionError,
        google_exceptions.DeadlineExceeded,
        google_exceptions.InternalServerError,
        google_exceptions.ServiceUnavailable,
        google_exceptions.BadGateway,
        google_exceptions.GatewayTimeout,
    )):
        return "Error temporal de comunicación con la IA.", True, False

    if isinstance(error, RuntimeError) and str(error).startswith(
        "Missing required environment variable:"
    ):
        return "API Key del proveedor no configurada.", False, True

    return "Error al consultar IA.", False, False


# -------------------------
# Reintentos
# -------------------------

def _retry_delay(error: Exception, config: dict[str, Any], attempt: int) -> float | None:
    delay = min(config["retry_delay"] * (2 ** attempt), config["timeout"])

    if isinstance(error, requests.HTTPError) and error.response is not None:
        retry_after = error.response.headers.get("Retry-After")

        if retry_after:
            try:
                wait = float(int(retry_after))
            except ValueError:
                try:
                    date = parsedate_to_datetime(retry_after)

                    if date.tzinfo is None:
                        date = date.replace(tzinfo=timezone.utc)

                    wait = (date - datetime.now(timezone.utc)).total_seconds()
                except (ValueError, TypeError, OverflowError):
                    wait = 0

            if wait > config["timeout"]:
                return None

            delay = max(delay, wait)

    return delay