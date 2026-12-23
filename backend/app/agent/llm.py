"""The only file that talks to a language model. Gemini and Groq both speak the OpenAI chat
format, so a provider is just a URL, a key and a few extra settings."""

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Provider:
    url: str
    api_key: str
    extra: dict[str, Any]


PROVIDERS = {
    "gemini": Provider(
        "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
        settings.gemini_api_key,
        {"reasoning_effort": "minimal"},
    ),
    "groq": Provider(
        "https://api.groq.com/openai/v1/chat/completions",
        settings.groq_api_key,
        {"reasoning_effort": "none", "reasoning_format": "hidden"},
    ),
}


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[dict] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0


class LLMError(Exception):
    def __init__(self, message: str, quota_used_up: bool = False):
        super().__init__(message)
        self.quota_used_up = quota_used_up  # for today, so trying again now is pointless


def models() -> list[tuple[str, str]]:
    """(provider, model), best first."""
    return [tuple(entry.split(":", 1)) for entry in settings.llm_models.split(",")]


def for_other_model(messages: list[dict], provider: str) -> list[dict]:
    """Make tool calls written by one model readable for another. Gemini signs its own calls and
    refuses unsigned ones. This value is Google's documented way to pass a call from elsewhere."""
    signature = {"google": {"thought_signature": "skip_thought_signature_validator"}}
    extra = {"extra_content": signature} if provider == "gemini" else {}
    return [
        message
        | {
            "tool_calls": [
                {key: call[key] for key in ("id", "type", "function")} | extra
                for call in message["tool_calls"]
            ]
        }
        if "tool_calls" in message
        else message
        for message in messages
    ]


async def chat(
    provider_name: str,
    model: str,
    messages: list[dict],
    tools: list[dict],
    on_text: Callable[[str], None],
) -> Reply:
    """One streamed model call. on_text gets each piece of text as it arrives."""
    provider = PROVIDERS[provider_name]
    body = {
        "model": model,
        "messages": messages,
        "stream": True,
        "stream_options": {"include_usage": True},
        "temperature": 0,
        **provider.extra,
    }
    if tools:
        body["tools"] = tools
    reply = Reply()
    try:
        async with (
            httpx.AsyncClient(timeout=settings.llm_silence_seconds) as http,
            http.stream(
                "POST",
                provider.url,
                json=body,
                headers={"Authorization": f"Bearer {provider.api_key}"},
            ) as response,
        ):
            if response.status_code != 200:
                detail = (await response.aread()).decode()
                raise LLMError(
                    f"{model} {response.status_code}: {detail[:300]}",
                    quota_used_up=response.status_code == 429 and "per day" in detail,
                )
            async for line in response.aiter_lines():
                if line.startswith("data: ") and line != "data: [DONE]":
                    _add_chunk(reply, json.loads(line.removeprefix("data: ")), on_text)
    except (httpx.HTTPError, json.JSONDecodeError) as error:
        raise LLMError(f"{model}: {type(error).__name__}") from error
    if not reply.text and not reply.tool_calls:
        raise LLMError(f"{model}: empty reply")
    return reply


def _add_chunk(reply: Reply, chunk: dict, on_text: Callable[[str], None]) -> None:
    if usage := chunk.get("usage"):
        # Running totals, so the last one wins. Thinking is billed as output but Gemini leaves
        # it out of completion_tokens, so output is everything that is not input.
        reply.input_tokens = usage["prompt_tokens"]
        reply.output_tokens = usage["total_tokens"] - usage["prompt_tokens"]
    for choice in chunk.get("choices", []):
        delta = choice["delta"]
        if text := delta.get("content"):
            reply.text += text
            on_text(text)
        for part in delta.get("tool_calls") or []:
            _add_tool_call_part(reply.tool_calls, part)


def _add_tool_call_part(calls: list[dict], part: dict) -> None:
    """A new id starts a new call. Parts without one continue the arguments of their call."""
    index = part.get("index", len(calls))
    if part.get("id") or index >= len(calls):
        call = {key: value for key, value in part.items() if key != "index"}
        call["type"] = "function"
        call["function"] = {
            "name": part["function"]["name"],
            "arguments": part["function"].get("arguments") or "",
        }
        calls.append(call)
    else:
        calls[index]["function"]["arguments"] += part["function"].get("arguments") or ""
