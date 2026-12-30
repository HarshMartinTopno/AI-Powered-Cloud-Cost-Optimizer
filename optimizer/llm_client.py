"""Talks to any LLM service that has an OpenAI-style chat endpoint.

Groq, Hugging Face and Ollama all accept the same request, so switching
between them only needs a change in .env.
"""

import json
import time
from typing import Any, Callable

import requests

from .config import Config
from .errors import InvalidLLMResponse, LLMRequestError

BUSY_STATUS_CODES = {429, 500, 502, 503, 504}
MAX_BUSY_RETRIES = 3
DEFAULT_WAIT_SECONDS = 20
MAX_WAIT_SECONDS = 65


class LLMClient:
    def __init__(self, config: Config):
        self.config = config
        self.json_mode = True

    def generate_json(
        self, system: str, user: str, validate: Callable[[Any], None]
    ) -> Any:
        """Ask for JSON and return it only if `validate` accepts it.

        `validate` raises InvalidLLMResponse on a bad answer. The reason is then
        sent back to the model with stricter instructions, up to max_attempts.
        """
        prompt = user
        attempts = self.config.max_attempts
        for attempt in range(1, attempts + 1):
            try:
                data = parse_strict_json(self._chat(system, prompt))
                validate(data)
                return data
            except InvalidLLMResponse as error:
                reason = str(error)
                print(f"   Attempt {attempt}/{attempts} rejected: {reason}")
                prompt = (
                    f"{user}\n\nYOUR LAST ANSWER WAS REJECTED. Reason: {reason}\n"
                    "Fix exactly that. Reply with ONE valid JSON object and nothing "
                    "else: no markdown fences, no comments, no text around it."
                )
        raise InvalidLLMResponse(
            f"The LLM gave no valid answer in {attempts} attempts. Last problem: {reason}"
        )

    def _chat(self, system: str, user: str) -> str:
        """Send one request and return the text of the answer."""
        response = self._post(system, user)
        if response.status_code in (400, 422) and self.json_mode:
            # Some models refuse JSON mode. The prompt and our checks still apply.
            self.json_mode = False
            response = self._post(system, user)
        if not response.ok:
            raise LLMRequestError(_explain(response))

        try:
            choice = response.json()["choices"][0]
            content = choice["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as error:
            raise LLMRequestError(
                "The LLM service sent a reply in an unknown format. Check LLM_BASE_URL."
            ) from error
        if choice.get("finish_reason") == "length":
            raise InvalidLLMResponse("the answer was cut off; write shorter texts")
        if not content:
            raise InvalidLLMResponse("the answer was empty")
        return content

    def _post(self, system: str, user: str) -> requests.Response:
        """POST the request. Wait and try again while the service is busy."""
        body: dict[str, Any] = {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.3,
            "max_tokens": self.config.max_tokens,
        }
        if self.json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.config.reasoning_effort:
            body["reasoning_effort"] = self.config.reasoning_effort

        for retry in range(MAX_BUSY_RETRIES + 1):
            try:
                response = requests.post(
                    f"{self.config.base_url}/chat/completions",
                    headers={"Authorization": f"Bearer {self.config.api_key}"},
                    json=body,
                    timeout=self.config.timeout_seconds,
                )
            except requests.Timeout as error:
                raise LLMRequestError(
                    f"No answer in {self.config.timeout_seconds} seconds."
                ) from error
            except requests.RequestException as error:
                raise LLMRequestError(
                    f"Cannot reach {self.config.base_url}. Check your internet and "
                    f"LLM_BASE_URL. ({type(error).__name__})"
                ) from error
            if response.status_code not in BUSY_STATUS_CODES or retry == MAX_BUSY_RETRIES:
                break
            wait = _wait_seconds(response)
            print(f"   Service busy (HTTP {response.status_code}). Waiting {wait:.0f}s...")
            time.sleep(wait)
        return response


def parse_strict_json(text: str) -> Any:
    """Parse the whole text as JSON. Extra text or markdown fences are an error."""

    def reject_constant(name: str) -> None:
        raise ValueError(f"{name} is not valid JSON")

    try:
        # Python accepts NaN and Infinity by default. The JSON standard does not.
        return json.loads(text, parse_constant=reject_constant)
    except ValueError as error:
        raise InvalidLLMResponse(f"the answer is not pure JSON ({error})") from error


def _wait_seconds(response: requests.Response) -> float:
    try:
        wait = float(response.headers["Retry-After"])
    except (KeyError, ValueError):
        wait = DEFAULT_WAIT_SECONDS
    return min(max(wait, 1), MAX_WAIT_SECONDS)


def _explain(response: requests.Response) -> str:
    hints = {
        401: "The API key is wrong or expired. Check LLM_API_KEY.",
        402: "The account has no credits left.",
        403: "The API key has no permission for this model or service.",
        404: "Model or address not found. Check LLM_MODEL and LLM_BASE_URL.",
        413: "The request is too big for this plan. Lower LLM_MAX_TOKENS.",
        429: "Rate limit reached. Wait a minute, or a day if the daily limit is used up.",
    }
    hint = hints.get(response.status_code, "The service refused the request.")
    return f"{hint} (HTTP {response.status_code}: {response.text[:300]})"
