from pathlib import Path

import pytest

from gotchu.adapters.demo_store import DemoCatalog, load_demo_products
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.retailer_config import load_retailers, parse_retailer
from gotchu.core.models import (
    SearchRequest,
    UsageLimits,
    UserMessage,
)

RETAILERS_DIR = Path(__file__).resolve().parents[1] / "retailers"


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
    assert demo.ai == "openrouter"
    assert demo.ai_model == "nvidia/nemotron-3.5-super-vl:free"
    assert demo.categories == ("ring", "earrings", "necklace", "bracelet")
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


@pytest.mark.parametrize("key", ["categories", "allowed_origins"])
def test_list_settings_must_be_lists(key: str) -> None:
    data = {"name": "X", "store": "demo", "ai": "fake", key: "ring"}
    with pytest.raises(ValueError, match=f"x: {key}"):
        parse_retailer("x", data)
