<div align="center">

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/banner.en.png" alt="FreeScraperAPI: one router for the free tiers of web extract, search and social data APIs" width="100%">

<h3>43 scraping, search and social data APIs. One request format. Their free tiers, kept under the limit.</h3>

Add the API keys you have. Each request goes to the provider that fits the task, fails over when one is blocked,<br>
and a local ledger keeps every free tier from being overrun. CLI, HTTP API, MCP server and Python SDK share one core.

![Python](https://img.shields.io/badge/python-3.12%2B-1b6c80?logo=python&logoColor=white)
![Providers](https://img.shields.io/badge/providers-43-1b6c80)
![Verified live](https://img.shields.io/badge/verified%20live-31-1e7b4f)
![MCP](https://img.shields.io/badge/MCP-server-1b6c80)
![License](https://img.shields.io/badge/license-MIT-1b6c80)

**English** · [한국어](https://github.com/Atipico1/freescraperapi/blob/main/README.ko.md)

[Quick start](#quick-start) · [Four ways to use it](#four-ways-to-use-it) · [Providers](#providers) · [How it works](#how-it-works) · [FAQ](#faq)

</div>

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/). It fetches a matching Python by itself.

```bash
# try it: no install, no key
uvx --from git+https://github.com/Atipico1/freescraperapi fsa social bluesky posts bsky.app --limit 3

# install, then add a few free keys (search needs at least one)
uv tool install git+https://github.com/Atipico1/freescraperapi        # or: pipx install git+https://github.com/Atipico1/freescraperapi
fsa init

# if `fsa` is not found: uv tool update-shell

# connect your agent
claude mcp add --scope user freescraperapi -- fsa mcp
```

For Cursor and other MCP clients, add this to the client's MCP config (`~/.cursor/mcp.json` in Cursor). It needs no prior install:

```json
{ "mcpServers": { "freescraperapi": { "command": "uvx", "args": ["--from", "git+https://github.com/Atipico1/freescraperapi", "fsa", "mcp"] } } }
```

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/demo.gif" alt="Terminal demo: keyless extract, search routed to a provider, the dry-run ranking and the MCP one-liner" width="100%">

## What you get without a key, and with a few

| Keys added | Extract a page | Web search | Social data |
| --- | --- | --- | --- |
| none | Jina Reader (20/min) | not available | Bluesky |
| `fsa init` (five free signups) | Tavily, Firecrawl, Keenable, Linkup | Tavily, Firecrawl, Keenable, Linkup | plus Supadata (YouTube, TikTok, Instagram, X, Facebook) |
| `fsa keys setup` (everything) | 26 providers | 25 providers | 12 providers |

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
claude mcp add --scope user freescraperapi -- uvx --from git+https://github.com/Atipico1/freescraperapi fsa mcp
```

### Python SDK

```bash
uv add git+https://github.com/Atipico1/freescraperapi      # or: pip install git+https://github.com/Atipico1/freescraperapi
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

Most scraping, search and social data APIs have a free tier: 1,000 credits a month, 10,000 units a day, $5 on signup. Each is small. Stacked, they cover a personal project or an agent. Stacking by hand means a different request format per provider, different reset rules, and some tiers that block when they run out while others start billing.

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

`fsa serve` also serves a dashboard (the interface is in Korean for now).

<img src="https://raw.githubusercontent.com/Atipico1/freescraperapi/main/docs/assets/dashboard-overview.png" alt="Dashboard: remaining free quota per provider" width="100%">

## Providers

26 for extract, 25 for search, 12 for social data. **✓** means the adapter was called with a real key on 5 December 2026; the others are tested against the official docs and recorded responses.

<details>
<summary><b>All 43</b></summary>

| Provider | id | Tasks | Free tier | Key | Verified |
| --- | --- | --- | --- | --- | :---: |
| API Direct | `api_direct` | social (instagram, threads, tiktok, x) | 50 requests/month per endpoint | yes |  |
| Apify | `apify` | social (instagram, tiktok, x, youtube) | $5/month | yes |  |
| Bluesky public AppView | `bluesky` | social (bluesky) | unlimited · 300/min | not needed | ✓ |
| Brave Search API | `brave` | search | 1,000 requests/month | yes |  |
| Bright Data | `brightdata` | extract, search | 5,000 requests/month | yes | ✓ |
| Browserbase | `browserbase` | extract, search | 1,000 requests/month · 300/min | yes | ✓ |
| cloro | `cloro` | search | 500 credits/month | yes | ✓ |
| Cloudflare Browser Rendering | `cloudflare` | extract | 600 s/day · 6/min | yes | ✓ |
| DataForSEO | `dataforseo` | search | $1 signup credit | yes |  |
| Decodo Web Data API | `decodo` | extract, search | 10,000 requests/month | yes | ✓ |
| EnsembleData | `ensembledata` | social (tiktok, x) | 50 units/day | yes |  |
| Exa | `exa` | extract, search | $10/month | yes | ✓ |
| Firecrawl | `firecrawl` | extract, search | 1,000 credits/month · 10/min | yes | ✓ |
| Geonode Scraper API | `geonode` | extract, search | 1,500 requests/month | yes | ✓ |
| HasData | `hasdata` | extract, search | 1,000 credits/month | yes |  |
| Hyperbrowser | `hyperbrowser` | extract | 5,000 signup credit | yes | ✓ |
| Jina Reader | `jina` | extract | unlimited · 20/min | not needed | ✓ |
| Keenable | `keenable` | extract, search | 100,000 requests/month · 600/min | yes | ✓ |
| Linkup | `linkup` | extract, search | $20/month | yes | ✓ |
| Monocrawl | `monocrawl` | extract, search, social (instagram, threads, tiktok, x, youtube) | 150 signup credit | service shut down |  |
| Nimble | `nimble` | extract, search | 5,000 requests/month | yes | ✓ |
| Oxylabs Web Scraper API | `oxylabs` | extract, search | none by default (trial on request) · 600/min | yes |  |
| Parallel | `parallel` | extract, search | $5/month · 600/min | yes | ✓ |
| Scrape.ly | `scrapely` | social (instagram, tiktok, x, youtube) | $5/month | yes | ✓ |
| ScraperAPI | `scraperapi` | extract, search | 1,000 credits/month | yes | ✓ |
| Scrapfly | `scrapfly` | extract | 1,000 credits/month | yes | ✓ |
| ScrapingAnt | `scrapingant` | extract | 10,000 credits/month | yes | ✓ |
| ScrapingBee | `scrapingbee` | extract, search | 1,000 signup credit | yes |  |
| Scrapingdog | `scrapingdog` | extract, search | 100 signup credit | yes | ✓ |
| SearchApi.io | `searchapi` | search | 100 signup credit | yes | ✓ |
| SerpApi | `serpapi` | search | 250 requests/month · 50/hour | yes |  |
| Serper | `serper` | search | 2,500 signup credit | yes | ✓ |
| SocialData.tools | `socialdata` | social (x) | unlimited · 120/min | yes |  |
| SociaVault | `sociavault` | social (instagram, tiktok, youtube) | 50 signup credit | yes | ✓ |
| Steel | `steel` | extract | $30 signup credit · 20/min | yes | ✓ |
| Supadata | `supadata` | social (facebook, instagram, tiktok, x, youtube) | 100 credits/month · 60/min | yes | ✓ |
| Tavily | `tavily` | extract, search | 1,000 credits/month · 100/min | yes | ✓ |
| TikHub | `tikhub` | social (instagram, tiktok, x) | $0.05 signup credit · 600/min | yes | ✓ |
| ToolzerHub | `toolzerhub` | social (instagram) | 100 credits/month · 180/min | yes | ✓ |
| WebScraping.AI | `webscraping_ai` | extract, search | 2,000 credits/month | yes | ✓ |
| YouTube Data API v3 | `youtube` | social (youtube) | 10,000 units/day | yes |  |
| ZenRows | `zenrows` | extract | 5,000 credits/month | yes | ✓ |
| Zyte API | `zyte` | extract, search | $5 signup credit · 3,000/min | yes | ✓ |

</details>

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

The landing page is built with `uv run python site/build.py`, the demo GIF with `python3 docs/assets/src/demo.py`.

Design notes (Korean): [DESIGN.md](https://github.com/Atipico1/freescraperapi/blob/main/docs/DESIGN.md).

## License

[MIT](https://github.com/Atipico1/freescraperapi/blob/main/LICENSE)
