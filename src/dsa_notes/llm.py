"""OpenAI-compatible chat completion client with model fallbacks."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Callable

USER_AGENT = "dsa-notes/0.1"
RETRYABLE_STATUS = {408, 425, 429, 500, 502, 503, 504}


class LLMError(Exception):
    """Raised when the model API call fails."""

    def __init__(self, message: str, status_code: int | None = None, retryable: bool = False):
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class LLMClient:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        timeout: int = 120,
        fallback_models: list[str] | None = None,
        on_event: Callable[[str], None] | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout
        self.fallback_models = [m for m in (fallback_models or []) if m and m != model]
        self.on_event = on_event
        self.last_model = model

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _emit(self, message: str) -> None:
        if self.on_event is None:
            return
        try:
            self.on_event(message)
        except Exception:
            pass

    def chat(self, messages: list[dict], temperature: float = 0.3) -> str:
        if not self.api_key:
            raise LLMError(
                "API key is missing. Put your key on one line in ~/.config/dsa-notes/api_key."
            )
        models = [self.model] + self.fallback_models
        last_error: LLMError | None = None
        for index, model in enumerate(models):
            try:
                content = self._chat_once(model, messages, temperature)
            except LLMError as exc:
                last_error = exc
                has_next = index + 1 < len(models)
                if exc.retryable and has_next:
                    reason = (
                        f"HTTP {exc.status_code}"
                        if exc.status_code
                        else str(exc).split("\n")[0][:100]
                    )
                    self._emit(
                        f"Model {model} failed ({reason}). Trying fallback: {models[index + 1]}"
                    )
                    continue
                raise
            if index > 0:
                self._emit(f"Used fallback model: {model}")
            self.last_model = model
            return content
        assert last_error is not None
        raise last_error

    def _chat_once(self, model: str, messages: list[dict], temperature: float) -> str:
        payload = json.dumps(
            {
                "model": model,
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
            raise LLMError(
                f"Model API returned HTTP {exc.code}. {detail}".strip(),
                status_code=exc.code,
                retryable=exc.code in RETRYABLE_STATUS,
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMError(
                f"Network error talking to the model API: {exc.reason}", retryable=True
            ) from exc
        except TimeoutError as exc:
            raise LLMError("Model API request timed out", retryable=True) from exc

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
