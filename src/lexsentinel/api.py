"""HTTP API for one question. High-impact answers wait for /resume."""

from __future__ import annotations

import os
import re
import time
import uuid
from contextlib import asynccontextmanager
from datetime import date

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from lexsentinel.graph import ask, open_agent, resume


class RateLimiter:
    def __init__(self, limit: int, window_s: float = 60.0) -> None:
        self.limit = limit
        self.window_s = window_s
        self._hits: dict[str, list[float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        recent = [stamp for stamp in self._hits.get(key, []) if now - stamp < self.window_s]
        if len(recent) >= self.limit:
            self._hits[key] = recent
            return False
        recent.append(now)
        self._hits[key] = recent
        return True


class AskBody(BaseModel):
    question: str = Field(min_length=1)
    as_of: str
    thread_id: str | None = None


class ResumeBody(BaseModel):
    thread_id: str
    approved: bool


def create_app() -> FastAPI:
    limiter = RateLimiter(int(os.environ.get("RATE_LIMIT", "30")))

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        url = os.environ.get("DATABASE_URL")
        if not url:
            raise RuntimeError("DATABASE_URL is not set")
        with open_agent(url) as graph:
            app.state.graph = graph
            yield

    app = FastAPI(title="LexSentinel EU", lifespan=lifespan)
    app.state.limiter = limiter

    @app.middleware("http")
    async def limit_requests(request: Request, call_next):
        host = request.client.host if request.client else "unknown"
        if not limiter.allow(host):
            return JSONResponse({"detail": "rate limit"}, status_code=429)
        return await call_next(request)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/ask")
    def ask_route(body: AskBody) -> dict[str, object]:
        thread_id = body.thread_id or uuid.uuid4().hex
        return ask(app.state.graph, question=body.question, as_of=_as_of(body.as_of), thread_id=thread_id)

    @app.post("/resume")
    def resume_route(body: ResumeBody) -> dict[str, object]:
        return resume(app.state.graph, thread_id=body.thread_id, approved=body.approved)

    return app


_DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _as_of(raw: str) -> str:
    if _DAY.fullmatch(raw) is None:
        raise HTTPException(status_code=422, detail="as_of must be YYYY-MM-DD")
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="as_of must be YYYY-MM-DD") from exc
    if parsed.isoformat() != raw:
        raise HTTPException(status_code=422, detail="as_of must be YYYY-MM-DD")
    return raw


app = create_app()
