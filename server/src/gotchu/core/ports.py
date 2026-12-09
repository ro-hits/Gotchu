"""Interfaces that adapters implement. Core only talks to these."""

from collections.abc import Sequence
from typing import Protocol

from gotchu.core.models import AIStep, Product, RetailerConfig, SearchRequest, Turn


class AIUnavailable(Exception):
    """The AI is busy or broken, so it can't answer right now."""


class Catalog(Protocol):
    async def search(self, request: SearchRequest) -> list[Product]: ...


class AIModel(Protocol):
    async def next_step(
        self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str
    ) -> AIStep: ...


class ConversationStore(Protocol):
    async def load(self, conversation_id: str) -> list[Turn]: ...

    async def save(self, conversation_id: str, turns: Sequence[Turn]) -> None: ...
