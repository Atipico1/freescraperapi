"""MCP server (`fsa mcp`, stdio)."""

from __future__ import annotations

from typing import Any, Literal

from mcp.server.mcpserver import MCPServer

from freescraperapi.engine import Engine
from freescraperapi.types import Platform, RoutePolicy, SocialOp, Spend, Strategy


def create_server(engine: Engine) -> MCPServer:
    server = MCPServer(
        name="freescraperapi",
        instructions=(
            "Web extract, web search and public social data routed across the user's own API keys, "
            "staying inside each provider's free quota by default. Check provider_quota before bulk work."
        ),
    )

    def policy(strategy: Strategy | None, spend: Spend | None, provider: str | None) -> RoutePolicy:
        fields = {k: v for k, v in {"strategy": strategy, "spend": spend, "provider": provider}.items() if v}
        return RoutePolicy(**fields)

    def out(env) -> dict[str, Any]:
        return env.model_dump(mode="json", exclude_none=True)

    @server.tool(description="Fetch one public URL and return its main content as markdown, text or html.")
    async def web_extract(url: str, format: Literal["markdown", "text", "html"] = "markdown",
                          render_js: bool = False, strategy: Strategy | None = None,
                          spend: Spend | None = None, provider: str | None = None) -> dict[str, Any]:
        return out(await engine.extract(url, policy(strategy, spend, provider), format=format, render_js=render_js))

    @server.tool(description="Web search. Returns titles, URLs and snippets.")
    async def web_search(query: str, limit: int = 10, country: str | None = None,
                         freshness: Literal["day", "week", "month", "year"] | None = None,
                         strategy: Strategy | None = None, spend: Spend | None = None,
                         provider: str | None = None) -> dict[str, Any]:
        return out(await engine.search(query, policy(strategy, spend, provider), limit=limit,
                                       country=country, freshness=freshness))

    @server.tool(description=(
        "Public social data. operation: profile (target=handle), posts (handle), post (url or id), "
        "comments (url or id), search (query), transcript (video url). Pass next_cursor back as cursor."))
    async def social_fetch(platform: Platform, operation: SocialOp, target: str, limit: int = 20,
                           cursor: str | None = None, lang: str | None = None,
                           strategy: Strategy | None = None, spend: Spend | None = None,
                           provider: str | None = None) -> dict[str, Any]:
        return out(await engine.social(platform, operation, target, policy(strategy, spend, provider),
                                       limit=limit, cursor=cursor, lang=lang))

    @server.tool(description="Remaining free quota per provider and limit, with reset times.")
    async def provider_quota(sync: bool = False) -> list[dict[str, Any]]:
        if sync:
            await engine.sync_quota()
        return [q.model_dump(mode="json") for q in engine.quota()]

    return server
