"""Talks to a model on OpenRouter (an OpenAI-style chat API) and turns its answer into an AIStep."""

import json
import logging
from collections.abc import Sequence
from typing import Any

import httpx

from gotchu.core.models import (
    AIStep,
    AssistantMessage,
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    Turn,
    UserMessage,
)
from gotchu.core.ports import AIUnavailable

TOOL_NAME = "search_products"

log = logging.getLogger(__name__)


def _tool(retailer: RetailerConfig) -> dict[str, Any]:
    category: dict[str, Any] = {"type": "string", "description": "Product category"}
    if retailer.categories:
        category["enum"] = list(retailer.categories)
    price = {"type": "number", "description": f"Price in {retailer.currency}"}
    properties = {
        "text": {"type": "string", "description": "Keywords to look for"},
        "category": category,
        "min_price": price,
        "max_price": price,
    }
    return {
        "type": "function",
        "function": {
            "name": TOOL_NAME,
            "description": "Search the store's products.",
            "parameters": {"type": "object", "properties": properties},
        },
    }


def _arguments(request: SearchRequest) -> str:
    args: dict[str, Any] = {"text": request.text, "category": request.category}
    if request.min_price_cents is not None:
        args["min_price"] = request.min_price_cents / 100
    if request.max_price_cents is not None:
        args["max_price"] = request.max_price_cents / 100
    return json.dumps({key: value for key, value in args.items() if value})


def _messages(turns: Sequence[Turn], brief: str) -> list[dict[str, Any]]:
    messages: list[dict[str, Any]] = [{"role": "system", "content": brief}]
    searches = 0
    for turn in turns:
        match turn:
            case UserMessage(text):
                messages.append({"role": "user", "content": text})
            case AssistantMessage(text):
                messages.append({"role": "assistant", "content": text})
            case SearchResults(request, products):
                call_id = f"call_{searches}"
                searches += 1
                function = {"name": TOOL_NAME, "arguments": _arguments(request)}
                call = {"id": call_id, "type": "function", "function": function}
                items = [
                    {
                        "id": p.id,
                        "name": p.name,
                        "category": p.category,
                        "price": p.price_cents / 100,
                    }
                    for p in products
                ]
                messages.append({"role": "assistant", "content": None, "tool_calls": [call]})
                messages.append(
                    {"role": "tool", "tool_call_id": call_id, "content": json.dumps(items)}
                )
    return messages


def _cents(value: Any) -> int | None:
    try:
        return round(float(value) * 100)
    except (TypeError, ValueError, OverflowError):
        return None


def _step(message: dict[str, Any]) -> AIStep:
    if message.get("tool_calls"):
        function = message["tool_calls"][0]["function"]
        if function["name"] != TOOL_NAME:
            raise AIUnavailable(f"unknown tool {function['name']!r}")
        args = json.loads(function["arguments"] or "{}")
        if not isinstance(args, dict):
            raise AIUnavailable("tool arguments are not an object")
        return Search(
            SearchRequest(
                text=str(args.get("text") or ""),
                category=args.get("category") or None,
                min_price_cents=_cents(args.get("min_price")),
                max_price_cents=_cents(args.get("max_price")),
            )
        )
    text = (message.get("content") or "").strip()
    if not text:
        raise AIUnavailable("empty answer")
    return Reply(text)


def _why(error: Exception) -> str:
    """Status code and OpenRouter's message when there is one. Never headers or the key."""
    if not isinstance(error, httpx.HTTPStatusError):
        return f"{type(error).__name__}: {error}"
    try:
        detail = error.response.json()["error"]["message"]
    except (ValueError, KeyError, TypeError):
        detail = ""
    return f"HTTP {error.response.status_code} {detail}".strip()


class OpenRouterAI:
    def __init__(
        self,
        api_key: str,
        model: str,
        *,
        base_url: str = "https://openrouter.ai/api/v1",
        client: httpx.AsyncClient | None = None,
        max_tokens: int = 300,
        timeout: float = 20.0,
    ) -> None:
        self._api_key = api_key
        self._model = model
        self._url = f"{base_url.rstrip('/')}/chat/completions"
        self._max_tokens = max_tokens
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def next_step(
        self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str
    ) -> AIStep:
        body = {
            "model": self._model,
            "max_tokens": self._max_tokens,
            "messages": _messages(turns, brief),
            "tools": [_tool(retailer)],
        }
        try:
            response = await self._client.post(
                self._url, json=body, headers={"Authorization": f"Bearer {self._api_key}"}
            )
            response.raise_for_status()
            return _step(response.json()["choices"][0]["message"])
        except (
            httpx.HTTPError,
            KeyError,
            IndexError,
            TypeError,
            ValueError,
            AttributeError,
        ) as error:
            log.warning("AI request failed: %s", _why(error))
            raise AIUnavailable(str(error)) from error
