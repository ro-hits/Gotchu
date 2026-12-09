"""Wires adapters into core. The only place that knows which adapter goes with which store."""

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

from gotchu.adapters.demo_store import DemoCatalog
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.openrouter_ai import OpenRouterAI
from gotchu.adapters.retailer_config import load_retailers
from gotchu.core.chat import ChatService
from gotchu.core.models import RetailerConfig
from gotchu.core.ports import AIModel, Catalog

# server/retailers, when running from a checkout.
DEFAULT_RETAILERS_DIR = Path(__file__).resolve().parents[2] / "retailers"

CATALOGS: dict[str, Callable[[], Catalog]] = {"demo": DemoCatalog}


def _openrouter(config: RetailerConfig, env: Mapping[str, str]) -> AIModel:
    if not env.get("OPENROUTER_API_KEY"):
        raise ValueError("OPENROUTER_API_KEY is not set. Add it to server/.env.")
    if not config.ai_model:
        raise ValueError(f"{config.id}: set ai_model in its YAML")
    return OpenRouterAI(env["OPENROUTER_API_KEY"], config.ai_model)


AI_MODELS: dict[str, Callable[[RetailerConfig, Mapping[str, str]], AIModel]] = {
    "openrouter": _openrouter
}


@dataclass(frozen=True)
class Services:
    chat: dict[str, ChatService]


def build_services(
    retailers_dir: Path = DEFAULT_RETAILERS_DIR, env: Mapping[str, str] = os.environ
) -> Services:
    chat = {}
    for retailer_id, config in load_retailers(retailers_dir).items():
        if config.store not in CATALOGS:
            raise ValueError(f"{retailer_id}: unknown store adapter {config.store!r}")
        if config.ai not in AI_MODELS:
            raise ValueError(f"{retailer_id}: unknown AI adapter {config.ai!r}")
        chat[retailer_id] = ChatService(
            retailer=config,
            catalog=CATALOGS[config.store](),
            ai=AI_MODELS[config.ai](config, env),
            conversations=InMemoryConversationStore(),
        )
    return Services(chat=chat)
