import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import audit_logs, auth, invoices, messages, monitoring, organizations, portal, properties, tasks, users, vendors, webhooks
from app.core.config import settings
from app.core.db import SessionLocal
from app.core.ratelimit import claim_run

log = logging.getLogger("vengreet.monitor")


def _monitor_once() -> None:
    from app.services import monitoring as svc
    with SessionLocal() as db:
        for r in svc.run_all(db):
            if r["alerts_created"] or r["alerts_auto_resolved"]:
                log.info("monitor run: %s", r)


async def _monitor_loop(minutes: int) -> None:
    while True:
        try:
            if claim_run("monitor", max(minutes * 60 - 5, 1)):
                await asyncio.to_thread(_monitor_once)
        except Exception:  # never let one bad run kill the loop
            log.exception("monitor run failed")
        await asyncio.sleep(minutes * 60)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(_monitor_loop(settings.monitor_interval_minutes)) \
        if settings.monitor_interval_minutes > 0 else None
    yield
    if task:
        task.cancel()


def create_app() -> FastAPI:
    app = FastAPI(title="Vengreet", version="0.2.0", docs_url="/api/docs", openapi_url="/api/openapi.json",
                  lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins.split(","),
                       allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
    for r in (auth.router, organizations.router, users.router, audit_logs.router,
              vendors.router, properties.router, messages.router, portal.router, webhooks.router, monitoring.router,
              tasks.router, tasks.policy_router, tasks.calls_router, invoices.router):
        app.include_router(r, prefix="/api/v1")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    return app


app = create_app()
