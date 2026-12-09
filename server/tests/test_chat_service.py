from collections.abc import Sequence
from dataclasses import replace

import pytest

from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.core.brief import build_brief
from gotchu.core.chat import (
    BUSY_TEXT,
    FALLBACK_TEXT,
    FOUND_TEXT,
    FRESH_START_TEXT,
    MAX_STEPS,
    ChatService,
)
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
from gotchu.core.ports import AIUnavailable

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
    def __init__(self, steps: list[AIStep | Exception]) -> None:
        self.steps = steps
        self.seen: list[list[Turn]] = []
        self.briefs: list[str] = []

    async def next_step(
        self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str
    ) -> AIStep:
        self.seen.append(list(turns))
        self.briefs.append(brief)
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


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

    assert reply.text == FOUND_TEXT
    assert [p.id for p in reply.products] == ["cheap", "pricey"]
    assert len(catalog.requests) == MAX_STEPS


async def test_gives_up_politely_when_searches_find_nothing() -> None:
    class EmptyCatalog:
        async def search(self, request: SearchRequest) -> list[Product]:
            return []

    ai = ScriptedAI([Search(SearchRequest()) for _ in range(MAX_STEPS)])
    service = ChatService(RETAILER, EmptyCatalog(), ai, InMemoryConversationStore())

    reply = await service.handle("c1", "anything")

    assert reply.text == FALLBACK_TEXT
    assert reply.products == ()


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

    assert list(ai.seen[0]) == [UserMessage("q2"), AssistantMessage("a2"), UserMessage("q3")]
    # Trimming only affects what the AI sees, not what is stored.
    assert len(await store.load("c1")) == 6


async def test_busy_ai_gets_the_busy_reply() -> None:
    store = InMemoryConversationStore()
    ai = ScriptedAI([AIUnavailable()])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, store)

    reply = await service.handle("c1", "hello")

    assert reply.text == BUSY_TEXT
    assert reply.products == ()
    assert await store.load("c1") == []


async def test_ai_failing_after_a_search_saves_nothing() -> None:
    store = InMemoryConversationStore()
    ai = ScriptedAI([Search(SearchRequest()), AIUnavailable()])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, store)

    reply = await service.handle("c1", "ring")

    assert reply.text == BUSY_TEXT
    assert reply.products == ()
    assert await store.load("c1") == []


async def test_history_is_trimmed_once_per_message() -> None:
    retailer = replace(RETAILER, limits=UsageLimits(history_turns=3))
    store = InMemoryConversationStore()
    earlier: list[Turn] = [
        UserMessage("q1"),
        AssistantMessage("a1"),
        UserMessage("q2"),
        AssistantMessage("a2"),
    ]
    await store.save("c1", earlier)
    ai = ScriptedAI([Search(SearchRequest()), Search(SearchRequest()), Reply("ok")])
    service = ChatService(retailer, IgnoresPriceCatalog(), ai, store)

    await service.handle("c1", "q3")

    assert all(window[0] == ai.seen[0][0] for window in ai.seen)
    assert isinstance(ai.seen[1][-1], SearchResults)
    assert ai.seen[1][:-1] == ai.seen[0]
    assert ai.seen[2][:-1] == ai.seen[1]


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


DEFAULT_BRIEF = (
    "You are the shopping assistant for {name}. Only help shoppers find and buy products "
    "from this store. If asked about anything else, say in one sentence that you can only "
    "help with shopping here. Keep replies to one or two short sentences and don't list "
    "products, because they're shown to the shopper as cards."
)


def test_brief_names_the_store() -> None:
    assert build_brief(RETAILER) == DEFAULT_BRIEF.format(name="Test")


def test_brief_gives_the_assistant_its_name() -> None:
    brief = build_brief(replace(RETAILER, assistant_name="Gotchu"))
    assert brief == DEFAULT_BRIEF.format(name="Test") + " Your name is Gotchu."


def test_brief_adds_store_instructions() -> None:
    brief = build_brief(replace(RETAILER, instructions="Mention free shipping."))
    assert brief == DEFAULT_BRIEF.format(name="Test") + "\n\nMention free shipping."


async def test_ai_receives_the_brief() -> None:
    ai = ScriptedAI([Reply("hi")])
    service = ChatService(RETAILER, IgnoresPriceCatalog(), ai, InMemoryConversationStore())
    await service.handle("c1", "hello")
    assert ai.briefs == [build_brief(RETAILER)]
