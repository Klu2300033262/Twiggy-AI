from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from starlette.types import ASGIApp, Receive, Scope, Send

from app.config import settings
from app.database import engine
from app.mcp_server import get_mcp_asgi_app, mcp
from app.routers import (
    addresses,
    auth,
    cart,
    chat,
    eval as eval_router,
    groups,
    orders,
    preferences,
    profile,
    restaurants,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    async with mcp.session_manager.run():
        yield


app = FastAPI(
    title=settings.app_name,
    version="0.9.0",
    description="Twiggy Genie Commerce API + Authenticated Remote MCP Server + Genie AI + SSE Streaming.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(profile.router)
app.include_router(addresses.router)
app.include_router(eval_router.router)
app.include_router(restaurants.router)
app.include_router(cart.router)
app.include_router(orders.router)
app.include_router(chat.router)
app.include_router(preferences.router)
app.include_router(groups.router)

class _ExactMCPDispatchMiddleware:
    """Serve `/mcp` (and `/mcp/`) directly without Starlette 307 Mount redirects."""

    def __init__(self, app: ASGIApp, mcp_app: ASGIApp):
        self.app = app
        self.mcp_app = mcp_app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and scope.get("path") in {"/mcp", "/mcp/"}:
            new_scope = dict(scope, path="/", raw_path=b"/")
            await self.mcp_app(new_scope, receive, send)
            return
        await self.app(scope, receive, send)


app.add_middleware(_ExactMCPDispatchMiddleware, mcp_app=get_mcp_asgi_app())


@app.get("/health", tags=["system"])
def health_check():
    db_status = "disconnected"
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            db_status = "connected"
    except Exception:
        db_status = "unavailable"

    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "version": "0.9.0",
        "database": db_status,
        "mcp_endpoint": "/mcp",
    }
