# 가입·API 키 발급 자동화 가능성 검토

2026-12-02 조사. 공급자 공식 문서·약관과 일부 제3자 가입 테스트 자료를 읽었고, 실제 가입은 하지 않았다. "미확인"은 공식 문서에서 확인하지 못한 항목이다.

## 결론

- **"구글 메일 하나로 공급자 10곳을 5분 안에 완전 자동 가입"은 안 된다.** 가입 화면의 캡차(Turnstile·reCAPTCHA), Brave의 카드 등록, SerpApi의 문자 인증이 사람 손을 요구한다. Apify와 API Direct는 약관에서 자동 가입이나 키 자동 생성을 직접 금지한다.
- **"사람이 공급자마다 1~3번 클릭하는 반자동"이면 5분 안에 5~7곳이 현실적이다.** 브라우저가 이미 구글에 로그인돼 있으면, 사람은 "Google로 계속" 버튼과 승인 화면만 누르고 나머지(페이지 열기, 키 찾기, 검증, 저장)는 CLI가 한다.
- 다행히 공급자들이 에이전트용 공식 경로를 빠르게 늘리고 있다. Firecrawl(`firecrawl login --browser`), Keenable(기기 코드 로그인 API), Apify(`apify login`, 기기 코드), Bright Data(에이전트 가입 안내와 CLI 로그인), ZenRows(에이전트 가입 엔드포인트), YouTube(`gcloud`로 키 생성)는 브라우저 화면을 긁지 않고 키를 받을 수 있다. **설계는 이 공식 경로를 1순위로 쓰고, 화면 자동화는 그런 경로가 없는 공급자에만 쓴다.**
- 무료 한도를 늘리려는 다중 계정은 Apify·Brave·Tavily·ToolzerHub·SerpApi·YouTube가 약관으로 금지한다. 이 기능은 넣지 않는다.

## 공급자별 표

자동화: **완전**은 사람 확인 없이 키까지, **반자동**은 사람이 버튼·승인만 누름, **어려움**은 사람이 카드·문자 인증 등 실제 정보 입력을 해야 함.

| 공급자 | 가입 방식 | 키 받는 길 | 자동화 | 막히는 지점 | 약관 위험 |
| --- | --- | --- | --- | --- | --- |
| Firecrawl | 구글·GitHub·이메일, 카드 없음 | 가입 시 기본 키 자동 생성. 공식 `firecrawl login --browser`가 브라우저 인증 후 키 저장. 키 없는 모드도 있음 | 반자동 (가장 쉬움) | 가입 화면 reCAPTCHA 가능성(미확인) | 낮음. 에이전트는 공식 온보딩 경로를 쓰라고 안내 |
| Tavily | 구글·GitHub·이메일, 카드 없음 | 가입 시 기본 키 자동 생성(대시보드). `tvly login`은 MCP용 OAuth 토큰이라 기능이 제한돼, 정식 키는 대시보드에서 읽어야 함 | 반자동 | Auth0 화면의 Turnstile(제3자 자료) | 낮음. 약관상 계정 1개 원칙 |
| Exa | 구글·이메일, 카드 없음 | 대시보드 API Keys 화면. 에이전트 가입 미지원을 공식 문서에 명시 | 반자동 | Turnstile과 Vercel 봇 확인(제3자 자료) | 중간. 약관이 서비스에 대한 봇·자동화 사용을 넓게 금지. 사람이 있는 상태에서 화면 안내만 |
| Brave Search | 이메일+비밀번호, 이메일 인증. 무료도 **카드 등록 필수** | 플랜 활성화 후 직접 키 추가(자동 생성 없음) | 어려움 | 카드 입력, 이메일 인증 | 중간. "여러 계정으로 한도 우회" 명시 금지, 검색 결과 저장 금지 |
| Keenable | 구글·GitHub·이메일(제3자 자료), 카드 없음 | **기기 코드 로그인 API**: 링크와 코드를 보여 주고 사람이 승인하면 새 키가 돌아옴. `keenable login`도 같은 흐름 | 반자동 (거의 완전) | 계정 생성과 승인은 사람만 가능하다고 공식 명시 | 낮음 |
| Apify | 구글·GitHub·이메일, 카드 없음 | `apify login`(브라우저 확인) 또는 기기 코드 OAuth로 토큰 수령 | 반자동 | 이메일 가입 시 reCAPTCHA | **가입 자동화는 높음**: "봇이나 자동 방법으로 만든 계정은 허용하지 않는다", 다른 이메일이라도 개인 계정 여러 개 금지. 사람이 가입한 뒤 토큰만 받는 것은 낮음 |
| Supadata | 구글·GitHub·GitLab·이메일, 카드 없음 | 온보딩 중 키 자동 생성, 대시보드에서 읽음. 공식 키 발급 API 없음(미확인) | 반자동 | 확인된 차단 없음 | 낮음. 관련 조항 없음 |
| API Direct | 이메일 + 확인 링크. 구글 로그인 미확인 | 대시보드에서 직접 키 생성(자동 생성 없음, 한 번만 보임) | 반자동 (사람이 클릭해야 함) | 이메일 확인 | **스크립트로 하면 중간~높음**: "자동 수단으로 계정을 만들거나 API 키를 생성"을 금지. 키 생성 버튼은 사람이 누르게 해야 함 |
| ToolzerHub | 가입 방식 미확인, 카드 없음 | 가입 직후 대시보드에 키 표시. 무료 잔액 조회 API(`/v1/credits`) 있음 | 반자동 | 미확인 | 낮음. 단 "여러 계정에 호출을 나눠 한도 우회" 금지 |
| Bright Data | 이메일 등, 무료 Web Unlocker는 카드·KYC 없이 가능(개인 메일은 결제수단 확인을 요구할 수 있음) | 공식 에이전트 가입 안내(GitHub 또는 이메일 코드). 기존 계정은 CLI 로그인(브라우저·기기 코드) | 완전(GitHub 연결 시)~반자동 | 이메일 코드, 결제수단 확인 가능성 | 낮음. 가짜 계정·계정 공유 금지 |
| ZenRows | 구글·GitHub·이메일, 카드 없음 | 대시보드(키 최대 10개). 에이전트 가입 엔드포인트와 CLI 자동 발급은 에이전트 소유 새 계정을 만드는 방식이라 "본인 계정" 범위에는 대시보드가 맞음 | 반자동 | 미확인 | 낮음. 한도 우회용 다중 계정 금지(제3자 요약, 원문 미확인) |
| ScrapingAnt | 구글·GitHub·이메일, 카드 없음 | 대시보드 | 반자동 | 미확인 | 낮음~중간. "계정 1개" 조항 주장이 있으나 원문 미확인 |
| SerpApi | 구글·GitHub·이메일, 카드 없음 | 가입·인증 직후 대시보드에 키 | 어려움 | **문자(SMS) 전화 인증**(제3자 자료) | 중간. 사람·가구당 수량 제한, 무료 한도 회피 금지 |
| YouTube Data API | 구글 계정 | `gcloud projects create` → API 사용 설정 → `gcloud services api-keys create`로 키 생성 | 반자동 | 처음 한 번 콘솔에서 Google Cloud 약관 동의, `gcloud auth login` 브라우저 로그인. 결제 계정 요구 여부는 실제 확인 필요 | 프로젝트 1개는 낮음. **한도를 늘리려고 프로젝트 여러 개를 만들면 높음**(개발자 정책 위반) |

## 시험 가입 결과: Firecrawl (2026-12-02)

계정 주인이 맡겨 에이전트가 브라우저에서 처음부터 끝까지 진행했다. 계정은 구글에 로그인돼 있고 Firecrawl에 가입한 적 없는 것을 썼다.

| 단계 | 한 일 | 사람 필요 |
| --- | --- | --- |
| 1 | 가입 화면 열기 → "Continue with Google" | 아니오 |
| 2 | 구글 계정 선택 화면에서 계정 고르기 | 아니오 (브라우저에 이미 로그인된 계정) |
| 3 | 구글 동의 화면 "계속" | 아니오 |
| 4 | 온보딩 4단계: 소셜 팔로우 보너스(건너뜀), 알게 된 경로(건너뜀), 직무 선택 + **약관 동의 체크**(필수), 용도 선택 | 아니오 |
| 5 | 마지막 화면에 기본 키가 이미 만들어져 있음 → 화면에서 읽어 OS 키체인에 바로 저장(화면·로그에 출력하지 않음) | 아니오 |
| 6 | `GET /v2/team/credit-usage`로 검증: 잔량 1,000 / 1,000 크레딧, 기간은 가입 시각부터 한 달 | 아니오 |

- **걸린 시간**: 에이전트 작업만 약 2분(구글 버튼 클릭부터 키 저장까지). 처음 화면을 연 뒤 사람의 답을 기다린 시간을 넣으면 4분 45초.
- 캡차·이메일 인증·카드 요청은 없었다. 구글로 가입하니 이메일은 바로 인증된 상태였다.
- 예상과 달랐던 점: 약관 동의 체크와 4단계 온보딩이 추가로 있다. 화면 구성이 바뀌면 깨질 수 있는 부분이라, 자동화는 "버튼 이름으로 찾고, 못 찾으면 사람에게 넘기기"로 짜야 한다.
- 약관 동의는 사용자 본인이 위임했을 때만 에이전트가 체크한다. 기본은 사람에게 묻는다.
- 결론: 브라우저가 구글에 로그인돼 있으면 Firecrawl은 **사람 클릭 0번, 약 2분**이 된다. 같은 구조로 Tavily·Exa·Keenable까지 묶으면 5분 목표가 현실적이다(캡차가 뜨지 않는 경우).

## 제안 구조: `fsa keys setup`

사람이 직접 판단하거나 정보를 넣는 단계(가입 버튼, 약관·OAuth 승인, 캡차, 카드, 문자 인증)는 항상 사람이 한다. CLI는 그 앞뒤의 반복 작업만 맡는다.

```
fsa keys setup [--providers firecrawl,tavily,exa,keenable] [--browser ego|chrome]

1. 계획: 이미 키가 있는 공급자는 건너뛴다. 남은 공급자를 "공식 경로 → 대시보드 안내 → 수동" 순으로 묶는다.
2. 공식 경로 (브라우저 화면을 조작하지 않음)
   - Keenable: 기기 코드 요청 → 터미널에 링크·코드 표시 → 사람이 승인 → 키 수신
   - Firecrawl: 공식 CLI 로그인 흐름을 감싸 키 수신
   - YouTube: gcloud로 프로젝트·키 생성 (약관 동의가 필요하면 콘솔 페이지를 열고 기다림)
3. 대시보드 안내 (사용자의 로그인된 브라우저 프로필 사용)
   - 가입·로그인 페이지를 연다 → 사람이 "Google로 계속"과 승인을 누른다
   - 로그인이 끝나면 CLI가 API Keys 화면으로 이동해 기본 키를 읽는다
   - 키가 자동 생성되지 않는 공급자(API Direct 등)는 화면을 열어 두고 사람이 "Create API Key"를 누르기를 기다린다
   - 키를 읽을 수 없으면 사람이 붙여 넣는다 (클립보드 감시 옵션)
4. 검증: 키마다 과금 없는 호출(잔액·사용량 조회)이 있으면 그것으로 확인한다. 없으면 검증을 건너뛰고 첫 실제 호출에서 확인한다.
5. 저장: OS 키체인에 저장하고 원장에 계정을 등록한다. 키 값은 화면·로그에 앞 4자리만 보인다.
```

하지 않는 것: 캡차 풀기 서비스, 임시 이메일, 공급자당 계정 여러 개, 한도 소진 시 새 계정 만들기, 카드·전화번호 자동 입력, 약관이 금지한 공급자(Apify 가입, API Direct 키 생성)의 화면 자동 클릭.

이메일 인증 코드: 사용자가 Gmail 읽기 권한을 주면 인증 메일의 링크·코드를 찾아 보여 줄 수 있다. 다만 자동으로 링크를 누르는 것은 약관이 조용한 공급자에만 선택 옵션으로 두고 기본은 사람이 누른다.

## 5분 목표 판단

| 시나리오 | 사람이 할 일 | 예상 시간 |
| --- | --- | --- |
| MVP 묶음: Firecrawl, Tavily, Exa, Keenable (+ 키 없는 Jina) | 공급자마다 구글 버튼과 승인 1~2번 | **3~5분** |
| 위 + Supadata, ToolzerHub, ScrapingAnt, ZenRows | 같은 방식으로 4곳 추가 | 6~9분 |
| 위 + YouTube | 처음이면 Cloud 약관 동의 한 번 | +1~2분 |
| Brave, SerpApi, API Direct | 카드, 문자 인증, 이메일 확인과 키 생성 클릭 | 공급자당 2~4분, 5분 묶음에서 제외 |

추정은 브라우저가 이미 구글에 로그인된 상태, 캡차가 뜨지 않는 경우 기준이다. 캡차가 뜨면 사람이 풀고 공급자당 30초쯤 늘어난다. 실제 시간은 공급자 1곳 시험 가입으로 재야 한다.

## 출처

- Firecrawl: [CLI 문서](https://docs.firecrawl.dev/sdks/cli), [에이전트 온보딩](https://docs.firecrawl.dev/ai-onboarding), [약관](https://www.firecrawl.dev/terms-of-service)
- Tavily: [CLI](https://docs.tavily.com/documentation/tavily-cli), [키 없는 모드](https://docs.tavily.com/documentation/keyless), [약관](https://tavily.com/terms)
- Exa: [에이전트 안내](https://exa.ai/auth.md), [약관](https://exa.ai/terms-of-service), [결제](https://exa.ai/docs/admin/billing)
- Brave: [요금](https://api-dashboard.search.brave.com/documentation/pricing), [인증](https://api-dashboard.search.brave.com/documentation/guides/authentication), [약관](https://api-dashboard.search.brave.com/terms-of-service)
- Keenable: [인증·기기 로그인](https://docs.keenable.ai/authentication), [API 키](https://docs.keenable.ai/api-keys), [약관](https://keenable.ai/terms)
- Apify: [CLI 시작](https://docs.apify.com/cli/docs/quick-start), [에이전트 안내](https://apify.com/auth.md), [이용 약관](https://docs.apify.com/legal/general-terms-and-conditions)
- Supadata: [문서](https://docs.supadata.ai/), [약관](https://supadata.ai/legal/terms)
- API Direct: [API 키](https://apidirect.io/docs/api-keys), [약관](https://apidirect.io/terms)
- ToolzerHub: [인증](https://docs.toolzerhub.com/docs/authentication), [약관](https://toolzerhub.com/terms)
- Bright Data: [에이전트 가입](https://brightdata.com/blog/ai/agentic-registration), [무료 한도](https://docs.brightdata.com/general/account/billing-and-pricing/free-tier), [KYC](https://docs.brightdata.com/products/web-unlocker/kyc-and-access), [이용 정책](https://docs.brightdata.com/general/policy/acceptable-use-policy)
- ZenRows: [인증](https://docs.zenrows.com/authentication), [에이전트 안내](https://www.zenrows.com/SKILL.md), [약관](https://www.zenrows.com/legal/terms)
- ScrapingAnt: [API 기본](https://docs.scrapingant.com/api-basics), [약관](https://scrapingant.com/legal/terms-of-use)
- SerpApi: [요금](https://serpapi.com/pricing), [약관](https://serpapi.com/legal)
- YouTube: [API 키](https://docs.cloud.google.com/docs/authentication/api-keys), [개발자 정책](https://developers.google.com/youtube/terms/developer-policies)
- 제3자 가입 테스트: [skeletonkey](https://skeletonkey.run/apis/apify/), [talkshi signups](https://talkshi.com/signups.md)
