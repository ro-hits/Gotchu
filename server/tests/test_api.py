from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from gotchu.adapters.demo_store import DemoCatalog
from gotchu.adapters.fake_ai import FakeAI
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.api.app import create_app
from gotchu.api.rate_limit import RateLimiter
from gotchu.bootstrap import Services
from gotchu.core.chat import ChatService
from gotchu.core.models import RetailerConfig, UsageLimits


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app())


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ring_under_200_returns_rings_within_budget(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"retailer": "demo", "message": "ring under 200"})

    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"]
    assert "rings under $200" in body["message"]
    assert body["products"]
    for item in body["products"]:
        assert item["price_cents"] <= 20000
        assert item["currency"] == "USD"
        assert set(item) == {"id", "name", "price_cents", "currency", "image_url", "product_url"}


def test_conversation_id_is_reused(client: TestClient) -> None:
    first = client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}).json()
    second = client.post(
        "/api/v1/chat",
        json={"retailer": "demo", "message": "ring", "conversation_id": first["conversation_id"]},
    ).json()
    assert second["conversation_id"] == first["conversation_id"]


def test_cap_returns_a_new_conversation_id() -> None:
    retailer = RetailerConfig(
        id="demo",
        name="Demo",
        store="demo",
        ai="fake",
        limits=UsageLimits(messages_per_conversation=1),
    )
    chat = ChatService(retailer, DemoCatalog(), FakeAI(), InMemoryConversationStore())
    client = TestClient(create_app(Services(chat={"demo": chat})))

    first = client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}).json()
    second = client.post(
        "/api/v1/chat",
        json={"retailer": "demo", "message": "again", "conversation_id": first["conversation_id"]},
    ).json()

    assert second["conversation_id"] != first["conversation_id"]


def test_unknown_retailer_is_404(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"retailer": "nope", "message": "hi"})
    assert response.status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"retailer": "demo", "message": ""},
        {"retailer": "demo", "message": "   "},
        {"retailer": "demo", "message": "x" * 1001},
        {"retailer": "Demo!", "message": "hi"},
        {"retailer": "demo", "message": "hi", "conversation_id": "not-a-uuid"},
    ],
)
def test_bad_requests_are_rejected(client: TestClient, body: dict[str, str]) -> None:
    assert client.post("/api/v1/chat", json=body).status_code == 422


def test_retailer_info(client: TestClient) -> None:
    body = client.get("/api/v1/retailers/demo").json()
    assert body["name"] == "Demo Jewelry"
    assert body["colors"]["primary"].startswith("#")


def test_cors_allows_configured_origin_only(client: TestClient) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in blocked.headers


def _fake_clock() -> Callable[[], float]:
    return lambda: 1000.0


def test_chat_returns_429_after_the_limit() -> None:
    client = TestClient(create_app(rate_limiter=RateLimiter(clock=_fake_clock())))
    statuses = [
        client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}).status_code
        for _ in range(11)
    ]
    assert statuses == [200] * 10 + [429]


def test_429_has_cors_headers() -> None:
    client = TestClient(create_app(rate_limiter=RateLimiter(clock=_fake_clock())))
    headers = {"Origin": "http://localhost:5173"}
    for _ in range(10):
        client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}, headers=headers)
    response = client.post(
        "/api/v1/chat", json={"retailer": "demo", "message": "hi"}, headers=headers
    )
    assert response.status_code == 429
    assert response.json() == {"detail": "Too many messages"}
    assert "access-control-allow-origin" in response.headers
