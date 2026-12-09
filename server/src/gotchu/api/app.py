"""FastAPI app. Run with: uv run fastapi dev src/gotchu/api/app.py"""

from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware

from gotchu.api.rate_limit import RateLimiter
from gotchu.api.schemas import ChatRequest, ChatResponse, ProductOut, RetailerOut
from gotchu.bootstrap import Services, build_services
from gotchu.core.chat import ChatService


def _client_key(retailer: str, request: Request) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{retailer}:{host}"


def create_app(
    services: Services | None = None, rate_limiter: RateLimiter | None = None
) -> FastAPI:
    svc = services or build_services()
    limiter = RateLimiter() if rate_limiter is None else rate_limiter
    app = FastAPI(title="Gotchu")

    origins = sorted({o for s in svc.chat.values() for o in s.retailer.allowed_origins})
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )

    def get_chat(retailer: str) -> ChatService:
        chat = svc.chat.get(retailer)
        if chat is None:
            raise HTTPException(status_code=404, detail="Unknown retailer")
        return chat

    router = APIRouter(prefix="/api/v1")

    @router.get("/retailers/{retailer}")
    async def retailer_info(retailer: str) -> RetailerOut:
        return RetailerOut.from_config(get_chat(retailer).retailer)

    @router.post("/chat")
    async def chat(body: ChatRequest, request: Request) -> ChatResponse:
        service = get_chat(body.retailer)
        if not limiter.allow(_client_key(body.retailer, request), service.retailer.limits):
            raise HTTPException(status_code=429, detail="Too many messages")
        conversation_id = body.conversation_id or uuid4()
        reply = await service.handle(str(conversation_id), body.message)
        if reply.new_conversation:
            conversation_id = uuid4()
        currency = service.retailer.currency
        return ChatResponse(
            conversation_id=conversation_id,
            message=reply.text,
            products=[ProductOut.from_product(p, currency) for p in reply.products],
        )

    @app.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    return app


load_dotenv(Path(__file__).resolve().parents[3] / ".env")
app = create_app()
