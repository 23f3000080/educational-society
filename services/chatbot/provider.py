import json
import os
from urllib import error as url_error
from urllib import request as url_request


class ChatbotProviderError(Exception):
    def __init__(self, status):
        super().__init__(status)
        self.status = status


def _provider_config():
    api_key = os.getenv("MISTRAL_API_KEY") or os.getenv("LLM_API_KEY")
    base_url = (
        os.getenv("MISTRAL_BASE_URL")
        or os.getenv("LLM_BASE_URL")
        or "https://api.mistral.ai/v1"
    ).rstrip("/")
    model = os.getenv("MISTRAL_MODEL") or os.getenv("LLM_MODEL") or "mistral-small-latest"
    try:
        timeout = max(1, int(os.getenv("CHATBOT_REQUEST_TIMEOUT", "30")))
    except (TypeError, ValueError):
        timeout = 30
    try:
        response_tokens = max(1, int(os.getenv("CHATBOT_MAX_RESPONSE_TOKENS", "1000")))
    except (TypeError, ValueError):
        response_tokens = 1000
    return api_key, base_url, model, timeout, response_tokens


def call_mistral_compatible(messages):
    api_key, base_url, model, timeout, response_tokens = _provider_config()
    if not api_key:
        return None, "missing_api_key", None, None

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": response_tokens,
    }
    req = url_request.Request(
        url=f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with url_request.urlopen(req, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8"))
        answer = (
            ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        ).strip()
        if not answer:
            return None, "empty_response", model, None
        usage = data.get("usage") or {}
        token_usage = {
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }
        return answer, None, model, token_usage
    except url_error.HTTPError as exc:
        return None, f"http_{exc.code}", model, None
    except (url_error.URLError, TimeoutError, OSError, ValueError):
        return None, "request_failed", model, None


def stream_mistral_compatible(messages):
    api_key, base_url, model, timeout, response_tokens = _provider_config()
    if not api_key:
        raise ChatbotProviderError("missing_api_key")

    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.2,
        "max_tokens": response_tokens,
        "stream": True,
    }
    req = url_request.Request(
        url=f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with url_request.urlopen(req, timeout=timeout) as response:
            for raw_line in response:
                line = raw_line.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                choices = chunk.get("choices") or []
                if not choices:
                    continue
                delta = (choices[0].get("delta") or {}).get("content")
                if isinstance(delta, str) and delta:
                    yield delta
    except url_error.HTTPError as exc:
        raise ChatbotProviderError(f"http_{exc.code}") from None
    except (url_error.URLError, TimeoutError, OSError):
        raise ChatbotProviderError("request_failed") from None
