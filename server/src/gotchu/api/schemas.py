"""Request and response shapes for the HTTP API."""

from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from gotchu.core.models import Product, RetailerConfig


class ChatRequest(BaseModel):
    retailer: Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]+$", max_length=50)]
    conversation_id: UUID | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class ProductOut(BaseModel):
    id: str
    name: str
    price_cents: int
    currency: str
    image_url: str | None
    product_url: str

    @classmethod
    def from_product(cls, product: Product, currency: str) -> "ProductOut":
        return cls(
            id=product.id,
            name=product.name,
            price_cents=product.price_cents,
            currency=currency,
            image_url=product.image_url,
            product_url=product.product_url,
        )


class ChatResponse(BaseModel):
    conversation_id: UUID
    message: str
    products: list[ProductOut] = Field(default_factory=list)


class ColorsOut(BaseModel):
    primary: str
    on_primary: str
    accent: str


class RetailerOut(BaseModel):
    id: str
    name: str
    currency: str
    greeting: str
    colors: ColorsOut
    assistant_name: str
    nudge: str
    suggestions: list[str]

    @classmethod
    def from_config(cls, config: RetailerConfig) -> "RetailerOut":
        return cls(
            id=config.id,
            name=config.name,
            currency=config.currency,
            greeting=config.greeting,
            colors=ColorsOut(
                primary=config.colors.primary,
                on_primary=config.colors.on_primary,
                accent=config.colors.accent,
            ),
            assistant_name=config.assistant_name,
            nudge=config.nudge,
            suggestions=list(config.suggestions),
        )
