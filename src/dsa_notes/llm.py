"""OpenAI-compatible chat completion client."""

from __future__ import annotations

import json
import urllib.error
import urllib.request


USER_AGENT = "dsa-notes/0.1"


class LLMError(Exception):
    """Raised when the model API call fails."""


class LLMClient:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 120):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def chat(self, messages: list[dict], temperature: float = 0.3) -> str:
        if not self.api_key:
            raise LLMError(
                "API key is missing. Put your key on one line in ~/.config/dsa-notes/api_key."
            )
        payload = json.dumps(
            {
                "model": self.model,
                "messages": messages,
                "temperature": temperature,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=payload,
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except OSError:
                pass
            raise LLMError(f"Model API returned HTTP {exc.code}. {detail}".strip()) from exc
        except urllib.error.URLError as exc:
            raise LLMError(f"Network error talking to the model API: {exc.reason}") from exc
        except TimeoutError as exc:
            raise LLMError("Model API request timed out") from exc

        try:
            data = json.loads(body)
            content = data["choices"][0]["message"]["content"]
        except (json.JSONDecodeError, KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected model API response: {body[:200]}") from exc
        if isinstance(content, list):
            content = "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        return str(content or "")
