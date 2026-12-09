"""Plain data types shared across the app. Prices are whole cents to avoid float rounding."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Product:
    id: str
    name: str
    category: str
    price_cents: int
    product_url: str
    image_url: str | None = None
    description: str = ""


@dataclass(frozen=True, slots=True)
class SearchRequest:
    """What the AI asks core to look up. Core runs it and applies the budget."""

    text: str = ""
    category: str | None = None
    min_price_cents: int | None = None
    max_price_cents: int | None = None


@dataclass(frozen=True, slots=True)
class BudgetRules:
    max_results: int = 6
    default_max_price_cents: int | None = None


@dataclass(frozen=True, slots=True)
class Colors:
    primary: str = "#5b3cc4"
    on_primary: str = "#ffffff"


@dataclass(frozen=True, slots=True)
class UsageLimits:
    messages_per_minute: int = 10
    messages_per_day: int = 100
    messages_per_conversation: int = 30
    history_turns: int = 12


@dataclass(frozen=True, slots=True)
class RetailerConfig:
    id: str
    name: str
    store: str
    ai: str
    currency: str = "USD"
    greeting: str = "Hi! What are you shopping for today?"
    colors: Colors = field(default_factory=Colors)
    budget: BudgetRules = field(default_factory=BudgetRules)
    allowed_origins: tuple[str, ...] = ()
    limits: UsageLimits = field(default_factory=UsageLimits)
    instructions: str = ""
    ai_model: str = ""
    categories: tuple[str, ...] = ()


# A conversation is a list of turns.


@dataclass(frozen=True, slots=True)
class UserMessage:
    text: str


@dataclass(frozen=True, slots=True)
class AssistantMessage:
    text: str


@dataclass(frozen=True, slots=True)
class SearchResults:
    request: SearchRequest
    products: tuple[Product, ...]


type Turn = UserMessage | AssistantMessage | SearchResults


# What the AI can do next: ask for a search, or reply to the shopper.


@dataclass(frozen=True, slots=True)
class Search:
    request: SearchRequest


@dataclass(frozen=True, slots=True)
class Reply:
    text: str


type AIStep = Search | Reply


@dataclass(frozen=True, slots=True)
class ChatReply:
    text: str
    products: tuple[Product, ...]
    new_conversation: bool = False
