import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from gotchu.adapters.openrouter_ai import OpenRouterAI
from gotchu.core.models import (
    AssistantMessage,
    Product,
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    Turn,
    UserMessage,
)
from gotchu.core.ports import AIUnavailable

RETAILER = RetailerConfig(
    id="t", name="T", store="demo", ai="openrouter", categories=("ring", "necklace")
)


def answer(message: dict[str, Any]) -> dict[str, Any]:
    return {"choices": [{"message": message}]}


def tool_call(arguments: Any, name: str = "search_products") -> dict[str, Any]:
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments)
    return {"id": "x", "type": "function", "function": {"name": name, "arguments": arguments}}


def make_ai(handler: Callable[[httpx.Request], httpx.Response]) -> OpenRouterAI:
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    return OpenRouterAI("secret-key-xyz", "m", client=client)


def reply_with(message: dict[str, Any]) -> OpenRouterAI:
    return make_ai(lambda request: httpx.Response(200, json=answer(message)))


async def ask(ai: OpenRouterAI, retailer: RetailerConfig = RETAILER) -> Any:
    return await ai.next_step([UserMessage("hi")], retailer, "brief")


@pytest.mark.anyio
async def test_request_has_brief_history_tool_and_cap() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answer({"content": "ok"}))

    product = Product("p1", "Gold Ring", "ring", 4900, "http://x")
    turns: list[Turn] = [
        UserMessage("ring under 50"),
        SearchResults(SearchRequest(category="ring", max_price_cents=5000), (product,)),
        AssistantMessage("Here you go"),
        UserMessage("thanks"),
    ]
    await make_ai(handler).next_step(turns, RETAILER, "be nice")

    request = seen[0]
    assert str(request.url).endswith("/chat/completions")
    assert request.headers["Authorization"] == "Bearer secret-key-xyz"
    body = json.loads(request.content)
    assert body["model"] == "m"
    assert body["max_tokens"] == 300
    messages = body["messages"]
    assert messages[0] == {"role": "system", "content": "be nice"}
    assert messages[1] == {"role": "user", "content": "ring under 50"}
    call = messages[2]["tool_calls"][0]
    assert call["id"] == "call_0"
    assert call["function"]["name"] == "search_products"
    assert json.loads(call["function"]["arguments"]) == {"category": "ring", "max_price": 50.0}
    assert messages[3]["role"] == "tool"
    assert messages[3]["tool_call_id"] == "call_0"
    assert json.loads(messages[3]["content"]) == [
        {"id": "p1", "name": "Gold Ring", "category": "ring", "price": 49.0}
    ]
    assert messages[4] == {"role": "assistant", "content": "Here you go"}
    assert messages[5] == {"role": "user", "content": "thanks"}
    tool = body["tools"][0]["function"]
    assert tool["name"] == "search_products"
    assert tool["parameters"]["properties"]["category"]["enum"] == ["ring", "necklace"]


@pytest.mark.anyio
async def test_no_enum_when_store_has_no_categories() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answer({"content": "ok"}))

    plain = RetailerConfig(id="t", name="T", store="demo", ai="openrouter")
    await ask(make_ai(handler), plain)
    properties = json.loads(seen[0].content)["tools"][0]["function"]["parameters"]["properties"]
    assert "enum" not in properties["category"]


@pytest.mark.anyio
async def test_tool_call_becomes_search_in_cents() -> None:
    ai = reply_with(
        {"content": None, "tool_calls": [tool_call({"category": "ring", "max_price": 200})]}
    )
    assert await ask(ai) == Search(SearchRequest(category="ring", max_price_cents=20000))


@pytest.mark.anyio
async def test_only_first_tool_call_is_used() -> None:
    calls = [tool_call({"text": "gold"}), tool_call({"text": "silver"})]
    assert await ask(reply_with({"tool_calls": calls})) == Search(SearchRequest(text="gold"))


@pytest.mark.anyio
async def test_bad_price_is_ignored() -> None:
    ai = reply_with({"tool_calls": [tool_call({"min_price": "$200", "max_price": "200"})]})
    assert await ask(ai) == Search(SearchRequest(max_price_cents=20000))


@pytest.mark.anyio
async def test_infinite_price_is_ignored() -> None:
    ai = reply_with({"tool_calls": [tool_call('{"min_price": 1e999, "max_price": "inf"}')]})
    assert await ask(ai) == Search(SearchRequest())


@pytest.mark.anyio
async def test_empty_arguments_mean_a_plain_search() -> None:
    assert await ask(reply_with({"tool_calls": [tool_call("")]})) == Search(SearchRequest())


@pytest.mark.anyio
async def test_text_becomes_reply() -> None:
    assert await ask(reply_with({"content": "  Hi there "})) == Reply("Hi there")


def raise_timeout(request: httpx.Request) -> httpx.Response:
    raise httpx.ReadTimeout("slow", request=request)


@pytest.mark.parametrize(
    "handler",
    [
        lambda request: httpx.Response(429),
        lambda request: httpx.Response(500),
        lambda request: httpx.Response(200, json={"error": {"message": "x"}}),
        lambda request: httpx.Response(200, json=answer({"content": ""})),
        lambda request: httpx.Response(200, json=answer({"tool_calls": [tool_call({}, "other")]})),
        lambda request: httpx.Response(200, json=answer({"tool_calls": [tool_call("not json")]})),
        lambda request: httpx.Response(200, json=answer({"tool_calls": [tool_call("[]")]})),
        lambda request: httpx.Response(200, json=answer({"content": [{"type": "text"}]})),
        raise_timeout,
    ],
    ids=[
        "429",
        "500",
        "error-body",
        "empty",
        "wrong-tool",
        "bad-arguments",
        "list-arguments",
        "list-content",
        "timeout",
    ],
)
@pytest.mark.anyio
async def test_failures_raise_ai_unavailable(
    handler: Callable[[httpx.Request], httpx.Response],
) -> None:
    with pytest.raises(AIUnavailable):
        await ask(make_ai(handler))


@pytest.mark.anyio
async def test_failure_is_logged_with_status_but_not_the_key(
    caplog: pytest.LogCaptureFixture,
) -> None:
    body = {"error": {"message": "No auth credentials found"}}
    ai = make_ai(lambda request: httpx.Response(401, json=body))
    with pytest.raises(AIUnavailable):
        await ask(ai)
    assert "401" in caplog.text
    assert "No auth credentials found" in caplog.text
    assert "secret-key-xyz" not in caplog.text
