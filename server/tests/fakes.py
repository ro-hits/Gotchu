from collections.abc import Sequence

from gotchu.core.models import (
    AIStep,
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    Turn,
)


class SearchThenReplyAI:
    """Searches once per shopper message, then replies with fixed text."""

    def __init__(self, request: SearchRequest, text: str) -> None:
        self.request = request
        self.text = text
        self.calls = 0

    async def next_step(
        self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str
    ) -> AIStep:
        self.calls += 1
        if turns and isinstance(turns[-1], SearchResults):
            return Reply(self.text)
        return Search(self.request)
