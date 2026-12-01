"""Wires adapters into core. The only place that knows which adapter goes with which store."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from gotchu.adapters.demo_store import DemoCatalog
from gotchu.adapters.fake_ai import FakeAI
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.retailer_config import load_retailers
from gotchu.core.chat import ChatService
from gotchu.core.ports import AIModel, Catalog

# server/retailers, when running from a checkout.
DEFAULT_RETAILERS_DIR = Path(__file__).resolve().parents[2] / "retailers"

CATALOGS: dict[str, Callable[[], Catalog]] = {"demo": DemoCatalog}
AI_MODELS: dict[str, Callable[[], AIModel]] = {"fake": FakeAI}


@dataclass(frozen=True)
class Services:
    chat: dict[str, ChatService]


def build_services(retailers_dir: Path = DEFAULT_RETAILERS_DIR) -> Services:
    chat = {}
    for retailer_id, config in load_retailers(retailers_dir).items():
        if config.store not in CATALOGS:
            raise ValueError(f"{retailer_id}: unknown store adapter {config.store!r}")
        if config.ai not in AI_MODELS:
            raise ValueError(f"{retailer_id}: unknown AI adapter {config.ai!r}")
        chat[retailer_id] = ChatService(
            retailer=config,
            catalog=CATALOGS[config.store](),
            ai=AI_MODELS[config.ai](),
            conversations=InMemoryConversationStore(),
        )
    return Services(chat=chat)
