# Supported providers

[한국어](PROVIDERS.ko.md)

FreeScraperAPI routes to 43 providers. 33 of them were called with a real key on 5 December 2026. Everything on this page is generated from the code (`uv run python site/providers_doc.py`), so it matches what `fsa providers` says.

**Status.** ✅ called live with a real key. ⏸ built from the official docs and recorded responses, not called yet. ⛔ excluded, with the reason. **Card.** What signup asked for: nothing, a card, a phone number, or `?` for not checked. **Default routing.** Whether the router uses it while `spend = free_only`. A provider that may bill, or has no free allowance, needs `--spend allow_paid`.

## Social data: who can fetch what

Rows are platforms, columns are operations. Each cell lists providers that can do it. Pass `--provider` to choose one.

| Platform | profile | posts | post | comments | search | transcript |
| --- | --- | --- | --- | --- | --- | --- |
| Instagram | Scrape.ly, SociaVault, TikHub, ToolzerHub, API Direct, Apify | Scrape.ly, SociaVault, TikHub, ToolzerHub, API Direct, Apify | Scrape.ly, Supadata, ToolzerHub, API Direct, Apify | Scrape.ly, SociaVault, API Direct, Apify | API Direct | Supadata |
| TikTok | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, Supadata, TikHub, API Direct, Apify | EnsembleData, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | SociaVault, Supadata |
| YouTube | YouTube Data API v3 | Scrape.ly, SociaVault, Apify, YouTube Data API v3 | Scrape.ly, SociaVault, Supadata, Apify, YouTube Data API v3 | YouTube Data API v3 | Scrape.ly, SociaVault, Apify, YouTube Data API v3 | Supadata, Apify |
| X | EnsembleData, Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | EnsembleData, Scrape.ly, Supadata, API Direct, SocialData.tools | API Direct, SocialData.tools | Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | Supadata |
| Bluesky | Bluesky public AppView | Bluesky public AppView | Bluesky public AppView | Bluesky public AppView | - | - |
| Threads | API Direct | API Direct | - | - | API Direct | - |
| Facebook | - | - | Supadata | - | - | Supadata |

## All providers

| Provider | Covers | Free tier | Card | Sign up | Status | Default routing |
| --- | --- | --- | --- | --- | --- | --- |
| **Bluesky public AppView** `bluesky` | social: Bluesky | unlimited · 300/min | - | none | ✅ live | yes |
| **EnsembleData** `ensembledata` | social: TikTok, X | 50 units/day for a 7-day trial | no | [dashboard.ensembledata.com](https://dashboard.ensembledata.com/register) | ✅ live | yes |
| **Scrape.ly** `scrapely` | social: Instagram, TikTok, YouTube, X | $5/month | no | [scrape.ly](https://scrape.ly/signup) | ✅ live | yes |
| **SociaVault** `sociavault` | social: Instagram, TikTok, YouTube | 50 signup credit | no | [sociavault.com](https://sociavault.com/signup) | ✅ live | no |
| **Supadata** `supadata` | social: Instagram, TikTok, YouTube, X, Facebook | 100 credits/month · 60/min | no | [dash.supadata.ai](https://dash.supadata.ai/signup) | ✅ live | yes |
| **TikHub** `tikhub` | social: Instagram, TikTok, X | $0.05 signup credit · 600/min | ? | [user.tikhub.io](https://user.tikhub.io/register) | ✅ live | yes |
| **ToolzerHub** `toolzerhub` | social: Instagram | 100 credits/month · 180/min | no | [toolzerhub.com](https://toolzerhub.com/) | ✅ live | yes |
| **API Direct** `api_direct` | social: Instagram, TikTok, X, Threads | 50 requests/month per endpoint | ? | [apidirect.io](https://apidirect.io/signup) | ⏸ not yet | no |
| **Apify** `apify` | social: Instagram, TikTok, YouTube, X | $5/month | ? | [console.apify.com](https://console.apify.com/sign-up) | ⏸ not yet | yes |
| **Monocrawl** `monocrawl` | search, extract, social: Instagram, TikTok, YouTube, X, Threads | 150 signup credit | - | [www.monocrawl.com](https://www.monocrawl.com/) | ⛔ service shut down | no |
| **SocialData.tools** `socialdata` | social: X | unlimited · 120/min | ? | [socialdata.tools](https://socialdata.tools/) | ⏸ not yet | yes |
| **YouTube Data API v3** `youtube` | social: YouTube | 10,000 units/day | ? | [console.cloud.google.com](https://console.cloud.google.com/) | ⏸ not yet | yes |
| **Bright Data** `brightdata` | search, extract | 5,000 requests/month | ? | [brightdata.com](https://brightdata.com/) | ✅ live | no |
| **Browserbase** `browserbase` | search, extract | 1,000 requests/month · 300/min | no | [www.browserbase.com](https://www.browserbase.com/sign-up) | ✅ live | yes |
| **Cloudflare Browser Rendering** `cloudflare` | extract | 600 s/day · 6/min | ? | [dash.cloudflare.com](https://dash.cloudflare.com/sign-up) | ✅ live | yes |
| **Decodo Web Data API** `decodo` | search, extract | 10,000 requests/month | no | [dashboard.decodo.com](https://dashboard.decodo.com/register?planId=922406) | ✅ live | yes |
| **Exa** `exa` | search, extract | $10/month | ? | [dashboard.exa.ai](https://dashboard.exa.ai/) | ✅ live | yes |
| **Firecrawl** `firecrawl` | search, extract | 1,000 credits/month · 10/min | ? | [www.firecrawl.dev](https://www.firecrawl.dev/signin?view=signup) | ✅ live | yes |
| **Geonode Scraper API** `geonode` | search, extract | 1,500 requests/month | no | [geonode.com](https://geonode.com/free-trial) | ✅ live | yes |
| **Hyperbrowser** `hyperbrowser` | extract | 5,000 signup credit | no | [app.hyperbrowser.ai](https://app.hyperbrowser.ai) | ✅ live | no |
| **Jina Reader** `jina` | extract | unlimited · 20/min | - | none | ✅ live | yes |
| **Keenable** `keenable` | search, extract | 100,000 requests/month · 600/min | ? | [app.keenable.ai](https://app.keenable.ai) | ✅ live | yes |
| **Linkup** `linkup` | search, extract | $20/month | no | [app.linkup.so](https://app.linkup.so/) | ✅ live | yes |
| **Nimble** `nimble` | search, extract | 5,000 requests/month | no | [online.nimbleway.com](https://online.nimbleway.com/signup) | ✅ live | yes |
| **Parallel** `parallel` | search, extract | $5/month · 600/min | card for the monthly credit | [platform.parallel.ai](https://platform.parallel.ai) | ✅ live | yes |
| **ScraperAPI** `scraperapi` | search, extract | 1,000 credits/month | no | [dashboard.scraperapi.com](https://dashboard.scraperapi.com/signup) | ✅ live | yes |
| **Scrapfly** `scrapfly` | extract | 1,000 credits/month | no | [scrapfly.io](https://scrapfly.io/register) | ✅ live | yes |
| **ScrapingAnt** `scrapingant` | extract | 10,000 credits/month | no | [app.scrapingant.com](https://app.scrapingant.com/signup) | ✅ live | yes |
| **ScrapingBee** `scrapingbee` | search, extract | 1,000 signup credit | no | [app.scrapingbee.com](https://app.scrapingbee.com/account/register) | ✅ live | no |
| **Scrapingdog** `scrapingdog` | search, extract | 100 signup credit | no | [api.scrapingdog.com](https://api.scrapingdog.com/register) | ✅ live | no |
| **Steel** `steel` | extract | $30 signup credit · 20/min | no | [app.steel.dev](https://app.steel.dev) | ✅ live | yes |
| **Tavily** `tavily` | search, extract | 1,000 credits/month · 100/min | no | [app.tavily.com](https://app.tavily.com/) | ✅ live | yes |
| **WebScraping.AI** `webscraping_ai` | search, extract | 2,000 credits/month | no | [webscraping.ai](https://webscraping.ai/) | ✅ live | yes |
| **ZenRows** `zenrows` | extract | 5,000 credits/month | no | [app.zenrows.com](https://app.zenrows.com/register) | ✅ live | yes |
| **Zyte API** `zyte` | search, extract | $5 signup credit · 3,000/min | no | [app.zyte.com](https://app.zyte.com/account/signup/zyteapi) | ✅ live | yes |
| **HasData** `hasdata` | search, extract | 1,000 credits/month | ? | [app.hasdata.com](https://app.hasdata.com/sign-up) | ⏸ not yet | yes |
| **Oxylabs Web Scraper API** `oxylabs` | search, extract | none by default (trial on request) · 600/min | ? | [dashboard.oxylabs.io](https://dashboard.oxylabs.io/en/registration) | ⏸ not yet | no |
| **cloro** `cloro` | search | 500 credits/month | no | [dashboard.cloro.dev](https://dashboard.cloro.dev) | ✅ live | yes |
| **SearchApi.io** `searchapi` | search | 100 signup credit | no | [www.searchapi.io](https://www.searchapi.io/signup) | ✅ live | no |
| **Serper** `serper` | search | 2,500 signup credit | no | [serper.dev](https://serper.dev/signup) | ✅ live | no |
| **Brave Search API** `brave` | search | 1,000 requests/month | yes | [api-dashboard.search.brave.com](https://api-dashboard.search.brave.com/register) | ⏸ not yet | yes |
| **DataForSEO** `dataforseo` | search | $1 signup credit | ? | [app.dataforseo.com](https://app.dataforseo.com/register) | ⏸ not yet | no |
| **SerpApi** `serpapi` | search | 250 requests/month · 50/hour | phone | [serpapi.com](https://serpapi.com/users/sign_up) | ⏸ not yet | yes |

Free tiers and prices follow the official docs as of December 2026. If one changes, edit the `spec` in `src/freescraperapi/providers/<id>.py` and rerun the generator. What each free tier is worth in dollars is in [FREE_TIER_VALUE.md](FREE_TIER_VALUE.md).
