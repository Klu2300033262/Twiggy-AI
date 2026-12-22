from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.config import settings
from app.database import engine
from app.routers import addresses, auth, cart, eval as eval_router, orders, profile, restaurants

app = FastAPI(
    title=settings.app_name,
    version="0.5.0",
    description="Twiggy Genie Commerce API (Stage 5: Order Confirmation and Delivery Lifecycle).",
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
        "version": "0.2.0",
        "database": db_status,
    }
