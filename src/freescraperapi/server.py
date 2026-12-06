"""HTTP API (`fsa serve`)."""

from __future__ import annotations

import secrets
from importlib.resources import files
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from pydantic import BaseModel, ValidationError

from freescraperapi import keys
from freescraperapi.engine import Engine, LimitStatus, ProviderStatus
from freescraperapi.types import Candidate, RoutePolicy

STATUS = {"invalid_input": 400, "blocked_target": 400, "not_found": 404, "no_route": 409,
          "auth": 502, "all_failed": 502, "deadline": 504}


class KeyBody(BaseModel):
    key: str


class RunBody(BaseModel):
    request: dict[str, Any]
    policy: RoutePolicy | None = None


def create_app(engine: Engine) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        await engine.aclose()

    app = FastAPI(title="FreeScraperAPI", version="0.1.1", lifespan=lifespan)
    token = engine.config.server_token

    def auth(request: Request) -> None:
        if token is None:
            return
        given = request.headers.get("authorization", "").removeprefix("Bearer ").strip()
        if not secrets.compare_digest(given, token):
            raise HTTPException(401, "missing or wrong bearer token")

    async def run(raw: dict[str, Any], policy: RoutePolicy | None) -> JSONResponse:
        try:
            req = engine.parse_request(raw)
        except (ValidationError, ValueError) as exc:
            return JSONResponse({"ok": False, "error": {"code": "invalid_input", "message": str(exc)[:1000]}}, 400)
        env = await engine.run(req, policy)
        status = 200 if env.ok else STATUS.get(env.error.code, 500)
        return JSONResponse(env.model_dump(mode="json"), status)

    guarded = [Depends(auth)]

    dashboard = files("freescraperapi.web").joinpath("dashboard.html").read_text(encoding="utf-8")

    @app.get("/", include_in_schema=False)
    async def index() -> HTMLResponse:
        return HTMLResponse(dashboard, headers={"Cache-Control": "no-store"})

    @app.get("/health")
    async def health() -> dict:
        return {"ok": True, "providers": len(engine.providers)}

    @app.post("/v1/run", dependencies=guarded)
    async def run_any(body: RunBody) -> JSONResponse:
        return await run(body.request, body.policy)

    for task in ("extract", "search", "social"):
        def make(task: str):
            async def endpoint(request: Request) -> JSONResponse:
                try:
                    raw = await request.json()
                    if not isinstance(raw, dict):
                        raise ValueError("body must be a JSON object")
                    policy = raw.pop("policy", None)
                    policy = RoutePolicy.model_validate(policy) if policy else None
                except (ValueError, ValidationError) as exc:
                    return JSONResponse({"ok": False, "error": {"code": "invalid_input", "message": str(exc)[:1000]}}, 400)
                return await run({**raw, "task": task}, policy)
            return endpoint
        app.add_api_route(f"/v1/{task}", make(task), methods=["POST"], dependencies=guarded)

    @app.post("/v1/route", dependencies=guarded)
    async def route(body: RunBody) -> list[Candidate]:
        try:
            return engine.route(engine.parse_request(body.request), body.policy)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(400, str(exc)[:1000]) from exc

    @app.get("/v1/providers", dependencies=guarded)
    async def providers() -> list[ProviderStatus]:
        return engine.status()

    @app.get("/v1/quota", dependencies=guarded)
    async def quota() -> list[LimitStatus]:
        return engine.quota()

    @app.post("/v1/quota/sync", dependencies=guarded)
    async def sync() -> dict[str, str]:
        return await engine.sync_quota()

    @app.get("/v1/requests", dependencies=guarded)
    async def requests(limit: int = 100) -> list[dict]:
        return engine.recent(max(1, min(limit, 500)))

    @app.put("/v1/keys/{provider_id}", dependencies=guarded)
    async def put_key(provider_id: str, body: KeyBody) -> dict[str, str]:
        if provider_id not in engine.providers:
            raise HTTPException(404, f"unknown provider {provider_id}")
        if not body.key.strip():
            raise HTTPException(400, "empty key")
        keys.store(provider_id, body.key.strip())
        engine.store.clear_cooldown(provider_id)
        result = await engine.sync_quota(only=provider_id)
        return {"provider": provider_id, "key": keys.mask(body.key.strip()),
                "check": result.get(provider_id, "stored (no free check endpoint)")}

    @app.delete("/v1/keys/{provider_id}", dependencies=guarded)
    async def delete_key(provider_id: str) -> dict[str, str | None]:
        if provider_id not in engine.providers:
            raise HTTPException(404, f"unknown provider {provider_id}")
        keys.delete(provider_id)
        left = keys.lookup(engine.providers[provider_id].spec)
        return {"provider": provider_id, "still_set_by": left[1] if left else None}

    return app
