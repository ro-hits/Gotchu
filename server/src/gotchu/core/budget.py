"""Budget rules. Applied by core to every search, whatever the AI or catalog did."""

from collections.abc import Iterable

from gotchu.core.models import BudgetRules, Product, SearchRequest


def apply_budget(
    products: Iterable[Product], request: SearchRequest, rules: BudgetRules
) -> list[Product]:
    max_price = request.max_price_cents
    if max_price is None:
        max_price = rules.default_max_price_cents
    min_price = request.min_price_cents

    within = [
        p
        for p in products
        if (min_price is None or p.price_cents >= min_price)
        and (max_price is None or p.price_cents <= max_price)
    ]
    return within[: max(rules.max_results, 0)]
