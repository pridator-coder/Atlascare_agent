"""
Project AtlasCare — entry point.

Required by the assignment to live at the ZIP root.

Run:
    pip install -r requirements.txt
    cp .env.example .env       # then edit and put in your GROQ_API_KEY
    python main.py             # or: uvicorn main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

from fastapi import FastAPI

from app.api.routes import router
from app.config import settings
from app.observability.logger import get_logger

log = get_logger(__name__)


def create_app() -> FastAPI:
    app = FastAPI(
        title="AtlasCare Agentic Support",
        version="1.0.0",
        description="Agentic AI layer for Acme Retail customer-support (Tier-1).",
    )
    app.include_router(router)
    log.info(
        "app_starting",
        extra={
            "model_fast": settings().model_fast,
            "model_smart": settings().model_smart,
            "refund_cap_inr": settings().refund_auto_approve_cap_inr,
            "data_dir": str(settings().data_dir),
        },
    )
    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host=settings().host, port=settings().port, reload=False)
