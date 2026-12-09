from pathlib import Path

import pytest

from gotchu.adapters.openrouter_ai import OpenRouterAI
from gotchu.bootstrap import build_services


def test_missing_key_stops_startup() -> None:
    with pytest.raises(ValueError, match="OPENROUTER_API_KEY"):
        build_services(env={})


def test_store_needs_a_model(tmp_path: Path) -> None:
    (tmp_path / "shop.yaml").write_text("name: Shop\nstore: demo\nai: openrouter\n", "utf-8")
    with pytest.raises(ValueError, match="ai_model"):
        build_services(tmp_path, env={"OPENROUTER_API_KEY": "k"})


def test_demo_store_builds_openrouter_ai() -> None:
    services = build_services(env={"OPENROUTER_API_KEY": "k"})
    assert isinstance(services.chat["demo"]._ai, OpenRouterAI)
