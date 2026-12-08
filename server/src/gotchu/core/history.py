"""Trimming a conversation down to what the AI needs to see."""

from collections.abc import Sequence

from gotchu.core.models import Turn, UserMessage


def trim_history(turns: Sequence[Turn], max_turns: int) -> list[Turn]:
    """Keep roughly the last max_turns turns, starting on a shopper message.

    The newest shopper message is never cut, even if that goes over max_turns.
    """
    last_user = max((i for i, t in enumerate(turns) if isinstance(t, UserMessage)), default=None)
    start = max(0, len(turns) - max_turns)
    if last_user is None:
        return list(turns[start:])
    while start < last_user and not isinstance(turns[start], UserMessage):
        start += 1
    return list(turns[min(start, last_user) :])
