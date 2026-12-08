from collections.abc import Sequence
from dataclasses import replace

import pytest

from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.core.chat import FALLBACK_TEXT, FRESH_START_TEXT, MAX_STEPS, ChatService
from gotchu.core.models import (
    AIStep,
    AssistantMessage,
    BudgetRules,
    Product,
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    Turn,
    UsageLimits,
    UserMessage,
)

pytestmark = pytest.mark.anyio

RETAILER = RetailerConfig(
    id="test", name="Test", store="test", ai="test", budget=BudgetRules(max_results=10)
)


def product(pid: str, price_cents: int) -> Product:
    return Product(id=pid, name=pid, category="ring", price_cents=price_cents, product_url="#")


class IgnoresPriceCatalog:
    """Returns everything, so the test proves core enforces the budget itself."""

    def __init__(self) -> None:
        self.requests: list[SearchRequest] = []

    async def search(self, request: SearchRequest) -> list[Product]:
        self.requests.append(request)
        return [product("cheap", 9900), product("pricey", 50000)]


class ScriptedAI:
    def __init__(self, steps: list[AIStep]) -> None:
        self.steps = steps
        self.seen: list[list[Turn]] = []

    async def next_step(self, turns: Sequence[Turn], retailer: RetailerConfig) -> AIStep:
        self.seen.append(list(turns))
        return self.steps.pop(0)


async def test_search_results_are_filtered_by_budget() -> None:
    ai = ScriptedAI([Search(SearchRequest(max_price_cents=20000)), Reply("Here you go")])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, InMemoryConversationStore())

    reply = await service.handle("c1", "ring under 200")

    assert reply.text == "Here you go"
    assert [p.id for p in reply.products] == ["cheap"]
    # The AI saw only the budget-filtered results.
    results = ai.seen[1][-1]
    assert isinstance(results, SearchResults)
    assert [p.id for p in results.products] == ["cheap"]


async def test_history_is_kept_between_messages() -> None:
    store = InMemoryConversationStore()
    ai = ScriptedAI([Reply("first"), Reply("second")])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, store)

    await service.handle("c1", "hello")
    await service.handle("c1", "again")

    assert ai.seen[1] == [UserMessage("hello"), AssistantMessage("first"), UserMessage("again")]


async def test_gives_up_after_too_many_searches() -> None:
    ai = ScriptedAI([Search(SearchRequest()) for _ in range(MAX_STEPS)])
    catalog = IgnoresPriceCatalog()
    service = ChatService(RETAILER, catalog, ai, InMemoryConversationStore())

    reply = await service.handle("c1", "anything")

    assert reply.text == FALLBACK_TEXT
    assert len(catalog.requests) == MAX_STEPS


async def test_conversations_are_separate() -> None:
    store = InMemoryConversationStore()
    ai = ScriptedAI([Reply("a"), Reply("b")])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, store)

    await service.handle("c1", "one")
    await service.handle("c2", "two")

    assert ai.seen[1] == [UserMessage("two")]


async def test_ai_sees_trimmed_history() -> None:
    retailer = replace(RETAILER, limits=UsageLimits(history_turns=3))
    store = InMemoryConversationStore()
    earlier: list[Turn] = [
        UserMessage("q1"),
        AssistantMessage("a1"),
        UserMessage("q2"),
        AssistantMessage("a2"),
    ]
    await store.save("c1", earlier)
    ai = ScriptedAI([Reply("ok")])
    service = ChatService(retailer, IgnoresPriceCatalog(), ai, store)

    await service.handle("c1", "q3")

    assert len(ai.seen[0]) <= 3
    assert isinstance(ai.seen[0][0], UserMessage)
    # Trimming only affects what the AI sees, not what is stored.
    assert len(await store.load("c1")) == 6


async def test_cap_starts_a_fresh_chat_without_calling_the_ai() -> None:
    retailer = replace(RETAILER, limits=UsageLimits(messages_per_conversation=2))
    store = InMemoryConversationStore()
    ai = ScriptedAI([Reply("one"), Reply("two")])
    service = ChatService(retailer, IgnoresPriceCatalog(), ai, store)

    await service.handle("c1", "a")
    await service.handle("c1", "b")
    reply = await service.handle("c1", "c")

    assert reply.text == FRESH_START_TEXT
    assert reply.new_conversation is True
    assert reply.products == ()
    assert len(ai.seen) == 2
    stored = await store.load("c1")
    assert len([t for t in stored if isinstance(t, UserMessage)]) == 2
