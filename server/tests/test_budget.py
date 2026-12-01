from gotchu.core.budget import apply_budget
from gotchu.core.models import BudgetRules, Product, SearchRequest


def product(price_cents: int) -> Product:
    return Product(
        id=str(price_cents),
        name="x",
        category="ring",
        price_cents=price_cents,
        product_url="#",
    )


PRODUCTS = [product(p) for p in (1000, 5000, 20000, 20001, 90000)]


def test_max_price_is_inclusive() -> None:
    result = apply_budget(PRODUCTS, SearchRequest(max_price_cents=20000), BudgetRules())
    assert [p.price_cents for p in result] == [1000, 5000, 20000]


def test_min_and_max_together() -> None:
    request = SearchRequest(min_price_cents=5000, max_price_cents=20001)
    result = apply_budget(PRODUCTS, request, BudgetRules())
    assert [p.price_cents for p in result] == [5000, 20000, 20001]


def test_store_default_max_applies_when_shopper_gives_none() -> None:
    rules = BudgetRules(default_max_price_cents=5000)
    result = apply_budget(PRODUCTS, SearchRequest(), rules)
    assert [p.price_cents for p in result] == [1000, 5000]


def test_shopper_max_overrides_store_default() -> None:
    rules = BudgetRules(default_max_price_cents=5000)
    result = apply_budget(PRODUCTS, SearchRequest(max_price_cents=90000), rules)
    assert len(result) == 5


def test_result_count_is_capped() -> None:
    result = apply_budget(PRODUCTS, SearchRequest(), BudgetRules(max_results=2))
    assert [p.price_cents for p in result] == [1000, 5000]
