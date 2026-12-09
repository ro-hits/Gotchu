"""A small fake store catalog loaded from demo_catalog.json."""

import json
import re
from importlib import resources
from typing import Any

from gotchu.core.models import Product, SearchRequest


def load_demo_products() -> list[Product]:
    raw: list[dict[str, Any]] = json.loads(
        resources.files("gotchu.adapters").joinpath("demo_catalog.json").read_text("utf-8")
    )
    return [
        Product(
            id=item["id"],
            name=item["name"],
            category=item["category"],
            price_cents=item["price_cents"],
            description=item.get("description", ""),
            product_url=f"#product-{item['id']}",
            # Pictures live in widget/demo/images, so they only load on the demo page.
            image_url=item.get("image"),
        )
        for item in raw
    ]


class DemoCatalog:
    def __init__(self, products: list[Product] | None = None) -> None:
        self._products = products if products is not None else load_demo_products()

    async def search(self, request: SearchRequest) -> list[Product]:
        results = self._products
        if request.category:
            results = [p for p in results if p.category == request.category]

        words = [w for w in re.findall(r"[a-z]+", request.text.lower()) if len(w) > 2]
        if words:
            results = [
                p for p in results if any(w in f"{p.name} {p.description}".lower() for w in words)
            ]

        # Price filters are a catalog convenience. Core applies the budget again either way.
        if request.max_price_cents is not None:
            results = [p for p in results if p.price_cents <= request.max_price_cents]
        if request.min_price_cents is not None:
            results = [p for p in results if p.price_cents >= request.min_price_cents]
        return sorted(results, key=lambda p: p.price_cents)
