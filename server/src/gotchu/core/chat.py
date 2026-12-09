"""Handling one chat message from a shopper."""

from gotchu.core.brief import build_brief
from gotchu.core.budget import apply_budget
from gotchu.core.history import trim_history
from gotchu.core.models import (
    AssistantMessage,
    ChatReply,
    Product,
    Reply,
    RetailerConfig,
    SearchResults,
    UserMessage,
)
from gotchu.core.ports import AIModel, AIUnavailable, Catalog, ConversationStore

# How many times the AI may search before it has to answer.
MAX_STEPS = 3

FALLBACK_TEXT = "Sorry, I couldn't finish that one. Could you say it another way?"
FOUND_TEXT = "Here's what I found."
BUSY_TEXT = "Sorry, I'm a bit busy right now. Please try again in a moment."
FRESH_START_TEXT = "That was a long chat, so let's start fresh. What are you looking for?"


class ChatService:
    def __init__(
        self,
        retailer: RetailerConfig,
        catalog: Catalog,
        ai: AIModel,
        conversations: ConversationStore,
    ) -> None:
        self.retailer = retailer
        self._catalog = catalog
        self._ai = ai
        self._conversations = conversations
        self._brief = build_brief(retailer)

    async def handle(self, conversation_id: str, message: str) -> ChatReply:
        limits = self.retailer.limits
        turns = await self._conversations.load(conversation_id)
        if sum(isinstance(t, UserMessage) for t in turns) >= limits.messages_per_conversation:
            return ChatReply(FRESH_START_TEXT, (), new_conversation=True)
        turns.append(UserMessage(message))

        window = trim_history(turns, limits.history_turns)
        products: tuple[Product, ...] = ()
        text = ""
        try:
            for _ in range(MAX_STEPS):
                step = await self._ai.next_step(window, self.retailer, self._brief)
                if isinstance(step, Reply):
                    text = step.text
                    break
                found = await self._catalog.search(step.request)
                products = tuple(apply_budget(found, step.request, self.retailer.budget))
                results = SearchResults(step.request, products)
                turns.append(results)
                window.append(results)
        except AIUnavailable:
            return ChatReply(BUSY_TEXT, ())

        if not text:
            text = FOUND_TEXT if products else FALLBACK_TEXT
        turns.append(AssistantMessage(text))
        await self._conversations.save(conversation_id, turns)
        return ChatReply(text=text, products=products)
