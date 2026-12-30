from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .api import account, admin, public
from .core.config import settings
from .core.db import engine
from .core.metrics import latency
from .rag import answer
from .services.corpus import get_corpus


class JsonFormatter(logging.Formatter):
    def format(self, r):
        out = {"time": self.formatTime(r), "level": r.levelname, "logger": r.name, "message": r.getMessage(), **getattr(r, "fields", {})}
        if r.exc_info:
            out["exception"] = self.formatException(r.exc_info)
        return json.dumps(out, ensure_ascii=False)


handler = logging.StreamHandler()
handler.setFormatter(JsonFormatter())
log = logging.getLogger("constitution")
log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False


def _warm() -> None:
    try:
        t = time.perf_counter()
        answer.search("संविधान")
        log.info("search ready", extra={"fields": {"seconds": round(time.perf_counter() - t, 1)}})
    except Exception:
        log.exception("search could not start; reading still works")


@asynccontextmanager
async def lifespan(app: FastAPI):
    threading.Thread(target=_warm, daemon=True).start()  # models load while pages are already being served
    yield


app = FastAPI(title="Nepal Constitution Explorer API", version="1.0.0", lifespan=lifespan,
              description="Bilingual text of the Constitution of Nepal with grounded search. The Nepali text is the primary legal reference.")
app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in settings.cors_origins.split(",")], allow_methods=["GET", "POST", "PUT", "DELETE"],
                   allow_headers=["Content-Type", "Authorization"])


@app.middleware("http")
async def observe(request: Request, call_next):
    rid, t = uuid.uuid4().hex[:12], time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        log.exception("unhandled error", extra={"fields": {"request_id": rid, "path": request.url.path}})
        response = JSONResponse({"detail": "Something went wrong on our side.", "request_id": rid}, 500)
    ms = round((time.perf_counter() - t) * 1000)
    response.headers.update({"X-Request-ID": rid, "Server-Timing": f"app;dur={ms}", "X-Content-Type-Options": "nosniff"})
    # by route and not by address, so that unknown addresses cannot fill the memory
    if route := getattr(request.scope.get("route"), "path", None):
        if p95 := latency.add(f"{request.method} {route}", ms):
            log.warning("slow route", extra={"fields": {"route": route, "p95_ms": p95}})
    # the path only: query strings can contain what a person searched for
    log.info("request", extra={"fields": {"request_id": rid, "method": request.method, "path": request.url.path, "status": response.status_code, "ms": ms}})
    return response


@app.exception_handler(LookupError)
async def not_ready(request: Request, exc: LookupError):
    if "No published Constitution" in str(exc):
        return JSONResponse({"detail": str(exc)}, 503)
    log.exception("lookup error", exc_info=exc)
    return JSONResponse({"detail": "Something went wrong on our side."}, 500)


@app.get("/health/live", tags=["health"])
def live():
    return {"status": "ok"}


@app.get("/health/ready", tags=["health"])
def ready():
    checks = {}
    try:
        with engine.connect() as c:
            c.execute(text("select 1"))
        checks["database"] = True
        checks["constitution"] = bool(get_corpus().entries)
    except Exception as e:
        checks.setdefault("database", False)
        checks["constitution"] = False
        checks["error"] = type(e).__name__
    checks["search"] = answer.retriever_ready()
    ok = checks["database"] and checks["constitution"]
    return JSONResponse({"status": "ok" if ok and checks["search"] else "starting" if ok else "unavailable", **checks}, 200 if ok else 503)


app.include_router(public.router)
app.include_router(account.router)
app.include_router(admin.login_router)
app.include_router(admin.router)
