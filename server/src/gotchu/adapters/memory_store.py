"""Chat history kept in process memory. Swapped for Redis or similar when we deploy."""

from collections import OrderedDict
from collections.abc import Sequence

from gotchu.core.models import Turn


class InMemoryConversationStore:
    def __init__(self, max_conversations: int = 1000) -> None:
        self._max = max_conversations
        self._data: OrderedDict[str, list[Turn]] = OrderedDict()

    async def load(self, conversation_id: str) -> list[Turn]:
        return list(self._data.get(conversation_id, []))

    async def save(self, conversation_id: str, turns: Sequence[Turn]) -> None:
        self._data[conversation_id] = list(turns)
        self._data.move_to_end(conversation_id)
        while len(self._data) > self._max:
            self._data.popitem(last=False)
