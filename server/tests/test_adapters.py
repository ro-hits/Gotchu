from pathlib import Path

import pytest

from gotchu.adapters.demo_store import DemoCatalog, load_demo_products
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.retailer_config import load_retailers, parse_retailer
from gotchu.core.models import (
    Colors,
    SearchRequest,
    UsageLimits,
    UserMessage,
)

RETAILERS_DIR = Path(__file__).resolve().parents[1] / "retailers"


def test_demo_catalog_has_about_20_unique_products() -> None:
    products = load_demo_products()
    assert 15 <= len(products) <= 25
    assert len({p.id for p in products}) == len(products)


def test_demo_products_have_pictures() -> None:
    # Reads widget/demo/images from the repo root.
    images = Path(__file__).resolve().parents[2] / "widget" / "demo" / "images"
    if not images.is_dir():
        pytest.skip("widget/demo/images not found (server tested alone)")
    for p in load_demo_products():
        assert p.image_url == f"/demo/images/{p.id}.svg"
        assert (images / f"{p.id}.svg").exists(), p.id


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


BASE = {"name": "X", "store": "demo", "ai": "fake"}


def test_concierge_settings_are_read() -> None:
    config = parse_retailer(
        "x",
        {
            **BASE,
            "assistant_name": "Gem",
            "nudge": "Hi",
            "suggestions": ["A", "B"],
            "colors": {"accent": "#000000"},
        },
    )
    assert config.assistant_name == "Gem"
    assert config.nudge == "Hi"
    assert config.suggestions == ("A", "B")
    assert config.colors.accent == "#000000"


def test_concierge_settings_default_to_empty() -> None:
    config = parse_retailer("x", BASE)
    assert (config.assistant_name, config.nudge, config.suggestions) == ("", "", ())
    assert Colors() == Colors("#2a2420", "#fbf6ec", "#b58a3c")


@pytest.mark.parametrize(
    ("data", "setting"),
    [
        ({"assistant_name": "a" * 31}, "assistant_name"),
        ({"nudge": "a" * 61}, "nudge"),
        ({"suggestions": ["a"] * 5}, "suggestions"),
        ({"suggestions": ["a" * 41]}, "suggestions"),
    ],
)
def test_concierge_limits(data: dict[str, object], setting: str) -> None:
    with pytest.raises(ValueError, match=rf"x: {setting} must"):
        parse_retailer("x", {**BASE, **data})


def test_suggestions_are_text() -> None:
    assert parse_retailer("x", {**BASE, "suggestions": [100]}).suggestions == ("100",)


def test_suggestions_must_be_a_list() -> None:
    with pytest.raises(ValueError, match="must be a list"):
        parse_retailer("x", {**BASE, "suggestions": "x"})


@pytest.mark.parametrize(
    ("colors", "key"),
    [
        ({"accent": None}, "accent"),
        ({"accent": "b58a3c"}, "accent"),
        ({"on_primary": "#fff"}, "on_primary"),
        ({"accent": 123456}, "accent"),
        ({"shadow": "#000000"}, "shadow"),
    ],
)
def test_bad_colors_name_the_store_and_key(colors: dict[str, object], key: str) -> None:
    with pytest.raises(ValueError, match=rf"x: .*{key}"):
        parse_retailer("x", {**BASE, "colors": colors})


def test_suggestions_skip_empty_items() -> None:
    config = parse_retailer("x", {**BASE, "suggestions": ["A", None, " ", "B"] + [None] * 3})
    assert config.suggestions == ("A", "B")


@pytest.mark.parametrize("key", ["assistant_name", "nudge"])
@pytest.mark.parametrize("value", [["Gem"], False, {"a": 1}])
def test_text_settings_must_be_text(key: str, value: object) -> None:
    with pytest.raises(ValueError, match=rf"x: {key} must be text"):
        parse_retailer("x", {**BASE, key: value})
