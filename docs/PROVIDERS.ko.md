# 지원 공급자

[English](PROVIDERS.md)

FreeScraperAPI는 공급자 43곳으로 요청을 보냅니다. 그중 33곳은 2026년 12월 5일에 실제 키로 호출해 확인했습니다. 이 문서는 코드에서 만들어지므로(`uv run python site/providers_doc.py`) `fsa providers`와 같은 내용입니다.

**상태.** ✅ 실제 키로 호출해 확인함. ⏸ 공식 문서와 기록된 응답 기준으로 구현했고 아직 호출하지 않음. ⛔ 제외, 이유를 적음. **카드.** 가입할 때 요구한 것: 없음, 카드, 전화번호, `?`는 확인 안 함. **기본 라우팅.** `spend = free_only`일 때 라우터가 쓰는지 여부. 요금이 나올 수 있거나 무료 한도가 없는 곳은 `--spend allow_paid`가 필요합니다.

## 소셜 데이터: 어디서 무엇을 가져오나

행은 플랫폼, 열은 작업입니다. 칸마다 그 작업을 하는 공급자를 적었습니다. `--provider`로 하나를 고를 수 있습니다.

| 플랫폼 | profile | posts | post | comments | search | transcript |
| --- | --- | --- | --- | --- | --- | --- |
| Instagram | Scrape.ly, SociaVault, TikHub, ToolzerHub, API Direct, Apify | Scrape.ly, SociaVault, TikHub, ToolzerHub, API Direct, Apify | Scrape.ly, Supadata, ToolzerHub, API Direct, Apify | Scrape.ly, SociaVault, API Direct, Apify | API Direct | Supadata |
| TikTok | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, Supadata, TikHub, API Direct, Apify | EnsembleData, SociaVault, TikHub, API Direct, Apify | EnsembleData, Scrape.ly, SociaVault, TikHub, API Direct, Apify | SociaVault, Supadata |
| YouTube | YouTube Data API v3 | Scrape.ly, SociaVault, Apify, YouTube Data API v3 | Scrape.ly, SociaVault, Supadata, Apify, YouTube Data API v3 | YouTube Data API v3 | Scrape.ly, SociaVault, Apify, YouTube Data API v3 | Supadata, Apify |
| X | EnsembleData, Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | EnsembleData, Scrape.ly, Supadata, API Direct, SocialData.tools | API Direct, SocialData.tools | Scrape.ly, TikHub, API Direct, Apify, SocialData.tools | Supadata |
| Bluesky | Bluesky public AppView | Bluesky public AppView | Bluesky public AppView | Bluesky public AppView | - | - |
| Threads | API Direct | API Direct | - | - | API Direct | - |
| Facebook | - | - | Supadata | - | - | Supadata |

## 전체 공급자

| 공급자 | 지원 범위 | 무료 한도 | 카드 | 가입 | 상태 | 기본 라우팅 |
| --- | --- | --- | --- | --- | --- | --- |
| **Bluesky public AppView** `bluesky` | 소셜: Bluesky | 무제한 · 300/분 | - | 없음 | ✅ 확인함 | 예 |
| **EnsembleData** `ensembledata` | 소셜: TikTok, X | 50 유닛/일 for a 7-day trial | 없음 | [dashboard.ensembledata.com](https://dashboard.ensembledata.com/register) | ✅ 확인함 | 예 |
| **Scrape.ly** `scrapely` | 소셜: Instagram, TikTok, YouTube, X | $5/월 | 없음 | [scrape.ly](https://scrape.ly/signup) | ✅ 확인함 | 예 |
| **SociaVault** `sociavault` | 소셜: Instagram, TikTok, YouTube | 50 가입 크레딧 | 없음 | [sociavault.com](https://sociavault.com/signup) | ✅ 확인함 | 아니요 |
| **Supadata** `supadata` | 소셜: Instagram, TikTok, YouTube, X, Facebook | 100 크레딧/월 · 60/분 | 없음 | [dash.supadata.ai](https://dash.supadata.ai/signup) | ✅ 확인함 | 예 |
| **TikHub** `tikhub` | 소셜: Instagram, TikTok, X | $0.05 가입 크레딧 · 600/분 | ? | [user.tikhub.io](https://user.tikhub.io/register) | ✅ 확인함 | 예 |
| **ToolzerHub** `toolzerhub` | 소셜: Instagram | 100 크레딧/월 · 180/분 | 없음 | [toolzerhub.com](https://toolzerhub.com/) | ✅ 확인함 | 예 |
| **API Direct** `api_direct` | 소셜: Instagram, TikTok, X, Threads | 50 요청/월 엔드포인트당 | ? | [apidirect.io](https://apidirect.io/signup) | ⏸ 미확인 | 아니요 |
| **Apify** `apify` | 소셜: Instagram, TikTok, YouTube, X | $5/월 | ? | [console.apify.com](https://console.apify.com/sign-up) | ⏸ 미확인 | 예 |
| **Monocrawl** `monocrawl` | 검색, 추출, 소셜: Instagram, TikTok, YouTube, X, Threads | 150 가입 크레딧 | - | [www.monocrawl.com](https://www.monocrawl.com/) | ⛔ 서비스 종료 | 아니요 |
| **SocialData.tools** `socialdata` | 소셜: X | 무제한 · 120/분 | ? | [socialdata.tools](https://socialdata.tools/) | ⏸ 미확인 | 예 |
| **YouTube Data API v3** `youtube` | 소셜: YouTube | 10,000 유닛/일 | ? | [console.cloud.google.com](https://console.cloud.google.com/) | ⏸ 미확인 | 예 |
| **Bright Data** `brightdata` | 검색, 추출 | 5,000 요청/월 | ? | [brightdata.com](https://brightdata.com/) | ✅ 확인함 | 아니요 |
| **Browserbase** `browserbase` | 검색, 추출 | 1,000 요청/월 · 300/분 | 없음 | [www.browserbase.com](https://www.browserbase.com/sign-up) | ✅ 확인함 | 예 |
| **Cloudflare Browser Rendering** `cloudflare` | 추출 | 600 s/일 · 6/분 | ? | [dash.cloudflare.com](https://dash.cloudflare.com/sign-up) | ✅ 확인함 | 예 |
| **Decodo Web Data API** `decodo` | 검색, 추출 | 10,000 요청/월 | 없음 | [dashboard.decodo.com](https://dashboard.decodo.com/register?planId=922406) | ✅ 확인함 | 예 |
| **Exa** `exa` | 검색, 추출 | $10/월 | ? | [dashboard.exa.ai](https://dashboard.exa.ai/) | ✅ 확인함 | 예 |
| **Firecrawl** `firecrawl` | 검색, 추출 | 1,000 크레딧/월 · 10/분 | ? | [www.firecrawl.dev](https://www.firecrawl.dev/signin?view=signup) | ✅ 확인함 | 예 |
| **Geonode Scraper API** `geonode` | 검색, 추출 | 1,500 요청/월 | 없음 | [geonode.com](https://geonode.com/free-trial) | ✅ 확인함 | 예 |
| **Hyperbrowser** `hyperbrowser` | 추출 | 5,000 가입 크레딧 | 없음 | [app.hyperbrowser.ai](https://app.hyperbrowser.ai) | ✅ 확인함 | 아니요 |
| **Jina Reader** `jina` | 추출 | 무제한 · 20/분 | - | 없음 | ✅ 확인함 | 예 |
| **Keenable** `keenable` | 검색, 추출 | 100,000 요청/월 · 600/분 | ? | [app.keenable.ai](https://app.keenable.ai) | ✅ 확인함 | 예 |
| **Linkup** `linkup` | 검색, 추출 | $20/월 | 없음 | [app.linkup.so](https://app.linkup.so/) | ✅ 확인함 | 예 |
| **Nimble** `nimble` | 검색, 추출 | 5,000 요청/월 | 없음 | [online.nimbleway.com](https://online.nimbleway.com/signup) | ✅ 확인함 | 예 |
| **Parallel** `parallel` | 검색, 추출 | $5/월 · 600/분 | 월 무료분에 카드 필요 | [platform.parallel.ai](https://platform.parallel.ai) | ✅ 확인함 | 예 |
| **ScraperAPI** `scraperapi` | 검색, 추출 | 1,000 크레딧/월 | 없음 | [dashboard.scraperapi.com](https://dashboard.scraperapi.com/signup) | ✅ 확인함 | 예 |
| **Scrapfly** `scrapfly` | 추출 | 1,000 크레딧/월 | 없음 | [scrapfly.io](https://scrapfly.io/register) | ✅ 확인함 | 예 |
| **ScrapingAnt** `scrapingant` | 추출 | 10,000 크레딧/월 | 없음 | [app.scrapingant.com](https://app.scrapingant.com/signup) | ✅ 확인함 | 예 |
| **ScrapingBee** `scrapingbee` | 검색, 추출 | 1,000 가입 크레딧 | 없음 | [app.scrapingbee.com](https://app.scrapingbee.com/account/register) | ✅ 확인함 | 아니요 |
| **Scrapingdog** `scrapingdog` | 검색, 추출 | 100 가입 크레딧 | 없음 | [api.scrapingdog.com](https://api.scrapingdog.com/register) | ✅ 확인함 | 아니요 |
| **Steel** `steel` | 추출 | $30 가입 크레딧 · 20/분 | 없음 | [app.steel.dev](https://app.steel.dev) | ✅ 확인함 | 예 |
| **Tavily** `tavily` | 검색, 추출 | 1,000 크레딧/월 · 100/분 | 없음 | [app.tavily.com](https://app.tavily.com/) | ✅ 확인함 | 예 |
| **WebScraping.AI** `webscraping_ai` | 검색, 추출 | 2,000 크레딧/월 | 없음 | [webscraping.ai](https://webscraping.ai/) | ✅ 확인함 | 예 |
| **ZenRows** `zenrows` | 추출 | 5,000 크레딧/월 | 없음 | [app.zenrows.com](https://app.zenrows.com/register) | ✅ 확인함 | 예 |
| **Zyte API** `zyte` | 검색, 추출 | $5 가입 크레딧 · 3,000/분 | 없음 | [app.zyte.com](https://app.zyte.com/account/signup/zyteapi) | ✅ 확인함 | 예 |
| **HasData** `hasdata` | 검색, 추출 | 1,000 크레딧/월 | ? | [app.hasdata.com](https://app.hasdata.com/sign-up) | ⏸ 미확인 | 예 |
| **Oxylabs Web Scraper API** `oxylabs` | 검색, 추출 | 기본 무료분 없음(체험은 문의) · 600/분 | ? | [dashboard.oxylabs.io](https://dashboard.oxylabs.io/en/registration) | ⏸ 미확인 | 아니요 |
| **cloro** `cloro` | 검색 | 500 크레딧/월 | 없음 | [dashboard.cloro.dev](https://dashboard.cloro.dev) | ✅ 확인함 | 예 |
| **SearchApi.io** `searchapi` | 검색 | 100 가입 크레딧 | 없음 | [www.searchapi.io](https://www.searchapi.io/signup) | ✅ 확인함 | 아니요 |
| **Serper** `serper` | 검색 | 2,500 가입 크레딧 | 없음 | [serper.dev](https://serper.dev/signup) | ✅ 확인함 | 아니요 |
| **Brave Search API** `brave` | 검색 | 1,000 요청/월 | 필요 | [api-dashboard.search.brave.com](https://api-dashboard.search.brave.com/register) | ⏸ 미확인 | 예 |
| **DataForSEO** `dataforseo` | 검색 | $1 가입 크레딧 | ? | [app.dataforseo.com](https://app.dataforseo.com/register) | ⏸ 미확인 | 아니요 |
| **SerpApi** `serpapi` | 검색 | 250 요청/월 · 50/시간 | 전화번호 | [serpapi.com](https://serpapi.com/users/sign_up) | ⏸ 미확인 | 예 |

무료 한도와 가격은 2026년 12월 기준 공식 문서를 따릅니다. 바뀌면 `src/freescraperapi/providers/<id>.py`의 `spec`을 고치고 생성기를 다시 돌립니다. 무료 한도가 달러로 얼마인지는 [FREE_TIER_VALUE.ko.md](FREE_TIER_VALUE.ko.md)에 있습니다.
