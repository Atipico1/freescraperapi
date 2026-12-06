<div align="center">

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/banner.en.png" alt="FreeScraperAPI: a social media scraper that runs on the free tiers of your own API keys" width="100%">

<h3>Scrape Instagram, TikTok, YouTube, X and Bluesky with the free tiers of your own API keys.</h3>

Profiles, posts, comments and video transcripts from one command, one API or your AI agent.<br>
Add the keys you have and every request goes to the provider that fits, fails over when one is blocked,<br>
and a local ledger keeps each free tier from being overrun. Web page extraction and web search come along as extras.

![Python](https://img.shields.io/badge/python-3.12%2B-1b6c80?logo=python&logoColor=white)
![Providers](https://img.shields.io/badge/providers-43-1b6c80)
![Verified live](https://img.shields.io/badge/verified%20live-31-1e7b4f)
![Free value](https://img.shields.io/badge/free%20value-~%2449%2Fmonth-1e7b4f)
![MCP](https://img.shields.io/badge/MCP-server-1b6c80)
![License](https://img.shields.io/badge/license-MIT-1b6c80)

**English** · [한국어](https://github.com/Atipico1/freescraperapi/blob/main/README.ko.md)

[What it does](#what-it-does) · [Quick start](#quick-start) · [What it is worth](#what-it-is-worth) · [Providers](#providers) · [Four ways to use it](#four-ways-to-use-it) · [How it works](#how-it-works) · [FAQ](#faq)

</div>

## What it does

You want public social data: a creator's profile and follower count, their recent posts, the comments under a video, the transcript of a YouTube video. Each platform has several scraper APIs, each with a small free tier, a different request format and different reset rules.

FreeScraperAPI puts them behind one request:

```bash
fsa social instagram profile natgeo           # profile, followers, bio (needs a social key)
fsa social tiktok posts khaby.lame --limit 10
fsa social youtube transcript https://youtu.be/jNQXAC9IVRw
fsa social x posts github
fsa social bluesky posts bsky.app            # works with no key at all
```

| Platform | What you can fetch |
| --- | --- |
| Instagram | profile, posts, single post, comments, search |
| TikTok | profile, posts, single post, comments, search |
| YouTube | channel and video data, comments, search, **transcripts** |
| X | profile, posts, single post, comments, search |
| Bluesky | profile, posts, single post, comments (no key needed) |
| Facebook, Threads | transcripts and single posts, plus Threads profile and posts |

It is for developers, analysts and agent builders who want social data for a project and do not want to pay for a scraping subscription yet. You bring your own keys. The tool picks the provider with the most free quota left and the best record for that platform, moves on to the next one when a provider is rate limited or empty, and never spends real money unless you allow it. The full list of who supports what is in [docs/PROVIDERS.md](https://github.com/Atipico1/freescraperapi/blob/main/docs/PROVIDERS.md).

Extracting a web page as markdown (26 providers) and web search (25 providers) use the same router, same keys and same ledger.

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/dashboard-route.png" alt="Dashboard: the providers ranked for an Instagram profile request, with the reasons the others were skipped" width="100%">

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It fetches a matching Python by itself.

```bash
# try it: no install, no key
uvx freescraperapi social bluesky profile bsky.app

# install, then add a few free keys (Instagram, TikTok, YouTube, X and search need at least one)
uv tool install freescraperapi        # or: pipx install freescraperapi
fsa init

# if `fsa` is not found: uv tool update-shell

# connect your agent
claude mcp add --scope user freescraperapi -- fsa mcp
```

For Cursor and other MCP clients, add this to the client's MCP config (`~/.cursor/mcp.json` in Cursor). It needs no prior install:

```json
{ "mcpServers": { "freescraperapi": { "command": "uvx", "args": ["freescraperapi", "mcp"] } } }
```

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/demo.gif" alt="Terminal demo: a keyless Bluesky profile, an Instagram profile and a YouTube transcript routed to providers, the dry-run ranking and the MCP one-liner" width="100%">

## What you get without a key, and with a few

| Keys added | Social data | Extract a page | Web search |
| --- | --- | --- | --- |
| none | Bluesky | Jina Reader (20/min) | not available |
| `fsa init` (five free signups) | plus Supadata (YouTube transcripts, TikTok, Instagram, X, Facebook posts) | Tavily, Firecrawl, Keenable, Linkup | Tavily, Firecrawl, Keenable, Linkup |
| `fsa keys setup` (everything) | 12 providers | 26 providers | 25 providers |

## What it is worth

**With the keys added you get about $49 of paid-equivalent usage a month for free.** That is the sum of each provider's monthly free allowance at its own pay-as-you-go price, counting only providers called live with a real key and routed in the default free-only mode. It is the cost of the same calls if you bought them, not cash saved.

| Basis | Per month |
| --- | ---: |
| Verified live, default routing | **about $49** |
| Social providers verified live (Scrape.ly, ToolzerHub, Supadata), plus unlimited Bluesky | about $6 |
| Social providers not yet verified (API Direct, Apify) | up to $41 more |
| Adding Keenable's 100,000 requests at its list price | up to $400 more |

The free social tiers are small. What this tool adds is that all of them stay under their limits and cover each other when one is blocked. Prices are from each provider's public pricing page in December 2026 and change. The per-provider table, the unit prices and what is an estimate are in [docs/FREE_TIER_VALUE.md](https://github.com/Atipico1/freescraperapi/blob/main/docs/FREE_TIER_VALUE.md).

## Four ways to use it

### CLI

```bash
fsa extract https://peps.python.org/pep-0020/
fsa search "llm routers" --limit 5 --strategy quality
fsa social youtube transcript https://youtu.be/jNQXAC9IVRw      # needs a social key, e.g. supadata
fsa search "llm routers" --dry-run        # ranking and skip reasons, calls nothing
fsa search "llm routers" --full           # which provider answered, usage, attempts
fsa quota --sync                          # match the ledger to what providers report
fsa providers --task search
fsa keys set tavily                       # also: keys list, keys rm
```

### HTTP API and dashboard

```bash
fsa serve --open                          # http://127.0.0.1:8787, OpenAPI docs at /docs
```

```bash
curl -X POST localhost:8787/v1/social -H 'content-type: application/json' \
  -d '{"platform": "bluesky", "operation": "profile", "target": "bsky.app"}'
```

| Route | What it does |
| --- | --- |
| `POST /v1/extract`, `/v1/search`, `/v1/social` | request fields plus an optional `policy` |
| `POST /v1/run` | `{"request": {...}, "policy": {...}}` |
| `POST /v1/route` | ranking only, calls nothing |
| `GET /v1/providers`, `GET /v1/quota`, `POST /v1/quota/sync` | status and remaining quota |
| `GET /v1/requests` | recent requests |
| `PUT`, `DELETE /v1/keys/{id}` | store or remove a key |

Every answer has the same shape: `{ok, data, meta: {request_id, provider, usage, cost_usd, cached, attempts, plan}, error}`. `policy` takes `provider`, `allow`, `deny`, `strategy`, `spend`, `max_cost_usd`, `deadline_ms`, `max_attempts`, `use_cache` and `explain`. Listening beyond localhost requires a token:

```bash
FSA_SERVER_TOKEN=$(openssl rand -hex 16) fsa serve --host 0.0.0.0
```

### MCP

Four tools: `web_extract`, `web_search`, `social_fetch`, `provider_quota`. They use the same keys and ledger as the CLI.

```bash
claude mcp add --scope user freescraperapi -- uvx freescraperapi mcp
```

### Python SDK

```bash
uv add freescraperapi      # or: pip install freescraperapi
```

```python
from freescraperapi import Client

with Client() as fsa:                                    # runs in this process
    page = fsa.extract("https://peps.python.org/pep-0020/")
    print(page.meta.provider, page.data.content[:200])
    posts = fsa.social("bluesky", "posts", "bsky.app", limit=5)
    more = fsa.social("bluesky", "posts", "bsky.app", limit=5, cursor=posts.data.next_cursor)
    hits = fsa.search("llm routers", limit=5, strategy="cheapest")
    if not hits.ok:                                      # failures come back as data, not exceptions
        print(hits.error.code, hits.error.message)

with Client(base_url="http://127.0.0.1:8787") as fsa:    # or talk to a running `fsa serve`
    print(fsa.quota())
```

`AsyncClient` is the async version.

## Why it exists

Most social data, scraping and search APIs have a free tier: 1,000 credits a month, 10,000 units a day, $5 on signup. Each is small. Stacked, they cover a personal project or an agent. Stacking by hand means a different request format per provider, different reset rules, and some tiers that block when they run out while others start billing.

- **Quota ledger.** Quota is reserved before a call and settled with the real usage after. Several processes can share one ledger without spending the same credit twice.
- **Task-aware routing.** Quality, recent success rate, remaining quota and quota about to expire all count.
- **Real money is off by default.** Only free tiers are used. Paid use needs `spend = "allow_paid"` and stays under your monthly cap.

## How it works

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/routing.en.svg" alt="One request through the router" width="100%">

1. **Filter.** Providers that cannot do the task, have no key, are cooling down, lack quota or would need spend you did not allow are dropped.
2. **Rank.** `balanced` (default), `cheapest`, `quality` or `fastest`.
3. **Fail over.** Quota exhaustion, rate limits, transient errors, empty results and rejected keys move on to the next provider. A missing target or bad input is returned at once.

State lives in `~/.freescraperapi/state.db` (SQLite). Local and private addresses are refused before extraction. Identical requests are cached (extract 30 min, search 10 min, social 5 min). Social page cursors stay with the provider that issued them.

## Dashboard

`fsa serve --open` shows what is left of each free tier, when it resets, which provider answered each request and why the others were skipped. The interface is in English; switch to Korean with the language link at the bottom of the sidebar. The screenshots use demo data.

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/dashboard-overview.png" alt="Dashboard: remaining free quota per provider" width="100%">

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/dashboard-activity.png" alt="Dashboard: the request log with the provider that answered each social request" width="100%">

## Providers

43 providers: 12 for social data, 26 for page extraction, 25 for search. 31 were called with a real key on 5 December 2026.

| Kind | Providers (✅ called live with a real key) |
| --- | --- |
| Social | ✅ Bluesky (no key), ✅ Supadata, ✅ Scrape.ly, ✅ ToolzerHub, ✅ SociaVault, ✅ TikHub, API Direct, Apify, EnsembleData, SocialData.tools, YouTube Data API |
| Extract and search | ✅ Tavily, ✅ Firecrawl, ✅ Exa, ✅ Keenable, ✅ Linkup, ✅ Parallel, ✅ Decodo, ✅ Nimble, ✅ Jina Reader (no key), ✅ Browserbase, ✅ Zyte and more |

**The full list is in [docs/PROVIDERS.md](https://github.com/Atipico1/freescraperapi/blob/main/docs/PROVIDERS.md)** with each provider's platforms and features, free tier, whether signup needed a card, a signup link and its verification status ([한국어](https://github.com/Atipico1/freescraperapi/blob/main/docs/PROVIDERS.ko.md)). It is generated from the code.

| Provider | Extra setting |
| --- | --- |
| Cloudflare | environment variable `CLOUDFLARE_ACCOUNT_ID` |
| Bright Data | `BRIGHTDATA_UNLOCKER_ZONE`, `BRIGHTDATA_SERP_ZONE` (defaults `web_unlocker1`, `mcp_serp`) |
| Oxylabs | the key is `username:password` |
| DataForSEO | the key is `login:password` |

## Keys and configuration

A key is looked up in `FSA_<ID>_API_KEY`, then the provider's usual variable (such as `TAVILY_API_KEY`), then the OS keychain, then `~/.freescraperapi/keys.json`. The file is only used where there is no keychain (Linux servers, containers) and is readable by its owner only. See [.env.example](https://github.com/Atipico1/freescraperapi/blob/main/.env.example) for the variable names.

`~/.freescraperapi/config.toml` is created on first run (`FSA_HOME` moves it):

```toml
[routing]
strategy = "balanced"
spend = "free_only"          # free_only | allow_signup_credit | allow_paid

[budget]
paid_usd_per_month = 0       # cap on real money when spend = allow_paid

[providers.firecrawl]
boost = 0.2                  # ranking bonus; enabled = false turns a provider off
```

## FAQ

**Is it free?** The router is MIT licensed. What you can call for free is whatever each provider's free tier gives your own account.

**Search says `no_route`.** No keyless provider does web search. Run `fsa init`. A provider that only offers a signup credit is used with `--spend allow_signup_credit`.

**A keyless extract was refused.** Jina sometimes blocks a domain for anonymous callers for a while. Try another page, or add any extract key.

**Can I add several accounts for one provider?** No. One key per provider, on purpose.

## Limitations

- "Verified" covers some tasks of a provider, not all of them.
- Bright Data, API Direct, Hyperbrowser and Oxylabs are left out of the default `free_only` routing because they may bill, or give no free allowance by themselves. Use `--spend allow_paid`.
- Monocrawl's site and API were gone on 5 December 2026, so it is never called.
- Free tiers and prices follow the official docs as of December 2026. If a provider changes them, edit the `spec` in `src/freescraperapi/providers/<id>.py`.
- You are responsible for following each provider's terms. The tool uses your keys on your machine.

## Contributing

```bash
git clone https://github.com/Atipico1/freescraperapi.git && cd freescraperapi
uv sync && uv run pytest        # no keys or network needed
```

One provider is one file in `src/freescraperapi/providers/`: fill in `spec`, implement `estimate`, `call` and optionally `fetch_quota`, and the registry finds it. If you verify an adapter with a real key, add a test shaped like the response, with keys and personal data removed. Never paste a key into an issue or a commit. Features for farming several accounts are not accepted.

The landing page is built with `uv run python site/build.py`, the provider docs with `uv run python site/providers_doc.py`, the demo GIF with `python3 docs/assets/src/demo.py`.

Design notes (Korean): [DESIGN.md](https://github.com/Atipico1/freescraperapi/blob/main/docs/DESIGN.md).

## License

[MIT](https://github.com/Atipico1/freescraperapi/blob/main/LICENSE)
