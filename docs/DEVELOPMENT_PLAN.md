# FreeScraperAPI 개발 기획서

2026-12-02 KST 기준 공개 요금표와 개발자 문서를 검토했다. 공개 자료에서 후보 45곳의 목록을 만들었다. 카탈로그는 문서 검증 기준이며 가입·실사용·다음 리셋 관찰은 구현 단계의 검증 항목이다.

## 제품과 레퍼런스

개발자는 공급자별 키를 한 번 등록하고 동일한 인터페이스로 URL 추출, 웹 검색, 공개 소셜 데이터를 요청한다. 로컬 실행 및 BYOK를 첫 배포 형태로 삼는다. 기본 정책은 갱신되는 무료 한도 안에서만 호출한다. 유료 호출과 가입 크레딧 사용은 각각 명시적으로 켤 수 있다.

- [Nimbleway WebRouter](https://github.com/Nimbleway/webrouter)는 주 레퍼런스다. Apache-2.0 Python 프로젝트로 공통 타입, 작업별 어댑터, 공급자 지정, 옵션 호환성을 고려한 순차 폴백, 동기·비동기 SDK, CLI·MCP를 제공한다. 작업별 공급자 등록과 폴백을 참고하고, FreeScraperAPI는 여기에 계정별 무료 한도 예약·정산과 플랫폼별 소셜 스키마를 설계한다. [패키지 문서](https://pypi.org/project/webrouter/)
- [nole](https://github.com/dorukardahan/nole)은 로컬 CLI·MCP 설정 흐름, [omniscraper](https://github.com/BeatAPI/omniscraper)는 소셜 작업을 플랫폼별로 노출하는 방식을 참고한다.

## 첫 버전 인터페이스

| 작업 | HTTP | CLI | MCP |
| --- | --- | --- | --- |
| URL 추출 | POST /v1/extract | freescraperapi extract URL | web_extract |
| 웹 검색 | POST /v1/search | freescraperapi search QUERY | web_search |
| 공개 소셜 | POST /v1/social | freescraperapi social PLATFORM OPERATION | social_fetch |
| 공급자·잔량 조회 | GET /v1/providers, GET /v1/quota | freescraperapi providers, quota | provider_quota |

소셜 결과는 `platform`, `operation`, `items`, `next_cursor`로 구성한다. 게시물은 원본 ID, 공개 URL, 게시 시각, 작성자와 본문을 담는다. 공급자가 반환한 필드는 선택값으로 유지하고, 날짜 및 성과 지표가 없는 경우 null을 쓴다. 페이지 커서는 공급자·계정·원 요청에 묶는다. 이어보기 중 다른 공급자 커서를 혼용하면 중복과 누락이 생길 수 있으므로 같은 경로를 사용한다.

모든 응답에 선택된 공급자, 요청 ID, 사용량과 단위, 캐시 여부를 붙인다. 소셜 입력은 플랫폼과 작업 별로 검증하고, 일반 웹 입력은 공개 HTTP(S)만 허용한다. 로컬 주소, 클라우드 메타데이터 및 비공개 네트워크 대상은 리다이렉트 이후에도 차단한다. 자격 증명은 환경 변수나 운영체제 비밀 저장소를 사용하며 로그와 응답에서 제거한다.

## 할당량과 폴백

1. 작업·옵션·플랫폼을 지원하는 어댑터만 선택한다. 명시적으로 공급자를 지정한 요청은 해당 어댑터의 결과 또는 오류를 반환한다.
2. 자동 모드에서는 중복 요청 캐시를 확인한 뒤, 해당 계정의 상품 또는 공유 한도에서 최대 예상 소모량을 원자적으로 예약한다. 한도나 비용을 확정할 수 없고 공급자 측 초과 과금 차단도 확인되지 않은 경로는 기본 무료 라우팅에서 제외한다.
3. 동일한 요청 기한 안에서 제공자 호출을 순차적으로 시도한다. 일시적 오류와 한도 소진은 폴백 사유로 삼고, 잘못된 입력이나 비공개 접근 요청은 호출 전에 반환한다. 대상이 실제로 없다는 응답은 폴백에서 구분한다.
4. 실제 과금 규칙에 따라 예약을 정산한다. 타임아웃처럼 도달 여부가 불명확하면 잔량을 즉시 복구하지 않고 사용량을 대조한다. 날짜 경계는 공급자가 정한 기준을 따르고, 갱신 시점 미확인 시 대시보드/API에서 다음 주기를 확인한다.

원장의 단위는 `공급자 계정 × 한도 ID × 기간`이다. SDK·REST·MCP, 리셀러 경로, 같은 키의 별칭은 공유 버킷의 새 한도로 추가하지 않는다. 월·일·엔드포인트·속도 제한을 각각 저장한다. 동시 요청 경합, 과금된 실패, 예외 후 예약 복구, 크레딧 배수, 일일·월간 경계, 공유 잔량의 중복 차감을 계약 테스트에 포함한다.

## 구현 순서와 완료 기준

| 단계 | 구현 | 완료 조건 |
| --- | --- | --- |
| 1. 카탈로그·원장 | Python 코어, SQLite 원장, HTTP/CLI/MCP 공통 호출 모델 | 동일 키의 멀티프로세스 동시 요청으로 잔량을 초과하지 않고, 드라이런에서 차감 근거를 볼 수 있다 |
| 2. 웹·검색 | Firecrawl, Tavily, Bright Data Web Unlocker, Exa | 정상·시간 초과·429·빈 응답을 어댑터별로 검증하고, 유료 호출 없이 세 진입점에서 동일한 스키마로 응답한다 |
| 3. 소셜 | API Direct, ToolzerHub, Supadata부터 연결. Scrape.ly·Apify는 비동기 작업 어댑터로 추가 | 플랫폼과 작업별로 지원 범위가 드러나고, 페이지 커서와 작업 재시도에서 중복 과금이 발생하지 않는다 |
| 4. 실계정 검증 | 한도 조회, 제한·리셋 관측, 공급자별 비용 확인 | 각 지원 어댑터의 최소 한 건을 검증하고, 다음 갱신 전후 계정 잔량 및 시점을 기록한다 |

## 공급자 45개 후보

**월**은 월간 갱신을 공급자 자료로 확인한 경우, **일**은 일간 갱신, **속도**는 별도 월간 배정 없이 속도·공정사용 정책이 적용되는 경로다. **일회**는 가입 또는 기간 제한, **미확정**은 무료 여부·리셋·상품 범위 중 하나 이상을 확인하지 못한 경우, **유료**는 공개 자료에 정기 무료량이 표시되지 않은 경우다. 기본 모드에 넣기 전 계정 자격과 실제 원장을 확인한다. 각 행의 출처는 요금 또는 지원 경로를 확인할 수 있는 문서다.

| # | 공급자 | 상태 | 무료량과 적용 범위 | 출처 |
| ---: | --- | --- | --- | --- |
| 1 | Decodo Web Data API | 월 | 최대 10,000 스크랩 페이지 또는 5,000 크롤. 동일 플랜의 `scrape/search/map/crawl` 한도 | [요금](https://decodo.com/web-data-api/pricing) |
| 2 | Bright Data | 월 | Web Unlocker 5,000 요청. Social Listening 5,000 레코드 및 Browser API 1 GB도 각 상품 페이지에 표시. 상품 간 독립 여부 확인 전 환산에는 Unlocker만 반영 | [Unlocker](https://brightdata.com/pricing/web-unlocker) · [Social Listening](https://brightdata.com/products/web-scraper/social-listening) · [Browser](https://brightdata.com/pricing/scraping-browser) |
| 3 | Firecrawl | 월 | 1,000 공유 크레딧. 기본 스크랩 1,000페이지, 검색 500회, JSON 추출 200페이지 중 한 용도로 전부 사용할 때의 한도 | [요금](https://www.firecrawl.dev/pricing) |
| 4 | Tavily | 월 | 1,000 공유 크레딧. 기본 검색 1,000회 또는 고급 검색 500회. 기본 Extract는 성공 URL 5개당 1크레딧 | [요금](https://www.tavily.com/pricing) · [과금](https://docs.tavily.com/documentation/api-credits) |
| 5 | Scrape.ly | 월 | Actor·실행 자원 공유 $5. Instagram·TikTok·Google Maps 결과 수는 아래 표 참고 | [요금](https://scrape.ly/pricing) |
| 6 | Monocrawl | 일회 | 신규 계정 150 시작 크레딧. 기본 웹·데이터 작업은 작업별 차감량 적용 | [요금](https://www.monocrawl.com/pricing) |
| 7 | HasData | 월 | 1,000 공유 크레딧. 일반 페이지 1,000건 또는 Google SERP Light 200건, 일반 SERP나 YouTube 100건 | [요금](https://hasdata.com/prices) · [YouTube](https://hasdata.com/apis/youtube-scraper-api) |
| 8 | ToolzerHub | 월 | 소셜·커머스 100 공유 크레딧, 3 RPS. 1크레딧짜리 엔드포인트만 쓰면 최대 100회 | [무료 플랜](https://toolzerhub.com/) · [요금](https://toolzerhub.com/pricing/) |
| 9 | Geonode | 월 | Scraper·Map·Crawl·Search에서 총 1,500 요청 | [무료 플랜](https://geonode.com/free-trial) · [단가](https://geonode.com/products/scraper-api) |
| 10 | WebScraping.AI | 미확정 | 2,000 시작 크레딧. 일반 정기 리필 근거 미확인. 별도 브랜드 Webscrape AI의 월간 한도를 여기 합산하지 않음 | [요금](https://webscraping.ai/#pricing) · [엔드포인트](https://webscraping.ai/docs) |
| 11 | API Direct | 월 | 대부분 엔드포인트 월 50회, Places Search·Reviews·Photos 각각 월 20회. 매월 1일 리셋 | [엔드포인트별 요금](https://apidirect.io/docs/pricing) |
| 12 | Keenable | 월 | 조직당 100,000 공유 요청. 검색 2종과 Fetch 2종은 각 1크레딧. 조직 생성일 기준 갱신. 무키 공용 한도 제외 | [요금·리셋](https://keenable.ai/pricing) |
| 13 | Supadata | 월 | 영상 자막·지원 메타데이터·웹에 100 공유 크레딧. 일반 자막 1개당 1, 생성 자막은 분당 2 | [요금](https://supadata.ai/pricing) |
| 14 | ScraperAPI | 월 | 1,000 공유 크레딧. 초기 7일 5,000 크레딧 혜택 별도. 렌더링·대상별 배수 적용 | [한도](https://docs.scraperapi.com/resources/faq/plans-and-billing) · [요금](https://www.scraperapi.com/pricing/) |
| 15 | ScrapingBee | 일회 | 가입 체험 1,000 API 크레딧, 정기분 제외 | [요금](https://www.scrapingbee.com/pricing/) · [체험 FAQ](https://help.scrapingbee.com/en/article/do-you-offer-larger-trial-plans-1t3zlg2/) |
| 16 | Scrapingdog | 미확정 | 무료 플랜 200 시작 크레딧. 플랜의 무료 표기는 있으나 리필 간격 미확인 | [요금](https://www.scrapingdog.com/pricing/) |
| 17 | Scrapfly | 미확정 | 1,000 시작 크레딧. 계정별 다음 리셋 증거 필요 | [요금](https://scrapfly.io/pricing) |
| 18 | ScrapingAnt | 월 | 10,000 공유 크레딧. 1크레딧인 기본 HTML 기준 최대 10,000회, 브라우저 등은 배수 적용 | [무료 플랜·요금](https://scrapingant.com/) |
| 19 | Apify | 월 | Store 및 자체 Actor 공유 $5. 결과 수는 개별 Actor와 컴퓨트·저장·전송 비용에 따라 변동 | [요금](https://apify.com/pricing) |
| 20 | Browserbase | 월 | 브라우저 1시간, Search 1,000회, Fetch 1,000회, Agent 3회가 Free에 명시됨. 모델 토큰 제외 | [요금](https://www.browserbase.com/pricing) |
| 21 | Cloudflare Browser Run | 일 | Workers Free 브라우저 시간 10분/일, 30일 기준 300분. 빠른 작업은 10초당 1회, 크롤은 별도 제한 | [한도](https://developers.cloudflare.com/browser-run/limits/) |
| 22 | Hyperbrowser | 미확정 | 무료 계정 5,000 포함 크레딧. 기본 기준 브라우저 50시간 또는 페이지 5,000건. 리필 미확인 | [요금](https://www.hyperbrowser.ai/pricing) |
| 23 | Steel | 일회 | Launch $30 한 번, 시작 요율로 브라우저 최대 300시간. Scale 월 크레딧은 유료 플랜 혜택 | [과금](https://docs.steel.dev/overview/pricinglimits) |
| 24 | Kernel | 일회 | 공개 페이지에 체험 제공. 무료 한도·정기 리필 미확인 | [요금](https://www.kernel.sh/pricing) |
| 25 | Exa | 월 | $10 공유, 가입 보너스 $10 별도. 월간 한도만 쓰면 Lite 검색 최대 2,500회 또는 콘텐츠 유형 1개로 10,000페이지 | [요금](https://exa.ai/pricing) |
| 26 | Brave Search API | 월 | Search 월 $5, $5/1,000회 기준 1,000회. 같은 크레딧의 상품 간 중복 산입 제외 | [요금](https://api-dashboard.search.brave.com/app/plans?tab=normal) |
| 27 | Parallel | 월·카드 조건 | Build 월 $5 공유, 기본 검색 최대 5,000회 또는 Extract 5,000 URL. 변동 한도인 무키 MCP와 가입 보너스 제외 | [요금](https://parallel.ai/pricing) |
| 28 | Linkup | 미확정 | 요금표에 무료 4,000쿼리 표시. 갱신 주기 미확인 | [요금](https://www.linkup.so/pricing) |
| 29 | SerpApi | 월 | 검색 250회. 여러 엔진에 같은 계정 플랜 한도 적용 | [요금](https://serpapi.com/pricing) |
| 30 | Serper | 미확정 | 2,500 시작 쿼리, 정기 리필 문구 미확인 | [요금](https://serper.dev/) |
| 31 | SearchApi.io | 미확정 | 100 시작 요청, 정기 리필 근거 미확인 | [요금](https://www.searchapi.io/) |
| 32 | DataForSEO | 일회 | API 테스트 가입 잔액 $1. 별도 샌드박스 테스트 요청은 실데이터 용량에서 제외 | [체험 FAQ](https://dataforseo.com/help-center/how-does-your-free-unlimited-trial-work) |
| 33 | ZenRows | 월 | 계정 플랜 5,000 공유 크레딧, 기본 페이지 최대 5,000건. 별도 Agent Storefront 5,000 일회성 제외 | [요금](https://www.zenrows.com/pricing) |
| 34 | Zyte | 일회 | Zyte API 체험 $5, 기능별 소모량 적용 | [요금](https://www.zyte.com/pricing/) |
| 35 | Oxylabs | 일회 | Web Scraper API 체험 제공. 정기 무료량으로 산입하지 않음 | [요금](https://oxylabs.io/products/scraper-api/web/pricings) |
| 36 | Nimble | 월 | 5,000 요청/월 광고. 검색·추출을 한 번만 산정하고 호환성은 계정 테스트에서 확인 | [요금](https://www.nimbleway.com/pricing-new) · [요율 설명](https://g2.com/products/nimbleway/pricing) |
| 37 | TikHub | 일회 | 이메일 검증 후 $0.05, 기본가 기준 약 50회. 기존 일일 무료 혜택 종료 | [FAQ](https://tikhub.io/faq) |
| 38 | SociaVault | 유료 | 구매 크레딧 기반 소셜 API. 공개 정기 무료량 미확인 | [요금](https://sociavault.com/pricing) |
| 39 | EnsembleData | 일회 | 소셜 API 기간 제한 체험. 작업별 단위 적용, 리필 미확인 | [요금](https://ensembledata.com/pricing) |
| 40 | SocialData.tools | 유료 | X 공개 데이터 결과당 과금. API와 MCP 잔액 공유 | [요금](https://socialdata.tools/) |
| 41 | YouTube Data API | 일 | 프로젝트 초기 할당량에서 검색 100회/일, 기타 일반 엔드포인트 10,000단위/일. 업로드 한도는 수집량 제외 | [개요](https://developers.google.com/youtube/data/getting-started) · [쿼터](https://developers.google.com/youtube/v3/determine_quota_cost) |
| 42 | Reddit Data API | 속도·자격 조건 | 자격을 갖춘 OAuth 클라이언트 100쿼리/분. 승인 범위와 이용 조건 적용, 월 고정 쿼터 미확인 | [공식 안내](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Reddit-Data-API-Wiki) |
| 43 | Bluesky AppView | 속도 | 공개 AppView GET. 고정 월간 배정 미확인 | [공개 API](https://docs.bsky.app/docs/api/app-bsky-feed-get-feed) · [속도 정책](https://docs.bsky.app/docs/advanced-guides/rate-limits) |
| 44 | Jina Reader | 속도 | 무키 URL 추출 20 RPM. 월 고정 배정 없음 | [Reader](https://jina.ai/reader/) |
| 45 | cloro | 월 | 500 공유 크레딧. Google·Bing 기본 비동기 검색 166회 또는 5크레딧 동기 검색 100회. 추가 페이지·엔진별 배수 적용 | [요금](https://cloro.dev/pricing/) |

## 플랫폼별 월간 한도

### API Direct의 독립 엔드포인트

각 행은 공개 요금표에서 **가격과 무료 규칙을 모두 확인할 수 있는 엔드포인트**만 합친 값이다. 50회 한도는 정해진 엔드포인트에서만 사용한다. Places는 3개 엔드포인트 20회와 Place Details 50회의 합이다. 검색 페이지 한 건은 게시물 한 건과 다른 단위다.

| 플랫폼 | 엔드포인트 수 | 월 호출·페이지 상한 | 정가 환산 (USD) |
| --- | ---: | ---: | ---: |
| LinkedIn | 9 | 450 | 2.30 |
| X | 13 | 650 | 3.90 |
| Facebook | 15 | 750 | 5.80 |
| Instagram | 14 | 700 | 4.20 |
| Threads | 4 | 200 | 1.20 |
| Truth Social | 1 | 50 | 0.30 |
| Bluesky | 12 | 600 | 1.80 |
| Substack | 17 | 850 | 2.55 |
| TikTok | 18 | 900 | 5.40 |
| Reddit | 14 | 700 | 2.10 |
| YouTube | 5 | 250 | 1.25 |
| Google 검색·뉴스 등 | 4 | 200 | 1.25 |
| Google Places | 4 | 110 | 0.75 |
| Amazon | 6 | 300 | 1.50 |
| Trustpilot | 7 | 350 | 1.75 |
| **합계** | **143** | **7,060** | **36.05** |

예를 들어 Instagram은 14개 × 50회 × $0.006이다. LinkedIn은 $0.006 엔드포인트 7개와 $0.002 엔드포인트 2개에 각각 50회를 적용했다. 추가 옵션은 모형에서 제외했다. [API Direct 무료 정책과 단가표](https://apidirect.io/docs/pricing)

### 공유 잔액을 특정 플랫폼에 전부 쓴 경우

각 셀은 개별 시나리오다. 사용자 한 명이 같은 달에 여러 플랫폼을 쓸 때는 같은 공급자 행의 사용량을 한 잔액으로 정산한다.

| 공급자 | 플랫폼별 사용 예 | 한도 및 조건 |
| --- | --- | --- |
| Scrape.ly | Google Maps 최대 1,470곳, Instagram 최대 2,183결과, TikTok 최대 14,285결과 | 각각 $5를 $3.40/1,000곳, $2.29/1,000결과, $0.35/1,000결과로 나눈 뒤 버림. 표준 결과 단가 기준이며 별도 자원 요금·Actor 설정에 따라 감소할 수 있다. [요금](https://scrape.ly/pricing) |
| ToolzerHub | Instagram·TikTok·YouTube·X·Threads·Reddit·LinkedIn 등의 1크레딧 호출 최대 100회 | 100크레딧 공유. 작업당 비용이 2이면 50회. [무료 한도와 범위](https://toolzerhub.com/) |
| Supadata | YouTube·TikTok·Instagram·Facebook·X 영상에서 기존 자막 최대 100건 또는 생성 자막 50분 | 100크레딧 공유. 제품별 입력 URL과 자막 지원 확인 필요. [과금](https://supadata.ai/pricing) |
| Apify | 예시 Actor로 Instagram·TikTok·YouTube 각각 결과 2,500개 또는 Facebook 1,666개 | 결과당 $0.002 또는 $0.003인 Actor를 기준으로 $5를 전액 배정한 상한. 다른 Actor나 추가 자원 비용이 있으면 달라진다. [플랜](https://apify.com/pricing) · [예시 Actor](https://apify.com/nooesc/social-media-post-metrics) |
| HasData | Google SERP Light 200회, 일반 SERP 100회, YouTube 100회, 일반 웹 1,000회 | 1,000크레딧 공유. 각각 5, 10, 10, 1크레딧. [요금](https://hasdata.com/prices) · [YouTube](https://hasdata.com/apis/youtube-scraper-api) |
| Bright Data | 공개 소셜 활동 최대 5,000레코드 | 상품 페이지에 기재된 한도. 플랫폼 개별 배정량과 Unlocker와의 독립 여부 확인 전 아래 가치에는 제외한다. [Social Listening](https://brightdata.com/products/web-scraper/social-listening) |
| YouTube Data API | 30일 기준 검색 3,000회, 기타 엔드포인트 300,000단위 | 날마다 리셋하며 실제 호출 수는 메서드 비용에 따라 달라진다. [공식 안내](https://developers.google.com/youtube/data/getting-started) |
| Reddit·Bluesky 공식 API | Reddit은 자격을 갖춘 클라이언트 100쿼리/분, Bluesky는 공개 읽기 경로 | 지속적으로 최대 속도로 동작한다고 가정한 월간 호출 수는 산정하지 않았다. [Reddit](https://support.reddithelp.com/hc/en-us/articles/14945211791892-Reddit-Data-API-Wiki) · [Bluesky](https://docs.bsky.app/docs/advanced-guides/rate-limits) |

## 중복을 제거한 월간 환산

갱신되는 계정 한도를 한 번씩만 반영했다. 금액형 크레딧은 표기 액면가, 요청·크레딧형은 공개 종량제 단가 또는 명시한 유료 플랜의 단가로 환산한다. 유료 플랜의 최소 구매액, 호스팅 비용, 세금, 사용률은 이 환산에 반영하지 않았다. 제공자의 기술·접근 조건과 사용자의 수요가 다르므로 HTTP 요청, 레코드, 시간과 크레딧을 하나의 처리량으로 더하지 않는다.

| 공급자 | 월 가치 산식 (USD) |
| --- | ---: |
| Decodo | 10,000 × ($19 / 38,000) = 5.00 |
| Bright Data Web Unlocker | 5,000 × ($1.50 / 1,000) = 7.50 |
| Firecrawl | 1,000 × ($19 / 5,000) = 3.80 |
| Tavily | 1,000 × $0.008 = 8.00 |
| Scrape.ly | 월 크레딧 $5.00 |
| HasData | 1,000 × ($49 / 200,000) ≈ 0.25 |
| ToolzerHub | 100 × ($1.90 / 1,000) = 0.19 |
| Geonode | 1,500 × ($0.20 / 1,000) = 0.30 |
| API Direct | 143개 엔드포인트의 무료 횟수 × 각 단가 합 = 36.05 |
| Keenable | 100,000 × ($4 / 1,000) = 400.00 |
| Supadata | 100 × ($17 / 3,000) ≈ 0.57 |
| ScraperAPI | 1,000 × ($49 / 100,000) = 0.49 |
| ScrapingAnt | 10,000 × ($19 / 100,000) = 1.90 |
| Apify | 월 크레딧 $5.00 |
| Browserbase | 기본 Fetch 1,000 × ($1 / 1,000) + 브라우저 1시간 × $0.12 = 1.12. Search는 타 공급자 경유분과 중복 여부를 확인하기 전 제외 |
| Exa | 월 크레딧 $10.00 |
| Brave | Search 월 크레딧 $5.00 |
| Parallel | Build 월 크레딧 $5.00, 카드 조건 |
| SerpApi | 250 × ($25 / 1,000) = 6.25 |
| ZenRows | 5,000 × ($19 / 45,000) ≈ 2.11 |
| Nimble | 5,000 × ($1 / 1,000) = 5.00, 기본 추출 단가 가정 |
| cloro | 500 × ($30 / 37,500) = 0.40 |

**월 $508.92**는 소수점 반올림 전 값을 합한 표시 정가 환산액이다. 이 중 **$400.00**은 Keenable의 월 100,000건을 전부 쓸 때의 종량제 환산이다. Keenable을 빼면 **$108.92**, Keenable과 카드 조건이 붙은 Parallel을 모두 빼면 **$103.92**다. Nimble의 월 5,000 요청이 동일 요율의 기본 추출에 전부 적용되지 않는 계정이라면 위 금액에서 최대 $5.00을 빼고 다시 계산한다.

가입·체험 크레딧, 정기 리필 미확정 항목, 일간 공공 API, 공용 무키 접근, 무료량과 비교할 유료 단가가 정해지지 않은 경로는 이 월 환산에서 제외했다. Bright Data의 상품별 독립 한도가 확인되면 SKU를 따로 추가한다. 실제 사용자 절감액은 공급자별로 그 달 무료 한도로 처리한 작업에 유료 대체 단가를 곱해 계산한다.
