<div align="center">

<img src="docs/assets/banner.png" alt="FreeScraperAPI: 무료 한도를 원장으로 지키는 스크래핑·검색·소셜 API 라우터" width="100%">

<h3>스크래핑·검색·소셜 API 43곳의 무료 한도를 하나로 묶는 로컬 라우터</h3>

가진 API 키들을 넣어 두면, 요청마다 작업에 맞는 공급자를 고르고, 막히면 다음 공급자로 넘기고,<br>
공급자별 무료 한도를 원장으로 관리해 넘기지 않습니다. CLI, HTTP API, MCP 서버, Python SDK가 같은 코어를 씁니다.

![Python](https://img.shields.io/badge/python-3.12%2B-1b6c80?logo=python&logoColor=white)
![Providers](https://img.shields.io/badge/providers-43-1b6c80)
![Tasks](https://img.shields.io/badge/tasks-extract%20·%20search%20·%20social-1b6c80)
![MCP](https://img.shields.io/badge/MCP-server-1b6c80)
![License](https://img.shields.io/badge/license-MIT-1b6c80)
![Tests](https://img.shields.io/badge/tests-271%20passed-1e7b4f)

[English](https://github.com/Atipico1/freescraperapi/blob/main/README.md) · **한국어**

[빠른 시작](#빠른-시작) · [대시보드](#대시보드) · [동작 방식](#동작-방식) · [공급자](#지원-공급자) · [CLI](#cli) · [HTTP API](#http-api) · [MCP](#mcp) · [SDK](#python-sdk)

</div>

<br>


<img src="docs/assets/dashboard-overview.png" alt="대시보드 잔량 개요: 공급자별 무료 잔량 원장과 리셋 시점" width="100%">

## 왜 만들었나

스크래핑·검색·소셜 데이터 API는 대부분 무료 한도를 줍니다. 월 1,000 크레딧, 하루 1만 유닛, 가입 때 $5. 하나만 보면 작지만, 여러 곳을 겹치면 개인 프로젝트나 에이전트가 쓰기에 충분한 양이 됩니다.

손으로 겹치면 피곤합니다. 공급자마다 요청 형식이 다르고, 리셋 기준(매달 1일, 가입일, 태평양 시간 자정)이 다르고, 넘기면 과금되는 곳과 막히는 곳이 섞여 있습니다. FreeScraperAPI는 이걸 하나의 요청 형식과 하나의 원장으로 정리합니다.

- **잔량 관리.** 부르기 전에 원장에 먼저 예약하고, 끝나면 실제 사용량으로 정산합니다. 여러 프로세스가 동시에 불러도 같은 무료분을 두 번 쓰지 않습니다.
- **작업별 라우팅.** 추출·검색·소셜마다 공급자 품질이 다릅니다. 품질, 최근 성공률, 남은 한도, 곧 리셋돼 사라질 무료분을 함께 보고 고릅니다.
- **실제 결제는 기본으로 꺼짐.** 무료분만 쓰고, 켜더라도 설정한 월 상한 안에서만 씁니다.

## 빠른 시작

[uv](https://docs.astral.sh/uv/getting-started/installation/)만 있으면 됩니다. 맞는 Python은 uv가 받습니다.

```bash
# 설치 없이, 키 없이 써 보기
uvx --from git+https://github.com/Atipico1/freescraperapi fsa social bluesky posts bsky.app --limit 3

# 설치하고 무료 키 몇 개 넣기 (검색은 키가 하나 이상 필요합니다)
uv tool install git+https://github.com/Atipico1/freescraperapi        # 또는: pipx install git+https://github.com/Atipico1/freescraperapi
fsa init

# fsa를 못 찾으면: uv tool update-shell

# 에이전트에 붙이기
claude mcp add --scope user freescraperapi -- fsa mcp
```

Cursor 같은 다른 MCP 클라이언트는 설정 파일(Cursor는 `~/.cursor/mcp.json`)에 아래를 넣습니다. 미리 설치하지 않아도 됩니다.

```json
{ "mcpServers": { "freescraperapi": { "command": "uvx", "args": ["--from", "git+https://github.com/Atipico1/freescraperapi", "fsa", "mcp"] } } }
```

<img src="docs/assets/demo.gif" alt="터미널 데모: 키 없는 추출, 검색 라우팅, 순위 미리 보기, MCP 연결 한 줄" width="100%">

## 대시보드

`fsa serve`를 띄우면 `/`에 대시보드가 열립니다. 별도 빌드 없이 서버에 들어 있는 HTML 한 장입니다.

<table>
<tr>
<td width="50%"><img src="docs/assets/dashboard-providers.png" alt="공급자 목록"><br><b>공급자</b> · 43곳의 작업, 키 상태, 무료 잔량, 리셋, 성공률. 행을 누르면 한도별 상세와 키 저장</td>
<td width="50%"><img src="docs/assets/dashboard-route.png" alt="라우팅 시험"><br><b>라우팅 시험</b> · 요청을 넣고 순위와 탈락 이유를 봅니다. 실제 실행도 여기서</td>
</tr>
<tr>
<td colspan="2"><img src="docs/assets/dashboard-activity.png" alt="요청 기록"><br><b>요청 기록</b> · 요청마다 어느 공급자를 거쳤는지(실패한 시도는 취소선), 쓴 양, 걸린 시간</td>
</tr>
</table>

다른 기기에서 보려면 토큰을 걸고 띄웁니다. 시작할 때 터미널에 토큰이 붙은 링크가 한 번 찍히고, 그 링크로 열면 브라우저가 토큰을 기억합니다.

```bash
FSA_SERVER_TOKEN=$(openssl rand -hex 16) uv run fsa serve --host 0.0.0.0
```

## 동작 방식

<img src="docs/assets/routing.svg" alt="요청 하나가 라우터를 지나는 과정" width="100%">

공급자 선택은 두 단계입니다.

1. **탈락.** 작업이나 옵션을 지원하지 않음, 키 없음, 설정에서 꺼짐, 속도 제한·키 거부로 쉬는 중, 이번 요청에 쓸 만큼 무료분이 없음, 허용하지 않은 지출 종류(가입 크레딧, 실제 결제).
2. **순위.** 남은 공급자를 `strategy`에 따라 줄 세우고 위에서부터 시도합니다.

| strategy | 기준 |
| --- | --- |
| `balanced` (기본) | 품질 × 최근 성공률 × 남은 한도 대비 이번 요청 비중 × 곧 리셋되는 무료분 우대 × 지출 종류 |
| `cheapest` | 이번 요청이 태우는 유료 환산 가치가 가장 적은 곳 |
| `quality` | 작업별 품질 × 성공률 |
| `fastest` | 최근 응답 시간 |

다음 공급자로 넘기는 경우는 한도 소진, 속도 제한, 일시 오류, 빈 결과, 키 거부입니다. 대상이 없거나(`not_found`) 입력이 잘못된 경우는 어디로 보내도 같으니 바로 돌려줍니다. 속도 제한은 `Retry-After`(없으면 60초), 키 거부는 6시간, 한도 소진은 다음 리셋까지 그 공급자를 쉬게 합니다.

<img src="docs/assets/ledger.png" alt="원장: 예약, 호출, 정산, 동기화" width="100%">

원장은 `~/.freescraperapi/state.db`(SQLite, WAL)에 있습니다. 분당 요청 수 같은 속도 제한과 이번 달 실제 결제 상한도 같은 칸으로 관리하니, 한 번의 예약이 모든 한도를 함께 확인합니다.

그 밖에:

- 소셜 다음 페이지 커서는 그것을 준 공급자에 묶여 같은 공급자로만 갑니다.
- 로컬·사설 주소(`127.0.0.1`, `169.254.169.254` 등)는 추출하기 전에 막습니다.
- 같은 요청은 캐시합니다(추출 30분, 검색 10분, 소셜 5분). 캐시가 요청의 공급자 조건을 어기면 쓰지 않습니다.

## 지원 공급자

추출 26곳, 검색 25곳, 소셜 12곳(한 공급자가 여러 작업을 지원). **실제 확인** 표시는 실제 키로 호출해 본 곳이고, 나머지는 공식 문서와 녹화한 응답으로 테스트했습니다. 키를 넣고 한 번씩 부르면서 확인을 늘려 갈 예정입니다.

<details>
<summary><b>43곳 전체 보기</b></summary>

| 공급자 | id | 작업 | 무료 한도 | 키 | 실제 확인 |
| --- | --- | --- | --- | --- | :---: |
| API Direct | `api_direct` | 소셜 (instagram, threads, tiktok, x) | 엔드포인트별 월 50회 | 필요 |  |
| Apify | `apify` | 소셜 (instagram, tiktok, x, youtube) | 월 $5 | 필요 |  |
| Bluesky public AppView | `bluesky` | 소셜 (bluesky) | 한도 없음 · 분당 300회 | 없음 | ✓ |
| Brave Search API | `brave` | 검색 | 월 1,000회 | 필요 |  |
| Bright Data | `brightdata` | 추출, 검색 | 월 5,000회 | 필요 | ✓ |
| Browserbase | `browserbase` | 추출, 검색 | 월 1,000회 · 분당 300회 | 필요 | ✓ |
| cloro | `cloro` | 검색 | 월 500 크레딧 | 필요 | ✓ |
| Cloudflare Browser Rendering | `cloudflare` | 추출 | 일 600초 · 분당 6회 | 필요 | ✓ |
| DataForSEO | `dataforseo` | 검색 | 가입 크레딧 $1 | 필요 |  |
| Decodo Web Data API | `decodo` | 추출, 검색 | 월 10,000회 | 필요 | ✓ |
| EnsembleData | `ensembledata` | 소셜 (tiktok, x) | 일 50 유닛 | 필요 |  |
| Exa | `exa` | 추출, 검색 | 월 $10 | 필요 | ✓ |
| Firecrawl | `firecrawl` | 추출, 검색 | 월 1,000 크레딧 · 분당 10회 | 필요 | ✓ |
| Geonode Scraper API | `geonode` | 추출, 검색 | 월 1,500회 | 필요 | ✓ |
| HasData | `hasdata` | 추출, 검색 | 월 1,000 크레딧 | 필요 |  |
| Hyperbrowser | `hyperbrowser` | 추출 | 가입 크레딧 5,000 | 필요 | ✓ |
| Jina Reader | `jina` | 추출 | 한도 없음 · 분당 20회 | 없음 | ✓ |
| Keenable | `keenable` | 추출, 검색 | 월 100,000회 · 분당 600회 | 필요 | ✓ |
| Linkup | `linkup` | 추출, 검색 | 월 $20 | 필요 | ✓ |
| Monocrawl | `monocrawl` | 추출, 검색, 소셜 (instagram, threads, tiktok, x, youtube) | 가입 크레딧 150 | 서비스 중단 |  |
| Nimble | `nimble` | 추출, 검색 | 월 5,000회 | 필요 | ✓ |
| Oxylabs Web Scraper API | `oxylabs` | 추출, 검색 | 자동 무료분 없음(체험은 문의) · 분당 600회 | 필요 |  |
| Parallel | `parallel` | 추출, 검색 | 월 $5 · 분당 600회 | 필요 | ✓ |
| Scrape.ly | `scrapely` | 소셜 (instagram, tiktok, x, youtube) | 월 $5 | 필요 | ✓ |
| ScraperAPI | `scraperapi` | 추출, 검색 | 월 1,000 크레딧 | 필요 | ✓ |
| Scrapfly | `scrapfly` | 추출 | 월 1,000 크레딧 | 필요 | ✓ |
| ScrapingAnt | `scrapingant` | 추출 | 월 10,000 크레딧 | 필요 | ✓ |
| ScrapingBee | `scrapingbee` | 추출, 검색 | 가입 크레딧 1,000 | 필요 |  |
| Scrapingdog | `scrapingdog` | 추출, 검색 | 가입 크레딧 100 | 필요 | ✓ |
| SearchApi.io | `searchapi` | 검색 | 가입 크레딧 100회 | 필요 | ✓ |
| SerpApi | `serpapi` | 검색 | 월 250회 · 시간당 50회 | 필요 |  |
| Serper | `serper` | 검색 | 가입 크레딧 2,500 | 필요 | ✓ |
| SocialData.tools | `socialdata` | 소셜 (x) | 한도 없음 · 분당 120회 | 필요 |  |
| SociaVault | `sociavault` | 소셜 (instagram, tiktok, youtube) | 가입 크레딧 50 | 필요 | ✓ |
| Steel | `steel` | 추출 | 가입 크레딧 $30 · 분당 20회 | 필요 | ✓ |
| Supadata | `supadata` | 소셜 (facebook, instagram, tiktok, x, youtube) | 월 100 크레딧 · 분당 60회 | 필요 | ✓ |
| Tavily | `tavily` | 추출, 검색 | 월 1,000 크레딧 · 분당 100회 | 필요 | ✓ |
| TikHub | `tikhub` | 소셜 (instagram, tiktok, x) | 가입 크레딧 $0.05 · 분당 600회 | 필요 | ✓ |
| ToolzerHub | `toolzerhub` | 소셜 (instagram) | 월 100 크레딧 · 분당 180회 | 필요 | ✓ |
| WebScraping.AI | `webscraping_ai` | 추출, 검색 | 월 2,000 | 필요 | ✓ |
| YouTube Data API v3 | `youtube` | 소셜 (youtube) | 일 10,000 유닛 | 필요 |  |
| ZenRows | `zenrows` | 추출 | 월 5,000 크레딧 | 필요 | ✓ |
| Zyte API | `zyte` | 추출, 검색 | 가입 크레딧 $5 · 분당 3,000회 | 필요 | ✓ |
</details>

키 말고 설정이 더 필요한 곳:

| 공급자 | 추가 설정 |
| --- | --- |
| Cloudflare | 환경 변수 `CLOUDFLARE_ACCOUNT_ID` |
| Bright Data | `BRIGHTDATA_UNLOCKER_ZONE`, `BRIGHTDATA_SERP_ZONE` (기본 `web_unlocker1`, `mcp_serp`) |
| Oxylabs | 키 자리에 `username:password` |
| DataForSEO | 키 자리에 `login:password` |

환경 변수 이름은 [.env.example](.env.example)에 모아 두었습니다. 키는 `FSA_<ID>_API_KEY` 환경 변수, 공급자 기본 환경 변수(예: `TAVILY_API_KEY`), OS 키체인 순으로 찾습니다. OS 키체인이 없는 곳(리눅스 서버, 컨테이너)에서는 소유자만 읽을 수 있는 `~/.freescraperapi/keys.json`에 저장합니다. 공급자 하나에 키 하나만 씁니다. 무료 한도를 늘리려고 계정을 여러 개 만드는 방식은 지원하지 않습니다.

## CLI

```bash
fsa extract https://peps.python.org/pep-0020/ --format markdown
fsa search "query" --limit 5 --strategy quality
fsa social youtube transcript https://youtu.be/...
fsa social bluesky posts bsky.app --cursor <next_cursor>
fsa search "query" --full              # 사용량, 시도 기록, 순위까지
fsa search "query" --spend allow_signup_credit --deny serpapi
fsa quota --sync                       # 공급자가 알려 주는 실제 잔량으로 원장을 맞춤
fsa providers --task search
fsa keys set tavily | keys list | keys rm tavily
fsa init                               # 처음 한 번: 무료 키 다섯 개 안내
```

`--remote http://host:8787`을 붙이면 같은 명령이 원격 `fsa serve`로 갑니다.

## HTTP API

```bash
curl -X POST localhost:8787/v1/search -H 'content-type: application/json' \
  -d '{"query": "llm routers", "limit": 5, "policy": {"strategy": "cheapest"}}'
```

| 경로 | 설명 |
| --- | --- |
| `POST /v1/extract`, `/v1/search`, `/v1/social` | 요청 필드와 선택 `policy` |
| `POST /v1/run` | `{"request": {...}, "policy": {...}}` |
| `POST /v1/route` | 부르지 않고 순위만 |
| `GET /v1/providers`, `GET /v1/quota`, `POST /v1/quota/sync` | 상태와 잔량 |
| `GET /v1/requests` | 최근 요청 기록 |
| `PUT`, `DELETE /v1/keys/{id}` | 키 저장·삭제 (저장하면 바로 잔량 확인) |

응답은 모두 같은 형식입니다: `{ok, data, meta: {request_id, provider, usage, cost_usd, cached, attempts, plan}, error}`. `policy`로 요청마다 `provider`, `allow`, `deny`, `strategy`, `spend`, `max_cost_usd`, `deadline_ms`, `max_attempts`, `use_cache`, `explain`을 바꿀 수 있습니다. 전체 스키마는 `/docs`에 있습니다.

## MCP

```bash
claude mcp add --scope user freescraperapi -- uvx --from git+https://github.com/Atipico1/freescraperapi fsa mcp
```

도구는 `web_extract`, `web_search`, `social_fetch`, `provider_quota` 네 개입니다. Claude Code, Cursor 같은 MCP 클라이언트가 같은 원장을 씁니다.

## Python SDK

```bash
uv add git+https://github.com/Atipico1/freescraperapi      # 또는: pip install git+https://github.com/Atipico1/freescraperapi
```

```python
from freescraperapi import Client

with Client() as fsa:                                    # 프로세스 안에서 실행
    page = fsa.extract("https://peps.python.org/pep-0020/")
    hits = fsa.search("llm routers", limit=5, strategy="cheapest")
    posts = fsa.social("bluesky", "posts", "bsky.app")
    more = fsa.social("bluesky", "posts", "bsky.app", cursor=posts.data.next_cursor)

with Client(base_url="http://127.0.0.1:8787", token="...") as fsa:   # 원격 fsa serve
    print(fsa.quota())
```

비동기는 `AsyncClient`를 씁니다.

## 설정

`~/.freescraperapi/config.toml` (처음 실행 때 생성, `FSA_HOME`으로 위치 변경)

```toml
[routing]
strategy = "balanced"
spend = "free_only"          # free_only | allow_signup_credit | allow_paid

[budget]
paid_usd_per_month = 0       # allow_paid일 때 실제 결제 상한. 원장의 칸 하나로 관리

[server]
# token = "..."              # 또는 FSA_SERVER_TOKEN. 127.0.0.1 밖으로 열려면 필수

[providers.firecrawl]
boost = 0.2                  # 순위 가산점. enabled = false로 끌 수 있음
```

## 한계

- 실제 키로 호출해 확인한 공급자는 [공급자 표](#지원-공급자)의 ✓ 표시를 보세요. 공급자마다 확인한 작업은 일부입니다.
- Monocrawl은 2026-12-05 기준 사이트와 API가 모두 `DEPLOYMENT_NOT_FOUND`(404)를 돌려줘 라우팅에서 뺐습니다.
- Bright Data, API Direct, Hyperbrowser는 무료분을 넘으면 과금되는지 확인되지 않아 기본(`free_only`) 라우팅에서 뺐습니다. 쓰려면 `--spend allow_paid`를 줍니다.
- 무료 한도와 단가는 2026-12 공식 문서 기준입니다. 공급자가 바꾸면 `src/freescraperapi/providers/<id>.py`의 `spec`을 고쳐야 합니다. 잔량 조회 API가 있는 곳은 `fsa quota --sync`가 실제 값으로 맞춥니다.
- 각 공급자의 이용 약관은 사용자가 지켜야 합니다. 이 도구는 사용자 본인의 키를 사용자 본인의 컴퓨터에서 씁니다.

## 개발

```bash
uv run pytest                  # 271개
```

공급자 하나는 `src/freescraperapi/providers/<id>.py` 파일 하나입니다. `spec`에 한도, 단가, 리셋 규칙을 적고 `estimate`, `call`과 선택 메서드 `fetch_quota`를 구현하면 레지스트리가 자동으로 찾습니다.

README 이미지는 `docs/assets/src/`의 HTML을 헤드리스 Chrome으로 찍어 만듭니다(배너 배경은 이미지 생성 모델로 만든 그림). 설계는 [docs/DESIGN.md](docs/DESIGN.md), 가입 자동화 검토는 [docs/SIGNUP_AUTOMATION.md](docs/SIGNUP_AUTOMATION.md), 공급자 조사는 [docs/DEVELOPMENT_PLAN.md](docs/DEVELOPMENT_PLAN.md)에 있습니다.

## 기여

이슈와 풀 리퀘스트를 환영합니다.

- 보내기 전에 `uv run pytest`가 통과해야 합니다. 테스트는 녹화한 응답을 써서 키나 네트워크가 필요 없습니다.
- 공급자 어댑터를 실제 키로 확인했다면 응답 모양을 반영한 테스트를 함께 넣어 주세요. 응답에 담긴 키와 개인정보는 지웁니다.
- 이슈와 커밋에 API 키를 붙이지 마세요.
- 무료 한도를 늘리려고 계정을 여러 개 쓰는 기능은 받지 않습니다.

## 라이선스

[MIT](LICENSE)
