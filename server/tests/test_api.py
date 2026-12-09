from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from gotchu.adapters.demo_store import DemoCatalog
from gotchu.adapters.memory_store import InMemoryConversationStore
from gotchu.adapters.retailer_config import load_retailers
from gotchu.api.app import _client_key, create_app
from gotchu.api.rate_limit import RateLimiter
from gotchu.bootstrap import DEFAULT_RETAILERS_DIR, Services
from gotchu.core.chat import ChatService
from gotchu.core.models import RetailerConfig, SearchRequest, UsageLimits
from tests.fakes import SearchThenReplyAI


def _ai() -> SearchThenReplyAI:
    return SearchThenReplyAI(
        SearchRequest(category="ring", max_price_cents=20000), "Here are some rings."
    )


def _services(ai: SearchThenReplyAI | None = None) -> Services:
    retailer = load_retailers(DEFAULT_RETAILERS_DIR)["demo"]
    chat = ChatService(retailer, DemoCatalog(), ai or _ai(), InMemoryConversationStore())
    return Services(chat={"demo": chat})


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(_services()))


def test_health(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ring_under_200_returns_rings_within_budget(client: TestClient) -> None:
    response = client.post("/api/v1/chat", json={"retailer": "demo", "message": "ring under 200"})

    assert response.status_code == 200
    body = response.json()
    assert body["conversation_id"]
    assert body["message"] == "Here are some rings."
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
        ai="openrouter",
        limits=UsageLimits(messages_per_conversation=1),
    )
    chat = ChatService(retailer, DemoCatalog(), _ai(), InMemoryConversationStore())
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
    assert body["assistant_name"] == "Gotchu"
    assert body["greeting"].startswith("Hi, I'm Gotchu")
    assert body["nudge"]
    assert len(body["suggestions"]) == 3
    assert body["colors"] == {"primary": "#2a2420", "on_primary": "#fbf6ec", "accent": "#b58a3c"}


def test_cors_allows_configured_origin_only(client: TestClient) -> None:
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    blocked = client.get("/health", headers={"Origin": "https://evil.example"})
    assert allowed.headers.get("access-control-allow-origin") == "http://localhost:5173"
    assert "access-control-allow-origin" not in blocked.headers


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _fake_clock() -> Callable[[], float]:
    return FakeClock()


def test_chat_returns_429_after_the_limit() -> None:
    client = TestClient(create_app(_services(), RateLimiter(clock=_fake_clock())))
    statuses = [
        client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}).status_code
        for _ in range(11)
    ]
    assert statuses == [200] * 10 + [429]


def test_429_has_cors_headers() -> None:
    client = TestClient(create_app(_services(), RateLimiter(clock=_fake_clock())))
    headers = {"Origin": "http://localhost:5173"}
    for _ in range(10):
        client.post("/api/v1/chat", json={"retailer": "demo", "message": "hi"}, headers=headers)
    response = client.post(
        "/api/v1/chat", json={"retailer": "demo", "message": "hi"}, headers=headers
    )
    assert response.status_code == 429
    assert response.json() == {"detail": "Too many messages"}
    assert "access-control-allow-origin" in response.headers


def test_limit_lifts_after_a_minute_on_the_injected_clock() -> None:
    clock = FakeClock()
    client = TestClient(create_app(_services(), RateLimiter(clock=clock)))
    body = {"retailer": "demo", "message": "hi"}
    for _ in range(10):
        assert client.post("/api/v1/chat", json=body).status_code == 200
    assert client.post("/api/v1/chat", json=body).status_code == 429
    clock.now += 61
    assert client.post("/api/v1/chat", json=body).status_code == 200


def test_ai_is_not_called_when_refused() -> None:
    spy = _ai()
    client = TestClient(create_app(_services(spy), RateLimiter(clock=_fake_clock())))
    body = {"retailer": "demo", "message": "hi"}
    for _ in range(10):
        assert client.post("/api/v1/chat", json=body).status_code == 200
    calls = spy.calls
    assert client.post("/api/v1/chat", json=body).status_code == 429
    assert spy.calls == calls


def _request(client: tuple[str, int] | None) -> Request:
    return Request({"type": "http", "client": client, "headers": []})


def test_client_key_without_a_client_is_unknown() -> None:
    assert _client_key("demo", _request(None)) == "demo:unknown"


def test_client_key_uses_the_host() -> None:
    assert _client_key("demo", _request(("1.2.3.4", 5000))) == "demo:1.2.3.4"


def test_two_ips_do_not_share_an_allowance() -> None:
    app = create_app(_services(), RateLimiter(clock=_fake_clock()))
    first = TestClient(app, client=("1.1.1.1", 1))
    second = TestClient(app, client=("2.2.2.2", 1))
    body = {"retailer": "demo", "message": "hi"}
    for _ in range(10):
        assert first.post("/api/v1/chat", json=body).status_code == 200
    assert first.post("/api/v1/chat", json=body).status_code == 429
    assert second.post("/api/v1/chat", json=body).status_code == 200
