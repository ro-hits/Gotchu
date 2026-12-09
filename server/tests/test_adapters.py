from pathlib import Path

import pytest

from gotchu.adapters.demo_store import DemoCatalog, load_demo_products
from gotchu.adapters.fake_ai import FakeAI, parse_request
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.retailer_config import load_retailers, parse_retailer
from gotchu.core.models import (
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    UsageLimits,
    UserMessage,
)

RETAILER = RetailerConfig(id="t", name="T", store="demo", ai="fake")
RETAILERS_DIR = Path(__file__).resolve().parents[1] / "retailers"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("ring under 200", SearchRequest(category="ring", max_price_cents=20000)),
        ("Show me earrings below $89.99", SearchRequest(category="earrings", max_price_cents=8999)),
        ("necklace over 300", SearchRequest(category="necklace", min_price_cents=30000)),
        ("gold bracelet", SearchRequest(text="gold", category="bracelet")),
        ("anything under 50", SearchRequest(max_price_cents=5000)),
    ],
)
def test_parse_request(message: str, expected: SearchRequest) -> None:
    assert parse_request(message) == expected


@pytest.mark.parametrize("message", ["hi", "hello there", "thanks so much"])
def test_parse_request_returns_none_for_small_talk(message: str) -> None:
    assert parse_request(message) is None


@pytest.mark.anyio
async def test_fake_ai_searches_then_describes() -> None:
    ai = FakeAI()
    step = await ai.next_step([UserMessage("ring under 200")], RETAILER, "")
    assert isinstance(step, Search)

    products = tuple(load_demo_products()[:2])
    step = await ai.next_step([SearchResults(step.request, products)], RETAILER, "")
    assert isinstance(step, Reply)
    assert "2 rings under $200" in step.text


@pytest.mark.anyio
async def test_fake_ai_asks_for_details_when_it_cannot_tell() -> None:
    step = await FakeAI().next_step([UserMessage("hi")], RETAILER, "")
    assert isinstance(step, Reply)
    assert "ring under 200" in step.text


def test_demo_catalog_has_about_20_unique_products() -> None:
    products = load_demo_products()
    assert 15 <= len(products) <= 25
    assert len({p.id for p in products}) == len(products)


@pytest.mark.anyio
async def test_demo_catalog_search() -> None:
    results = await DemoCatalog().search(SearchRequest(category="ring", max_price_cents=20000))
    assert results
    assert all(p.category == "ring" and p.price_cents <= 20000 for p in results)
    assert [p.price_cents for p in results] == sorted(p.price_cents for p in results)


@pytest.mark.anyio
async def test_memory_store_drops_oldest_conversation() -> None:
    store = InMemoryConversationStore(max_conversations=2)
    for cid in ("a", "b", "c"):
        await store.save(cid, [UserMessage(cid)])
    assert await store.load("a") == []
    assert await store.load("c") == [UserMessage("c")]


def test_demo_retailer_config_loads() -> None:
    demo = load_retailers(RETAILERS_DIR)["demo"]
    assert demo.store == "demo"
    assert demo.ai == "fake"
    assert demo.budget.max_results == 6
    assert "http://localhost:5173" in demo.allowed_origins


def test_limits_default_when_missing() -> None:
    config = parse_retailer("x", {"name": "X", "store": "demo", "ai": "fake"})
    assert config.limits == UsageLimits()
    assert config.instructions == ""


def test_limits_and_instructions_are_read() -> None:
    config = parse_retailer(
        "x",
        {
            "name": "X",
            "store": "demo",
            "ai": "fake",
            "limits": {"messages_per_minute": 5, "history_turns": 4},
            "instructions": "Mention free shipping.",
        },
    )
    assert config.limits.messages_per_minute == 5
    assert config.limits.history_turns == 4
    assert config.limits.messages_per_day == 100
    assert config.instructions == "Mention free shipping."


@pytest.mark.parametrize(
    "key",
    ["messages_per_minute", "messages_per_day", "messages_per_conversation", "history_turns"],
)
def test_limits_must_be_positive(key: str) -> None:
    data = {"name": "X", "store": "demo", "ai": "fake", "limits": {key: 0}}
    with pytest.raises(ValueError):
        parse_retailer("x", data)


def test_instructions_are_stripped() -> None:
    data = {"name": "X", "store": "demo", "ai": "fake", "instructions": "Mention free shipping.\n"}
    assert parse_retailer("x", data).instructions == "Mention free shipping."


def test_bare_instructions_line_is_empty() -> None:
    config = parse_retailer("x", {"name": "X", "store": "demo", "ai": "fake", "instructions": None})
    assert config.instructions == ""


def test_ai_model_and_categories_are_read(tmp_path: Path) -> None:
    (tmp_path / "shop.yaml").write_text(
        "name: Shop\nstore: demo\nai: openrouter\n"
        "ai_model: some/model\ncategories: [ring, necklace]\n",
        "utf-8",
    )
    config = load_retailers(tmp_path)["shop"]
    assert config.ai_model == "some/model"
    assert config.categories == ("ring", "necklace")
    assert parse_retailer("x", {"name": "X", "store": "demo", "ai": "fake"}).categories == ()
