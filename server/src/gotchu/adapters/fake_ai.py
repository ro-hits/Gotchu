"""A rule-based stand-in for the real AI, so the app runs without an API key.

It reads phrases like "ring under 200" and asks core for a search, then
describes whatever core found.
"""

import re
from collections.abc import Sequence

from gotchu.core.models import (
    AIStep,
    Reply,
    RetailerConfig,
    Search,
    SearchRequest,
    SearchResults,
    Turn,
    UserMessage,
)

# Order matters: "earrings" must be checked before "ring".
CATEGORIES = {
    "earrings": r"\bearrings?\b",
    "ring": r"\brings?\b",
    "necklace": r"\b(necklaces?|pendants?)\b",
    "bracelet": r"\b(bracelets?|bangles?)\b",
}

PLURALS = {
    "earrings": "earrings",
    "ring": "rings",
    "necklace": "necklaces",
    "bracelet": "bracelets",
}

AMOUNT = r"\$?\s*(\d+(?:\.\d{1,2})?)"
MAX_PRICE = re.compile(rf"\b(?:under|below|less than|up to|max|at most)\s*{AMOUNT}")
MIN_PRICE = re.compile(rf"\b(?:over|above|more than|at least|min)\s*{AMOUNT}")

FILLER = {
    "show", "me", "find", "want", "looking", "for", "need", "some", "something",
    "the", "an", "and", "with", "please", "can", "you", "get", "any", "buy",
    "anything", "what", "have", "got", "options", "ideas", "gift", "jewelry",
}  # fmt: skip

HELP_TEXT = 'Tell me what you\'re after and your budget, for example "ring under 200".'


def _cents(amount: str) -> int:
    return round(float(amount) * 100)


def _dollars(cents: int) -> str:
    return f"${cents / 100:,.0f}" if cents % 100 == 0 else f"${cents / 100:,.2f}"


def parse_request(message: str) -> SearchRequest | None:
    text = message.lower()

    category = next(
        (name for name, pattern in CATEGORIES.items() if re.search(pattern, text)), None
    )
    max_match = MAX_PRICE.search(text)
    min_match = MIN_PRICE.search(text)

    leftover = MAX_PRICE.sub(" ", MIN_PRICE.sub(" ", text))
    if category:
        leftover = re.sub(CATEGORIES[category], " ", leftover)
    words = [w for w in re.findall(r"[a-z]+", leftover) if w not in FILLER and len(w) > 2]

    # Only search when the shopper named a kind of jewelry or a price, so "hello" gets help instead.
    if not (category or max_match or min_match):
        return None
    return SearchRequest(
        text=" ".join(words),
        category=category,
        max_price_cents=_cents(max_match.group(1)) if max_match else None,
        min_price_cents=_cents(min_match.group(1)) if min_match else None,
    )


def describe(results: SearchResults) -> str:
    request = results.request
    what = PLURALS.get(request.category or "", "pieces")
    if request.text:
        what = f"{request.text} {what}"
    budget = ""
    if request.max_price_cents is not None:
        budget = f" under {_dollars(request.max_price_cents)}"
    elif request.min_price_cents is not None:
        budget = f" over {_dollars(request.min_price_cents)}"

    count = len(results.products)
    if count == 0:
        return f"I couldn't find any {what}{budget}. Want to try a different budget or style?"
    if count == 1:
        return f"I found one option{budget}. Want me to add it to your cart?"
    return f'Here are {count} {what}{budget}. Tap "Add to cart" on any you like.'


class FakeAI:
    async def next_step(
        self, turns: Sequence[Turn], retailer: RetailerConfig, brief: str
    ) -> AIStep:
        last = turns[-1] if turns else None
        if isinstance(last, SearchResults):
            return Reply(describe(last))
        if isinstance(last, UserMessage):
            request = parse_request(last.text)
            if request is not None:
                return Search(request)
        return Reply(HELP_TEXT)
