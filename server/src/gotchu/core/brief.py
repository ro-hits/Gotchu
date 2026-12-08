"""The instructions the AI gets on every call. Shopper text never goes in here."""

from gotchu.core.models import RetailerConfig

DEFAULT_BRIEF = (
    "You are the shopping assistant for {name}. Only help shoppers find and buy products "
    "from this store. If asked about anything else, say in one sentence that you can only "
    "help with shopping here."
)


def build_brief(retailer: RetailerConfig) -> str:
    brief = DEFAULT_BRIEF.format(name=retailer.name)
    if retailer.instructions:
        brief += "\n\n" + retailer.instructions
    return brief
