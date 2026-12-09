"""Local MVP API. Start at repository root; no dotenv loading, access logs or stored chats."""

import asyncio
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import os
import secrets
from threading import BoundedSemaphore, Lock
import time
from typing import Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
import psycopg

from backend.api.contracts import QuestionRequest, QuestionResponse
from backend.api.service import AnswerService, ServiceUnavailable, coverage, readiness
from backend.generation.answers import GenerationError
from backend.retrieval.corpus import RetrievalError
from backend.retrieval.collections import TopicUnavailable, expanded_coverage_enabled, reviewed_collections


@dataclass(frozen=True)
class APISettings:
    allowed_origins: tuple[str, ...] = ("http://localhost:3000", "http://127.0.0.1:3000")
    allowed_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")
    requests_per_minute: int = 6
    max_concurrent: int = 2
    request_timeout: float = 90
    body_timeout: float = 10
    max_body_bytes: int = 32_768

    def __post_init__(self):
        if (not 1 <= self.requests_per_minute <= 60 or not 1 <= self.max_concurrent <= 8
                or not 0 < self.request_timeout <= 180 or not 0 < self.body_timeout <= 30
                or not 1024 <= self.max_body_bytes <= 65_536 or not self.allowed_hosts
                or "*" in self.allowed_hosts):
            raise ValueError("Invalid API limits or hosts.")
        for origin in self.allowed_origins:
            parsed = urlsplit(origin)
            if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
                    or parsed.password or parsed.path or parsed.query or parsed.fragment or "*" in origin):
                raise ValueError("Use explicit allowed origins without paths or wildcards.")

    @classmethod
    def from_env(cls):
        def entries(name, default):
            return tuple(value.strip() for value in os.environ.get(name, default).split(",") if value.strip())
        return cls(allowed_origins=entries("API_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"),
                   allowed_hosts=entries("API_ALLOWED_HOSTS", "localhost,127.0.0.1,[::1]"),
                   requests_per_minute=int(os.environ.get("API_REQUESTS_PER_MINUTE", "6")),
                   max_concurrent=int(os.environ.get("API_MAX_CONCURRENT", "2")))


def failure(status: int, code: str, message: str, *, retry_after: str | None = None):
    headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
    if retry_after:
        headers["Retry-After"] = retry_after
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status, headers=headers)


class RequestBoundary:
    """Bound bytes before JSON parsing, including chunked bodies; never echo request data."""
    def __init__(self, app, settings: APISettings):
        self.app, self.settings = app, settings

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        async def private_send(message):
            if message["type"] == "http.response.start":
                message["headers"] = list(message.get("headers", [])) + [
                    (b"cache-control", b"no-store"), (b"x-content-type-options", b"nosniff")]
            await send(message)

        if scope["method"] != "POST" or scope["path"] != "/api/questions":
            return await self.app(scope, receive, private_send)
        headers = dict(scope["headers"])
        if headers.get(b"content-type", b"").split(b";", 1)[0].strip().lower() != b"application/json":
            return await failure(415, "json_required", "Send an application/json request.")(scope, receive, private_send)
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            length = -1
        if length < 0 or length > self.settings.max_body_bytes:
            return await failure(413, "request_too_large", "The request exceeds its size limit.")(scope, receive, private_send)
        body = bytearray()
        try:
            async with asyncio.timeout(self.settings.body_timeout):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    body.extend(message.get("body", b""))
                    if len(body) > self.settings.max_body_bytes:
                        return await failure(413, "request_too_large", "The request exceeds its size limit.")(
                            scope, receive, private_send)
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            return await failure(408, "request_timeout", "The request body was not received in time.")(
                scope, receive, private_send)
        delivered = False

        async def bounded_receive():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        await self.app(scope, bounded_receive, private_send)


class RateLimit:
    """Bounded process-local window; peers are salted hashes, never logged or persisted."""
    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self.limit, self.clock = limit, clock
        self.salt = secrets.token_bytes(32)
        self.peers: dict[bytes, deque] = {}
        self.lock = Lock()

    def admit(self, host: str) -> bool:
        now = self.clock()
        key = hashlib.sha256(self.salt + host.encode()).digest()
        with self.lock:
            self.peers = {peer: stamps for peer, stamps in self.peers.items() if stamps[-1] > now - 60}
            if key not in self.peers and len(self.peers) >= 1024:
                return False  # Fail closed rather than evicting active limits.
            stamps = self.peers.setdefault(key, deque())
            while stamps and stamps[0] <= now - 60:
                stamps.popleft()
            if len(stamps) >= self.limit:
                return False
            stamps.append(now)
            return True


def create_app(*, settings: APISettings | None = None, service=None) -> FastAPI:
    settings = settings or APISettings.from_env()
    service = service or AnswerService()
    slots = BoundedSemaphore(settings.max_concurrent)
    limiter = RateLimit(settings.requests_per_minute)
    proxy_secret = os.environ.get("API_PROXY_SECRET", "")

    @asynccontextmanager
    async def lifespan(app):
        if expanded_coverage_enabled():
            # Validate/cache pinned enabled snapshots before accepting browser requests.
            await asyncio.to_thread(reviewed_collections)
        # Explicit worker limit; no unbounded background queue on timed-out requests.
        with ThreadPoolExecutor(max_workers=settings.max_concurrent, thread_name_prefix="nyaya-answer") as pool:
            app.state.answer_pool = pool
            yield

    app = FastAPI(title="NyayaAI", version="0.1.0", lifespan=lifespan,
                  docs_url="/api/docs", redoc_url=None, openapi_url="/api/openapi.json")
    app.add_middleware(RequestBoundary, settings=settings)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.allowed_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"], allow_credentials=False)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    @app.exception_handler(RequestValidationError)
    async def bad_request(request, exc):
        # FastAPI's default includes rejected input, potentially echoing private questions.
        return failure(422, "invalid_request", "Use a nonempty question of up to 2,000 characters and at most "
                       "10 alternating prior messages within 2,000 history tokens. Extra fields are not accepted.")

    @app.get("/api/health")
    async def health():
        return {"status": "ok", "service": "nyayaai", "readiness_checked": False}

    @lru_cache(maxsize=1)
    def public_coverage():
        return coverage()

    @app.get("/api/coverage")
    def get_coverage():
        try:
            return public_coverage()
        except Exception:
            return failure(503, "coverage_unavailable", "Reviewed source information is unavailable.")

    @app.get("/api/readiness")
    def get_readiness(request: Request):
        if not proxy_secret or not secrets.compare_digest(
            request.headers.get("x-nyaya-proxy-key", "").encode("utf-8"), proxy_secret.encode("utf-8")
        ):
            return failure(401, "proxy_required", "Operator authentication is required.")
        return readiness()

    @app.post("/api/questions", response_model=QuestionResponse, response_model_exclude_defaults=True)
    async def question(payload: QuestionRequest, request: Request):
        if proxy_secret and not secrets.compare_digest(
            request.headers.get("x-nyaya-proxy-key", "").encode("utf-8"), proxy_secret.encode("utf-8")
        ):
            return failure(401, "proxy_required", "Submit questions through the app.")
        # Ignore X-Forwarded-For from callers. Uvicorn proxy trust must remain disabled locally.
        peer = request.client.host if request.client else "unknown"
        if not limiter.admit(peer):
            return failure(429, "rate_limited", "Please wait before asking another question.", retry_after="60")
        if not slots.acquire(blocking=False):
            return failure(503, "busy", "The assistant is busy. Please try again shortly.", retry_after="5")
        try:
            future = request.app.state.answer_pool.submit(service.answer, payload)
        except Exception:
            slots.release()
            return failure(503, "unavailable", "The assistant is unavailable.")
        # Release only when the actual work ends, even after the HTTP deadline expires.
        future.add_done_callback(lambda completed: slots.release())
        try:
            pending = asyncio.wrap_future(future)
            # Drain late exceptions; never log them or private provider payloads.
            pending.add_done_callback(lambda completed: None if completed.cancelled() else completed.exception())
            result = await asyncio.wait_for(asyncio.shield(pending), timeout=settings.request_timeout)
            return QuestionResponse.model_validate(result)
        except TimeoutError:
            return failure(504, "answer_timeout", "The answer timed out. No automatic retry was made.")
        except ServiceUnavailable:
            return failure(503, "not_configured", "The assistant is not configured yet.")
        except TopicUnavailable:
            return failure(422, "topic_unavailable", "This topic has no reviewed sources yet. Choose Automatic or an available topic.")
        except (RetrievalError, psycopg.Error, OSError):
            return failure(503, "sources_unavailable", "The selected sources could not be retrieved.")
        except GenerationError:
            return failure(502, "answer_unavailable", "A cited answer could not be validated. No automatic retry was made.")
        except Exception:
            return failure(500, "unavailable", "The assistant could not complete this request.")

    return app


app = create_app()
