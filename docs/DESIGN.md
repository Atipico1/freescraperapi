# FreeScraperAPI 첫 버전 설계

2026-12-02 작성. [개발 기획서](DEVELOPMENT_PLAN.md)의 45개 후보와 할당량 원칙을 이어받아 첫 버전(MVP)의 범위, 구조, 타입과 구현 순서를 정한다. 가입·키 발급 보조는 [SIGNUP_AUTOMATION.md](SIGNUP_AUTOMATION.md)에 따로 둔다.

## 0. 구현 결과 (2026-12-02 갱신)

단계를 나누지 않고 공급자 전체와 네 진입점(CLI, HTTP, MCP, SDK)을 한 번에 구현했다. 아래 설계와 달라진 점을 먼저 적는다. 나머지 절은 처음 설계 기록으로 남긴다.

- **실제 모듈.** `types.py`(요청·응답 봉투), `providers/base.py`(계약)와 `providers/<id>.py` 40개, `registry.py`(자동 발견), `quota/periods.py`(한도 창 계산), `quota/ledger.py`(원장), `store.py`(성공률·쿨다운·가입 기준일·캐시), `routing/planner.py`(순수 순위 함수), `engine.py`(실행 루프와 상태 조회), `sdk.py`, `server.py`, `mcp_server.py`, `cli.py`, `keys.py`, `guard.py`, `config.py`.
- **한도 정의는 TOML이 아니라 각 공급자 파일의 `spec`에 둔다.** 한도, 단가, 리셋 규칙, 품질, 지원 소셜 작업이 어댑터 코드 옆에 있어야 요금표가 바뀔 때 한 파일만 고치면 된다.
- **속도 제한도 원장 버킷이다.** `minute`·`hour` 기간의 한도를 월 크레딧과 같은 방식으로 예약하므로, 여러 프로세스가 함께 써도 분당 한도를 넘지 않는다. 한 요청의 모든 버킷은 한 트랜잭션에서 모두 잡히거나 하나도 안 잡힌다.
- **실제 결제 상한도 버킷이다.** `budget/paid_usd/<월>` 버킷의 크기는 설정의 `paid_usd_per_month`이고, 유료 한도를 쓰는 요청은 그 금액을 이 버킷에도 예약한다.
- **전략 네 가지.** `balanced`, `cheapest`, `quality`, `fastest` 중 하나를 고르고, 점수식은 `routing/planner.py` 맨 위에 있다. 한도 부족, 허용하지 않은 지출 종류, 키 없음, 쿨다운은 점수를 깎는 게 아니라 후보에서 뺀다.
- **소셜 커서.** 공급자 id와 원래 커서를 base64로 감싼 값이다. 커서가 오면 그 공급자로 고정하고 재시도하지 않는다.
- **가입일 기준 리셋.** `fsa quota --sync`가 공급자에게 기간 시작일을 받으면(예: Firecrawl `billingPeriodStart`) `anchor`로 저장하고, 그 뒤 월 버킷을 그 날짜 기준으로 나눈다. 받지 못하면 매달 1일 기준으로 근사한다.
- **검증 상태.** 실제 호출로 확인한 공급자는 Firecrawl(추출·검색·잔량 조회), Jina(추출), Bluesky(프로필·게시물·커서)다. 나머지 `verified=False` 어댑터는 공식 문서로 만든 응답 녹화로만 테스트했다. 키를 넣고 공급자마다 한 번씩 호출해 확인해야 한다.

## 1. MVP 범위

### 무엇부터 하나: 웹 추출과 검색 먼저, 소셜은 두 번째

| 영역 | 순서 | 이유 |
| --- | --- | --- |
| URL 추출 (`extract`) | 1차 | 입력(URL)과 출력(마크다운·텍스트)이 공급자마다 거의 같다. 무키 공급자(Jina Reader)가 있어 키 없이도 첫 실행이 된다 |
| 웹 검색 (`search`) | 1차 | 결과 형식이 `title·url·snippet`으로 수렴한다. 무료 한도가 크고 가입이 쉬운 공급자가 몰려 있다 |
| 공개 소셜 (`social`) | 2차 | 플랫폼 × 작업마다 스키마가 달라 정규화 비용이 크다. 커서를 공급자에 묶어야 해 라우팅 규칙도 더 복잡하다. 코어가 굳은 뒤 붙인다 |

추출·검색 두 작업으로 라우터의 핵심(선택 → 예약 → 호출 → 정산 → 폴백)을 모두 검증할 수 있다. 소셜은 같은 코어 위에 작업 종류만 늘리면 된다.

### 첫 공급자 4곳 (+ 2차 후보)

기준: 정기 리셋되는 무료 한도가 문서로 확인됨, 구글 로그인 등으로 가입이 쉬움, 카드 등록 없음, 결과 품질이 검증된 편, 초과 과금이 기본으로 막혀 있음.

| 공급자 | 작업 | 무료 한도 (기획서 기준) | 고른 이유 |
| --- | --- | --- | --- |
| Jina Reader | extract | 무키 20 RPM, 키 있으면 더 큼 | 키 없이 바로 동작. 첫 실행·폴백 최후 순위 |
| Firecrawl | extract, search | 월 1,000 공유 크레딧 | 추출 품질 기준점. 추출과 검색이 한 잔액을 나눠 써서 공유 버킷 검증에 좋다 |
| Tavily | search, extract | 월 1,000 공유 크레딧 | LLM용 검색 표준. 크레딧 배수(기본·고급)와 묶음 과금(Extract 5 URL당 1) 검증용 |
| Exa | search, extract | 월 $10 공유 | 금액형 잔액(달러)을 원장에서 다루는 경로 검증용 |

Brave Search는 무료 플랜도 카드 등록이 필요하고 검색 결과 캐시를 금지해 2차로 미뤘다([SIGNUP_AUTOMATION.md](SIGNUP_AUTOMATION.md)). Firecrawl·Tavily는 키 없이 쓰는 모드(IP별 속도 제한)도 있어 Jina와 함께 무키 폴백 후보가 된다. 무키 모드는 별도 한도로 카탈로그에 넣되 계정 한도와 합산하지 않는다.

2차 후보(MVP 뒤 바로): **Brave Search**, **ZenRows**·**ScrapingAnt**(추출, 월 5,000·10,000 크레딧), **Keenable**(월 10만 요청, 품질 확인 필요), **API Direct**·**Supadata**·**YouTube Data API**(소셜 시작점). Bright Data는 공식 에이전트 가입 경로가 있고 Web Unlocker 무료 월 5,000건은 KYC 없이 쓸 수 있어 2차에 넣는다. 가입 조건을 아직 확인하지 않은 Decodo와 비동기 작업형인 Apify는 3차로 미룬다.

### MVP에 넣지 않는 것

유료 호출과 가입 크레딧 사용(기본 꺼짐, 스위치만 만들어 둠), 소셜 작업, 원격 다중 사용자 서버, 웹 대시보드, 결과 영구 저장. 첫 배포는 **로컬 실행 + BYOK** 하나다.

## 2. 기술 선택

| 항목 | 선택 | 이유 |
| --- | --- | --- |
| 언어·런타임 | Python 3.12+, `uv` | 레퍼런스(WebRouter)와 같은 생태계. MCP 공식 SDK가 성숙했다 |
| HTTP 클라이언트 | `httpx` (async) | 타임아웃 단계 구분(connect·read)이 정산 판단에 필요하다 |
| 타입 | `pydantic` v2 | 세 진입점이 같은 스키마를 JSON Schema로 내보낸다 |
| 원장·캐시 | SQLite (WAL) | 로컬 단일 파일. `BEGIN IMMEDIATE`로 멀티프로세스 예약을 원자적으로 처리한다 |
| HTTP 서버 | FastAPI + uvicorn | pydantic 모델을 그대로 OpenAPI로 |
| CLI | Typer | |
| MCP | `mcp` 공식 SDK (FastMCP, stdio) | |
| 키 저장 | OS 키체인(`keyring`) 기본, 환경 변수가 우선 | 평문 설정 파일에 키를 쓰지 않는다 |

## 3. 모듈 경계

```
src/freescraperapi/
  types.py            # 요청·응답·오류·사용량 공통 타입 (의존성 없음)
  engine.py           # Engine: 세 진입점이 부르는 유일한 파사드
  routing/
    planner.py        # 후보 어댑터 고르기·정렬 (순수 함수)
    executor.py       # 예약 → 호출 → 정산 → 폴백 루프, 기한 관리
  quota/
    catalog.py        # 공급자별 한도 정의 로드 (catalog/*.toml)
    ledger.py         # SQLite 원장: reserve / settle / release / reconcile
  providers/
    base.py           # Adapter 프로토콜, 오류 분류 도우미
    jina.py firecrawl.py tavily.py exa.py brave.py
  keys/store.py       # 자격 증명 조회 (env → keyring), 로그 마스킹
  net/guard.py        # 공개 HTTP(S)만 허용, 리다이렉트 후 재검사 (SSRF 차단)
  cache.py            # 같은 요청 단기 캐시 (SQLite 같은 파일)
  surfaces/
    http.py cli.py mcp.py   # 얇은 껍데기. Engine 호출과 직렬화만
  onboard/            # 가입·키 발급 보조 (SIGNUP_AUTOMATION.md, MVP 뒤)
catalog/              # 공급자 한도·단가·리셋 규칙 (TOML, 코드와 분리)
```

의존 방향은 한쪽이다: `surfaces → engine → routing → (quota, providers, keys, net, cache) → types`. 어댑터는 원장을 모르고, 원장은 HTTP를 모른다. 공급자 한도 숫자는 코드가 아니라 `catalog/*.toml`에 두어 요금표가 바뀌면 데이터만 고친다.

## 4. 공통 타입

```python
# types.py
Task = Literal["extract", "search"]            # 2차: "social"
ProviderId = NewType("ProviderId", str)        # "firecrawl"
AccountId = NewType("AccountId", str)          # "firecrawl:default" — 한 공급자에 키 여러 개(개인·회사)를 허용하되 기본은 1개

class ExtractRequest(BaseModel):
    task: Literal["extract"] = "extract"
    url: HttpUrl
    format: Literal["markdown", "text", "html"] = "markdown"
    render_js: bool = False                    # 지원 안 하는 어댑터는 후보에서 빠진다

class SearchRequest(BaseModel):
    task: Literal["search"] = "search"
    query: str
    limit: int = Field(10, ge=1, le=50)
    country: str | None = None                 # ISO 3166-1 alpha-2
    freshness: Literal["day", "week", "month", "year"] | None = None

class RoutePolicy(BaseModel):
    provider: ProviderId | None = None         # 지정하면 그 공급자만, 폴백 없음
    allow: list[ProviderId] | None = None
    deny: list[ProviderId] = []
    spend: Literal["free_only", "allow_signup_credit", "allow_paid"] = "free_only"
    deadline_ms: int = 30_000
    max_attempts: int = 3
    use_cache: bool = True

Request = Annotated[ExtractRequest | SearchRequest, Field(discriminator="task")]

class ExtractData(BaseModel):
    url: str                                   # 최종 URL (리다이렉트 후)
    title: str | None
    content: str
    format: str

class SearchHit(BaseModel):
    title: str
    url: str
    snippet: str | None
    published_at: datetime | None

class SearchData(BaseModel):
    hits: list[SearchHit]

class Usage(BaseModel):
    bucket: str                                # "firecrawl:default/credits/2026-12"
    amount: Decimal                            # 실제 차감량
    unit: Literal["request", "credit", "usd", "record", "second"]

class Attempt(BaseModel):
    provider: ProviderId
    outcome: Literal["ok", "quota_exhausted", "rate_limited", "transient", "empty", "not_found", "invalid", "auth", "uncertain"]
    ms: int
    detail: str | None = None

class Meta(BaseModel):
    request_id: str
    provider: ProviderId | None
    account: AccountId | None
    usage: Usage | None
    cached: bool
    attempts: list[Attempt]

class ErrorBody(BaseModel):
    code: Literal["invalid_input", "blocked_target", "not_found", "no_route", "all_failed", "deadline", "auth"]
    message: str

class Envelope(BaseModel, Generic[T]):
    ok: bool
    data: T | None
    meta: Meta
    error: ErrorBody | None
```

세 진입점 모두 `Envelope`를 그대로 내보낸다. HTTP는 `ok=false`일 때 `error.code`로 상태 코드를 정한다(`invalid_input`·`blocked_target` 400, `not_found` 404, `no_route` 409, `all_failed` 502, `deadline` 504). CLI는 기본으로 `data`만, `--full`이면 봉투 전체를 출력한다.

## 5. 공급자 어댑터 인터페이스

```python
# providers/base.py
class Cost(BaseModel):
    limit_id: str                              # catalog의 한도 id, 예: "credits"
    amount: Decimal                            # 최대 예상 차감량 (예약용)

class Support(NamedTuple):
    ok: bool
    reason: str | None = None                  # "render_js 미지원" 등, planner가 attempts에 남김

class ProviderReply(BaseModel):
    data: ExtractData | SearchData
    raw_cost_hint: dict | None = None          # 응답 헤더·본문에 공급자가 알려 준 사용량

class ProviderError(Exception):
    kind: Literal["quota_exhausted", "rate_limited", "transient", "not_found", "invalid", "auth", "uncertain"]
    retry_after_s: float | None
    charged: bool | None                       # 공급자가 실패에도 과금했는지 (모르면 None)

class Adapter(Protocol):
    id: ClassVar[ProviderId]
    tasks: ClassVar[frozenset[Task]]
    needs_key: ClassVar[bool]

    def supports(self, req: Request) -> Support: ...
    def estimate(self, req: Request) -> list[Cost]: ...                 # 예약할 최대량, 버킷 여러 개 가능
    async def call(self, req: Request, cred: Credential | None, http: httpx.AsyncClient, timeout_s: float) -> ProviderReply: ...
    def settle(self, req: Request, reply: ProviderReply | None, err: ProviderError | None) -> list[Cost]: ...  # 실제 차감량
```

규칙:

- `call`은 공급자 응답을 `ExtractData`·`SearchData`로 정규화하고, 실패는 반드시 `ProviderError(kind=…)`로 바꿔 던진다. HTTP 상태와 본문으로 종류를 나누는 공통 도우미를 `base.py`에 둔다(429 본문에 quota·credits 문구가 있으면 `quota_exhausted`, 없으면 `rate_limited`).
- 요청을 보낸 뒤 read 타임아웃이 나면 도달 여부를 모르므로 `uncertain`이다. connect 단계 실패는 `transient`(과금 없음)다.
- 결과가 비었으면 어댑터가 아니라 executor가 `empty`로 판정한다(검색 0건, 본문 50자 미만).

## 6. 원장과 무료 잔량 추적

### 데이터 모델

```sql
-- quota/ledger.py 가 만드는 테이블
CREATE TABLE bucket (
  key          TEXT PRIMARY KEY,     -- "{account}/{limit_id}/{period_start}"
  account      TEXT NOT NULL,
  limit_id     TEXT NOT NULL,
  period_start TEXT NOT NULL,        -- 공급자 리셋 기준 (UTC ISO)
  period_end   TEXT NOT NULL,
  cap          TEXT NOT NULL,        -- Decimal 문자열
  used         TEXT NOT NULL DEFAULT '0',
  reserved     TEXT NOT NULL DEFAULT '0',
  observed_remaining TEXT,           -- 공급자 API·헤더로 본 잔량 (있으면 cap-used보다 우선)
  observed_at  TEXT
);
CREATE TABLE reservation (
  id         TEXT PRIMARY KEY,
  bucket     TEXT NOT NULL REFERENCES bucket(key),
  amount     TEXT NOT NULL,
  state      TEXT NOT NULL,          -- held | settled | released | uncertain
  request_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  settled_amount TEXT
);
```

### 카탈로그 (한도 정의)

```toml
# catalog/firecrawl.toml
id = "firecrawl"
overage = "blocked"            # blocked | billed | unknown — unknown은 free_only 라우팅에서 제외
[[limits]]
id = "credits"
unit = "credit"
cap = 1000
period = "month"
reset = "account_anniversary"  # calendar_month_utc | account_anniversary | daily_pt | rolling | none
spend = "free"                 # free | signup_credit | paid
[[limits]]
id = "rpm"
unit = "request"
cap = 10
period = "minute"              # 속도 제한은 원장이 아니라 메모리 토큰 버킷으로 처리
```

### 연산

```python
class Ledger:
    def reserve(self, request_id: str, costs: list[Cost], account: AccountId, now: datetime) -> Reservation | Denied: ...
    def settle(self, res: Reservation, actual: list[Cost]) -> None: ...
    def release(self, res: Reservation) -> None: ...          # 확실히 과금 안 된 실패
    def mark_uncertain(self, res: Reservation) -> None: ...   # 잔량 복구하지 않고 대조 대기
    def observe(self, account: AccountId, limit_id: str, remaining: Decimal, at: datetime) -> None: ...
    def remaining(self, account: AccountId, limit_id: str, now: datetime) -> Decimal: ...
```

- `reserve`는 `BEGIN IMMEDIATE` 트랜잭션 안에서 `used + reserved + amount <= cap`(또는 `observed_remaining`이 더 작으면 그 값)을 확인하고 `reserved`를 올린다. 여러 프로세스(HTTP 서버, CLI, MCP)가 같은 파일을 써도 초과 예약이 생기지 않는다.
- 버킷 행은 현재 기간 키로 처음 쓸 때 만든다. 기간이 바뀌면 새 키가 되므로 따로 "리셋 작업"이 없다.
- `uncertain` 예약은 잔량에 계속 잡혀 있다. 공급자가 잔량 조회 API를 주면(`quota sync`) `observe`로 맞추고 `uncertain`을 `settled`로 닫는다. 조회 API가 없으면 기간 끝까지 보수적으로 둔다.
- 오래 걸린 `held` 예약(프로세스가 죽은 경우)은 기한 + 60초 뒤 `uncertain`으로 바꾼다.

## 7. 라우팅·재시도 규칙

### 후보 고르기 (`planner.py`, 순수 함수)

1. `policy.provider`가 있으면 그 어댑터 하나만. 결과든 오류든 그대로 돌려준다.
2. 작업을 지원하고 `supports(req).ok`이며 자격 증명이 있는(또는 무키) 어댑터만 남긴다.
3. `spend`보다 비싼 한도만 남은 어댑터, `overage = "unknown"`인 어댑터는 `free_only`에서 뺀다.
4. 쿨다운 중(최근 `rate_limited`·`auth`)인 어댑터를 뺀다.
5. 정렬: 사용자 우선순위(설정 파일) → **곧 리셋되는데 남은 한도**가 많은 순(안 쓰면 사라지는 몫 먼저) → 품질 점수(카탈로그 값, 무키 Jina는 맨 뒤) → 이름.

### 실행 (`executor.py`)

```
for adapter in plan[: policy.max_attempts]:
    if deadline 넘김: break
    res = ledger.reserve(estimate)          # 거절되면 attempts에 quota_exhausted, 다음
    try:   reply = await adapter.call(..., timeout = 남은 기한)
    except ProviderError as e:
        match e.kind:
          quota_exhausted → settle(e.charged) + 버킷 observe(0) → 다음
          rate_limited    → release + 쿨다운(retry_after) → 다음
          transient       → release → 다음
          uncertain       → mark_uncertain → 다음
          auth            → release + 그 계정 비활성 표시 → 다음
          not_found       → settle → 즉시 반환 (대상이 없다는 답은 폴백해도 같다)
          invalid         → release → 즉시 반환
    if empty(reply): settle → attempts에 empty → 다음 (마지막이면 빈 결과 반환)
    settle(adapter.settle(...)); return ok
return all_failed
```

- 잘못된 입력과 차단 대상(`net/guard.py`)은 어떤 공급자도 부르기 전에 돌려준다.
- 같은 요청 재시도는 공급자를 바꿔서만 한다. 한 공급자에 같은 요청을 두 번 보내지 않는다(이중 과금 방지).
- 캐시: `(task, 정규화한 요청)` 해시로 10분. 캐시 적중은 원장을 건드리지 않고 `meta.cached = true`. 약관이 결과 저장을 막는 공급자(Brave 등)는 카탈로그에 `cacheable = false`를 두고 그 결과는 캐시에 넣지 않는다.

## 8. 한 코어 위의 세 진입점

```python
# engine.py
class Engine:
    @classmethod
    def open(cls, home: Path | None = None) -> "Engine": ...   # ~/.freescraperapi/{config.toml,state.db}
    async def extract(self, req: ExtractRequest, policy: RoutePolicy = RoutePolicy()) -> Envelope[ExtractData]: ...
    async def search(self, req: SearchRequest, policy: RoutePolicy = RoutePolicy()) -> Envelope[SearchData]: ...
    def providers(self) -> list[ProviderStatus]: ...           # 키 유무, 쿨다운, 지원 작업
    def quota(self, now: datetime | None = None) -> list[BucketStatus]: ...
    async def sync_quota(self) -> list[BucketStatus]: ...      # 잔량 조회 API가 있는 공급자만
```

| 진입점 | 형태 | 비고 |
| --- | --- | --- |
| CLI | `fsa extract URL`, `fsa search QUERY`, `fsa providers`, `fsa quota [--sync]`, `fsa keys add PROVIDER` | 서버 없이 `Engine`을 프로세스 안에서 연다. 기본 출력 `data` JSON, `--full`이면 봉투 |
| HTTP | `POST /v1/extract`, `POST /v1/search`, `GET /v1/providers`, `GET /v1/quota` | `fsa serve --host 127.0.0.1`. 기본 로컬만 열고, 외부에 열면 로컬 토큰 필수 |
| MCP | 도구 `web_extract`, `web_search`, `provider_quota` | `fsa mcp` (stdio). 도구 입력 스키마는 pydantic 모델에서 생성 |

세 진입점은 같은 `state.db`를 쓰므로 어디서 호출해도 잔량이 하나로 맞는다. 진입점 코드에는 라우팅 판단을 두지 않는다.

## 9. 보안

- 키는 `FSA_<PROVIDER>_API_KEY` 환경 변수 → OS 키체인 순으로 찾는다. 설정 파일에는 계정 이름과 우선순위만 쓴다.
- 로그·오류 메시지·`meta`에서 키와 `Authorization`·쿼리 문자열의 `key=`·`api_key=`를 가린다.
- `net/guard.py`: 스킴은 http·https만. 호스트를 해석해 사설·루프백·링크로컬·메타데이터(169.254.169.254) 주소면 막는다. 공급자가 대신 가져오는 추출에도 입력 URL을 먼저 검사한다(공급자 쪽 SSRF는 막을 수 없지만 사용자 실수를 줄인다). Jina처럼 우리가 직접 리다이렉트를 따라가는 경로는 매 홉 재검사한다.

## 10. 구현 순서 (단계마다 확인할 수 있게)

| 단계 | 할 일 | 확인 방법 |
| --- | --- | --- |
| 0. 골격 | `pyproject.toml`, 패키지 구조, `types.py`, `Adapter` 프로토콜, 원장 | `uv run pytest` 통과. **이 커밋에 포함** |
| 1. 원장 | `reserve/settle/release/uncertain`, 기간 키, 멀티프로세스 예약 | 8개 프로세스가 cap 100 버킷에 동시에 1씩 200번 예약해도 성공이 정확히 100 (테스트 포함) |
| 2. 무키 경로 | `net/guard`, Jina 어댑터, `executor` 단일 공급자, CLI `fsa extract` | 키 없이 `fsa extract https://example.com`이 마크다운을 돌려준다. `http://127.0.0.1`·`http://169.254.169.254`는 호출 전에 `blocked_target` |
| 3. 키 공급자 3곳 | Firecrawl·Tavily·Exa 어댑터, `keys/store`, 카탈로그 TOML | 어댑터마다 녹화한 응답(정상·429 할당량·429 속도·5xx·read 타임아웃·빈 결과)으로 오류 분류 테스트. 실제 호출은 무료 한도에서 공급자당 1~2건 |
| 4. 폴백 | planner 정렬, 쿨다운, 기한, 캐시 | 가짜 어댑터 3개로 시나리오 테스트: 첫 공급자 할당량 소진 → 두 번째 성공, 사용량은 두 번째 버킷에만 |
| 5. HTTP·MCP | FastAPI·FastMCP 껍데기 | 같은 요청을 CLI·HTTP·MCP로 보내 `data` 스키마가 같고, `fsa quota`에 세 호출이 모두 잡힌다 |
| 6. 잔량 동기화 | 조회 API가 있는 공급자의 `sync_quota`, `uncertain` 대조 | 실제 계정 잔량과 원장 차이가 1단위 이내 |
| 7. 2차 공급자 | Keenable, API Direct, Supadata, YouTube Data API, `social` 작업 | 플랫폼·작업별 지원 범위가 `fsa providers`에 보이고 커서가 공급자에 묶인다 |
| 8. 가입 보조 | `fsa keys setup` (SIGNUP_AUTOMATION.md) | 공급자 1곳에서 로그인된 브라우저 → 키 저장까지 사람 클릭 1~2번 |

## 11. 열린 질문

- Tavily의 월 리셋이 달력 기준인지 가입일 기준인지: 실계정에서 확인 뒤 카탈로그에 적는다. Firecrawl은 2026-12-02 시험 가입으로 **가입 시각 기준 한 달**임을 확인했다(`reset = "account_anniversary"`).
- 공급자 잔량 조회 API: Firecrawl은 `GET https://api.firecrawl.dev/v2/team/credit-usage`가 크레딧을 쓰지 않고 `remainingCredits`, `planCredits`, `billingPeriodStart`, `billingPeriodEnd`를 돌려준다(실계정 확인). 키 검증과 `sync_quota`에 이것을 쓴다. Tavily와 Exa는 확인 필요. 없으면 원장 추정만 쓴다.
- 품질 점수: 처음엔 손으로 정하고, 단계 4 뒤 빈 결과율·지연을 모아 갱신한다.
