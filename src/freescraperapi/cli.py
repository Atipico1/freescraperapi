"""`fsa` command line."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys
from decimal import Decimal
from importlib.metadata import version
from typing import Any

from freescraperapi import keys
from freescraperapi.config import default_home, load
from freescraperapi.engine import Engine
from freescraperapi.sdk import AsyncClient
from freescraperapi.types import RoutePolicy


INSTALL = "freescraperapi"
MCP_COMMAND = f"claude mcp add --scope user freescraperapi -- uvx {INSTALL} mcp"
STARTERS = ("tavily", "firecrawl", "keenable", "linkup", "supadata")  # free monthly allowance, so usable by default
GUIDE = """FreeScraperAPI: one router for the free tiers of web extract, search and social data APIs.

Running through uvx? Install the short `fsa` command first:  uv tool install freescraperapi

Works now, without a key:
  fsa extract https://peps.python.org/pep-0020/
  fsa social bluesky posts bsky.app --limit 5

Add free keys (needed for search):
  fsa init

Connect an agent (MCP), run the HTTP API and dashboard, or list every command:
  {mcp}
  fsa serve --open
  fsa --help"""


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.handler is None:
        print(GUIDE.format(mcp=MCP_COMMAND))
        return 0
    return args.handler(args) or 0


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="fsa", description="Route scraping requests across your free API quotas.")
    p.add_argument("--version", action="version", version=f"freescraperapi {version('freescraperapi')}")
    p.set_defaults(handler=None)
    sub = p.add_subparsers(metavar="command")

    init = sub.add_parser("init", help="first run: add a few free keys, then see how to connect your tools")
    init.add_argument("--no-open", action="store_true", help="print the URLs instead of opening a browser")
    init.set_defaults(handler=_init)

    ex = _task(sub, "extract", "fetch one URL as markdown/text/html")
    ex.add_argument("url")
    ex.add_argument("--format", choices=["markdown", "text", "html"], default="markdown")
    ex.add_argument("--render-js", action="store_true")

    se = _task(sub, "search", "web search")
    se.add_argument("query")
    se.add_argument("--limit", type=int, default=10)
    se.add_argument("--country")
    se.add_argument("--freshness", choices=["day", "week", "month", "year"])

    so = _task(sub, "social", "public social data")
    so.add_argument("platform")
    so.add_argument("operation", choices=["profile", "posts", "post", "comments", "search", "transcript"])
    so.add_argument("target")
    so.add_argument("--limit", type=int, default=20)
    so.add_argument("--cursor")
    so.add_argument("--lang")

    pr = sub.add_parser("providers", help="list providers, keys and health")
    pr.add_argument("--json", action="store_true")
    pr.add_argument("--task", choices=["extract", "search", "social"])
    _remote(pr)
    pr.set_defaults(handler=_providers)

    qu = sub.add_parser("quota", help="remaining free quota per provider")
    qu.add_argument("--sync", action="store_true", help="ask providers for their real remaining quota first")
    qu.add_argument("--json", action="store_true")
    _remote(qu)
    qu.set_defaults(handler=_quota)

    ke = sub.add_parser("keys", help="manage API keys (OS keychain, or a private file without one)")
    ks = ke.add_subparsers(required=True, metavar="action")
    kset = ks.add_parser("set", help="store a key (prompted if omitted)")
    kset.add_argument("provider")
    kset.add_argument("key", nargs="?")
    kset.set_defaults(handler=_keys_set)
    krm = ks.add_parser("rm", help="remove a stored key")
    krm.add_argument("provider")
    krm.set_defaults(handler=lambda a: keys.delete(a.provider) or print(f"removed {a.provider}"))
    kls = ks.add_parser("list", help="which providers have a key and where it comes from")
    kls.set_defaults(handler=_keys_list)
    ksu = ks.add_parser("setup", help="walk through getting keys: opens each signup page, stores and checks the key")
    ksu.add_argument("providers", nargs="*", help="default: every provider that still needs a key")
    ksu.add_argument("--no-open", action="store_true", help="print the URLs instead of opening a browser")
    ksu.set_defaults(handler=_keys_setup)

    sv = sub.add_parser("serve", help="run the HTTP API")
    sv.add_argument("--host", default="127.0.0.1")
    sv.add_argument("--port", type=int, default=8787)
    sv.add_argument("--open", action="store_true", help="open the dashboard in a browser")
    sv.set_defaults(handler=_serve)

    mc = sub.add_parser("mcp", help="run the MCP server on stdio")
    mc.set_defaults(handler=_mcp)

    cf = sub.add_parser("config", help="print config and state paths")
    cf.set_defaults(handler=lambda a: print(json.dumps({"home": str(default_home()),
                                                        "config": str(default_home() / "config.toml")})))
    return p


def _task(sub, name: str, help: str) -> argparse.ArgumentParser:
    p = sub.add_parser(name, help=help)
    g = p.add_argument_group("routing")
    g.add_argument("--provider", help="use only this provider")
    g.add_argument("--strategy", choices=["balanced", "cheapest", "quality", "fastest"])
    g.add_argument("--spend", choices=["free_only", "allow_signup_credit", "allow_paid"])
    g.add_argument("--max-cost", type=Decimal, help="max real USD for this request")
    g.add_argument("--deny", action="append", default=[])
    g.add_argument("--attempts", type=int)
    g.add_argument("--deadline", type=int, help="milliseconds")
    g.add_argument("--no-cache", action="store_true")
    g.add_argument("--dry-run", action="store_true", help="show the ranked providers without calling any")
    p.add_argument("--full", action="store_true", help="print the whole envelope (meta, usage, attempts)")
    _remote(p)
    p.set_defaults(handler=_run, task=name)
    return p


def _remote(p: argparse.ArgumentParser) -> None:
    p.add_argument("--remote", default=os.environ.get("FSA_REMOTE"), help="base URL of a running `fsa serve`")
    p.add_argument("--token", default=os.environ.get("FSA_SERVER_TOKEN"))


def _client(args) -> AsyncClient:
    return AsyncClient(base_url=args.remote, token=args.token)


def _policy(args) -> RoutePolicy:
    fields: dict[str, Any] = {
        "provider": args.provider, "strategy": args.strategy, "spend": args.spend,
        "max_cost_usd": args.max_cost, "max_attempts": args.attempts, "deadline_ms": args.deadline,
    }
    fields = {k: v for k, v in fields.items() if v is not None}
    if args.deny:
        fields["deny"] = args.deny
    if args.no_cache:
        fields["use_cache"] = False
    if args.full:
        fields["explain"] = True
    return RoutePolicy(**fields)


def _request(args) -> dict[str, Any]:
    names = {"extract": ("url", "format", "render_js"), "search": ("query", "limit", "country", "freshness"),
             "social": ("platform", "operation", "target", "limit", "cursor", "lang")}[args.task]
    fields = {n: getattr(args, n) for n in names if getattr(args, n) is not None}
    return {"task": args.task, **fields}


def _run(args) -> int:
    async def go() -> int:
        async with _client(args) as client:
            if args.dry_run:
                plan = await client.route(_request(args), _policy(args))
                _table([c.model_dump(mode="json") for c in plan], ["provider", "eligible", "score", "cost_usd", "reason"])
                return 0
            env = await client.run(_request(args), _policy(args))
        if not env.ok:
            print(json.dumps(env.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=2), file=sys.stderr)
            if env.error and env.error.code == "no_route" and "no API key" in env.error.message:
                print("hint: `fsa init` adds free keys; `--dry-run` shows why each provider was skipped", file=sys.stderr)
            return 1
        body = env if args.full else env.data
        print(json.dumps(body.model_dump(mode="json", exclude_none=True), ensure_ascii=False, indent=2))
        return 0
    return asyncio.run(go())


def _providers(args) -> int:
    async def go():
        async with _client(args) as client:
            return await client.providers()
    rows = asyncio.run(go())
    if args.task:
        rows = [r for r in rows if args.task in r.tasks]
    if args.json:
        print(json.dumps([r.model_dump(mode="json") for r in rows], ensure_ascii=False, indent=2))
        return 0
    _table([{
        "id": r.id, "tasks": ",".join(r.tasks), "key": r.key or ("not needed" if not r.needs_key else "-"),
        "ready": "yes" if (r.key or not r.needs_key) and r.enabled and not r.cooldown else "no",
        "free": _free(r),
        "verified": "yes" if r.verified else "no",
    } for r in rows], ["id", "tasks", "ready", "key", "free", "verified"])
    return 0


def _free(r) -> str:
    free = [f"{l.limit_id} {_n(l.remaining)}/{_n(l.cap)} {l.period}" for l in r.limits
            if l.spend != "paid" and l.period not in ("minute", "hour")]
    if not free:
        return "paid only" if any(l.spend == "paid" for l in r.limits) else "rate limit only"
    return "; ".join(free[:2]) + (f"; +{len(free) - 2} more" if len(free) > 2 else "")


def _quota(args) -> int:
    async def go():
        async with _client(args) as client:
            synced = await client.sync_quota() if args.sync else {}
            return synced, await client.quota()
    synced, rows = asyncio.run(go())
    for provider, result in synced.items():
        print(f"synced {provider}: {result}", file=sys.stderr)
    if args.json:
        print(json.dumps([r.model_dump(mode="json") for r in rows], ensure_ascii=False, indent=2))
        return 0
    _table([{
        "provider": r.provider, "limit": r.limit_id, "spend": r.spend,
        "remaining": f"{_n(r.remaining)} / {_n(r.cap)} {r.unit}",
        "resets": r.resets_at.strftime("%Y-%m-%d %H:%M") + "Z" if r.resets_at else "never",
    } for r in rows], ["provider", "limit", "spend", "remaining", "resets"])
    return 0


def _keys_set(args) -> int:
    key = args.key or getpass.getpass(f"{args.provider} API key: ")
    if not key.strip():
        print("empty key", file=sys.stderr)
        return 1
    where = keys.store(args.provider, key.strip())
    print(f"stored {args.provider} key {keys.mask(key.strip())} in {where}")
    return 0


def _keys_list(args) -> int:
    from freescraperapi import registry
    rows = []
    for pid, provider in registry.load().items():
        found = keys.lookup(provider.spec)
        rows.append({"provider": pid, "needs_key": provider.spec.needs_key, "source": found[1] if found else "-",
                     "env": keys.env_name(pid), "get_key": provider.spec.key_url or provider.spec.signup_url or ""})
    _table(rows, ["provider", "needs_key", "source", "env", "get_key"])
    return 0


def _keys_setup(args) -> int:
    from freescraperapi import registry
    providers = registry.load()
    todo = args.providers or [pid for pid, p in providers.items() if p.spec.needs_key and not p.spec.retired
                              and not keys.lookup(p.spec)]
    _collect_keys(providers, todo, open_browser=not args.no_open)
    return 0


def _init(args) -> int:
    from freescraperapi import registry
    providers = registry.load()
    have = [pid for pid, p in providers.items() if p.spec.needs_key and keys.lookup(p.spec)]
    todo = [pid for pid in STARTERS if pid not in have]
    print("Without a key you already have: jina (extract), bluesky (social).")
    if have:
        print(f"Keys found: {', '.join(have)}")
    if todo:
        print(f"{len(todo)} providers worth adding next. Each has a free tier; press Enter to skip any of them.")
        _collect_keys(providers, todo, open_browser=not args.no_open)
    print(f"""
Try it:
  fsa search "model context protocol" --limit 3
  fsa serve --open                      # dashboard and HTTP API on http://127.0.0.1:8787
Claude Code:
  {MCP_COMMAND}
Every other provider: fsa keys setup
No `fsa` command (you ran this through uvx)? uv tool install {INSTALL}""")
    return 0


def _collect_keys(providers, ids: list[str], *, open_browser: bool) -> None:
    import webbrowser

    from freescraperapi.providers.base import CallContext, ProviderError
    import httpx

    for pid in ids:
        provider = providers.get(pid)
        if provider is None:
            print(f"unknown provider {pid}", file=sys.stderr)
            continue
        spec = provider.spec
        url = spec.key_url or spec.signup_url or spec.docs_url
        tasks = ", ".join(sorted(spec.tasks))
        print(f"\n{spec.name} ({pid}, {tasks}): sign in with your own account, then copy the API key.\n  {url}")
        if url and open_browser:
            webbrowser.open(url)
        try:
            key = getpass.getpass("  paste key (empty to skip): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nstopped; run it again any time")
            return
        if not key:
            continue
        where = keys.store(pid, key)

        async def check():
            async with httpx.AsyncClient() as http:
                return await provider.fetch_quota(CallContext(http=http, api_key=key, timeout_s=20))
        try:
            snap = asyncio.run(check())
            note = "key works, remaining " + ", ".join(f"{k} {_n(v)}" for k, v in snap.remaining.items()) if snap \
                else "stored (this provider has no free way to check a key)"
        except ProviderError as exc:
            note = f"stored, but the check failed: {exc.kind}"
        print(f"  {keys.mask(key)} saved in {where}: {note}")
        if any(lim.spend == "signup_credit" for lim in spec.limits):
            print("  this one is a signup credit: it is used with --spend allow_signup_credit (or in config.toml)")


def _serve(args) -> int:
    import uvicorn

    from freescraperapi.server import create_app
    engine = Engine.open()
    if args.host not in ("127.0.0.1", "localhost", "::1") and not engine.config.server_token:
        print("refusing to listen beyond localhost without [server] token or FSA_SERVER_TOKEN", file=sys.stderr)
        return 2
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    url = f"http://{shown}:{args.port}/"
    if engine.config.server_token:
        url += "?token=" + engine.config.server_token  # like Jupyter: the link logs the browser in once
    print(f"dashboard: {url}", file=sys.stderr, flush=True)
    if args.open:
        import threading
        import webbrowser
        threading.Timer(1.0, webbrowser.open, (url,)).start()
    uvicorn.run(create_app(engine), host=args.host, port=args.port, log_level="info")
    return 0


def _mcp(args) -> int:
    from freescraperapi.mcp_server import create_server
    create_server(Engine(load())).run("stdio")
    return 0


def _n(value: Decimal | None) -> str:
    if value is None or not value.is_finite():
        return "∞"
    return f"{value.normalize():f}" if value == value.to_integral() else f"{value:.4f}".rstrip("0")


def _table(rows: list[dict[str, Any]], cols: list[str]) -> None:
    if not rows:
        print("(none)")
        return
    text = [[str(r.get(c, "") if r.get(c) is not None else "") for c in cols] for r in rows]
    widths = [max(len(c), *(len(t[i]) for t in text)) for i, c in enumerate(cols)]
    print("  ".join(c.ljust(w) for c, w in zip(cols, widths)))
    for t in text:
        print("  ".join(v.ljust(w) for v, w in zip(t, widths)))


if __name__ == "__main__":
    raise SystemExit(main())
