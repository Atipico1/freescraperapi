"""Writes docs/PROVIDERS.md and docs/PROVIDERS.ko.md from the registry: `uv run python site/providers_doc.py`.

Support, tiers marked free and verification come from the code, so the lists cannot drift from it.
The wording of each free tier is in site/free_tiers.json."""

import json
import re
from collections import defaultdict
from pathlib import Path

from freescraperapi import registry

ROOT = Path(__file__).resolve().parents[1]
FREE = json.loads((ROOT / "site" / "free_tiers.json").read_text())

# Card or phone needs seen at signup. Missing id: signed up without one. "?" means not checked.
CARD = {"parallel": "monthly free credit", "brave": "yes", "serpapi": "phone", "firecrawl": "?", "exa": "?", "brightdata": "?",
        "tikhub": "?", "keenable": "?", "cloudflare": "?", "jina": "-", "bluesky": "-", "api_direct": "?", "apify": "?",
        "ensembledata": "?", "hasdata": "?", "dataforseo": "?", "oxylabs": "?", "scrapingbee": "?", "socialdata": "?",
        "youtube": "?", "monocrawl": "-"}
NOT_TESTED = {"api_direct", "apify", "brave", "serpapi", "hasdata", "dataforseo", "ensembledata", "scrapingbee", "socialdata", "youtube", "oxylabs"}
SOCIAL_FIRST = ["instagram", "tiktok", "youtube", "x", "bluesky", "threads", "facebook", "reddit", "linkedin", "google_maps"]
OPS = ["profile", "posts", "post", "comments", "search", "transcript"]
PLATFORM = {"x": "X", "youtube": "YouTube", "tiktok": "TikTok", "google_maps": "Google Maps", "linkedin": "LinkedIn"}

T = {
    "en": {
        "title": "Supported providers", "ko_link": "[한국어](PROVIDERS.ko.md)",
        "intro": "FreeScraperAPI routes to {n} providers. {v} of them were called with a real key on 5 December 2026. Everything on this page is generated from the code (`uv run python site/providers_doc.py`), so it matches what `fsa providers` says.",
        "legend": "**Status.** ✅ called live with a real key. ⏸ built from the official docs and recorded responses, not called yet. ⛔ excluded, with the reason. **Card.** What signup asked for: nothing, a card, a phone number, or `?` for not checked. **Default routing.** Whether the router uses it while `spend = free_only`. A provider that may bill, or has no free allowance, needs `--spend allow_paid`.",
        "social": "Social data: who can fetch what", "social_note": "Rows are platforms, columns are operations. Each cell lists providers that can do it. Pass `--provider` to choose one.",
        "all": "All providers", "cols": ["Provider", "Covers", "Free tier", "Card", "Sign up", "Status", "Default routing"],
        "kinds": {"social": "social", "search": "search", "extract": "extract"}, "yes": "yes", "no": "no", "platform": "Platform",
        "ok": "✅ live", "todo": "⏸ not yet", "gone": "⛔ service shut down", "nokey": "none", "paidonly": "⛔ no default routing",
        "nocard": "no", "phone": "phone", "cardyes": "yes", "monthlycard": "card for the monthly credit", "unknown": "?", "dash": "-",
        "foot": "Free tiers and prices follow the official docs as of December 2026. If one changes, edit the `spec` in `src/freescraperapi/providers/<id>.py` and rerun the generator. What each free tier is worth in dollars is in [FREE_TIER_VALUE.md](FREE_TIER_VALUE.md).",
    },
    "ko": {
        "title": "지원 공급자", "ko_link": "[English](PROVIDERS.md)",
        "intro": "FreeScraperAPI는 공급자 {n}곳으로 요청을 보냅니다. 그중 {v}곳은 2026년 12월 5일에 실제 키로 호출해 확인했습니다. 이 문서는 코드에서 만들어지므로(`uv run python site/providers_doc.py`) `fsa providers`와 같은 내용입니다.",
        "legend": "**상태.** ✅ 실제 키로 호출해 확인함. ⏸ 공식 문서와 기록된 응답 기준으로 구현했고 아직 호출하지 않음. ⛔ 제외, 이유를 적음. **카드.** 가입할 때 요구한 것: 없음, 카드, 전화번호, `?`는 확인 안 함. **기본 라우팅.** `spend = free_only`일 때 라우터가 쓰는지 여부. 요금이 나올 수 있거나 무료 한도가 없는 곳은 `--spend allow_paid`가 필요합니다.",
        "social": "소셜 데이터: 어디서 무엇을 가져오나", "social_note": "행은 플랫폼, 열은 작업입니다. 칸마다 그 작업을 하는 공급자를 적었습니다. `--provider`로 하나를 고를 수 있습니다.",
        "all": "전체 공급자", "cols": ["공급자", "지원 범위", "무료 한도", "카드", "가입", "상태", "기본 라우팅"],
        "kinds": {"social": "소셜", "search": "검색", "extract": "추출"}, "yes": "예", "no": "아니요", "platform": "플랫폼",
        "ok": "✅ 확인함", "todo": "⏸ 미확인", "gone": "⛔ 서비스 종료", "nokey": "없음", "paidonly": "⛔ 기본 라우팅 아님",
        "nocard": "없음", "phone": "전화번호", "cardyes": "필요", "monthlycard": "월 무료분에 카드 필요", "unknown": "?", "dash": "-",
        "foot": "무료 한도와 가격은 2026년 12월 기준 공식 문서를 따릅니다. 바뀌면 `src/freescraperapi/providers/<id>.py`의 `spec`을 고치고 생성기를 다시 돌립니다. 무료 한도가 달러로 얼마인지는 [FREE_TIER_VALUE.ko.md](FREE_TIER_VALUE.ko.md)에 있습니다.",
    },
}
KO_FREE = [(r"requests/month", "요청/월"), (r"requests/day", "요청/일"), (r"credits/month", "크레딧/월"), (r"signup credit", "가입 크레딧"),
           (r"credits/day", "크레딧/일"), (r"units/day", "유닛/일"), (r"units/month", "유닛/월"), (r"\$(\d+) signup credit", r"가입 크레딧 $\1"),
           (r"per endpoint", "엔드포인트당"), (r"unlimited", "무제한"), (r"/month", "/월"), (r"/min\b", "/분"), (r"/hour", "/시간"), (r"/day", "/일"),
           (r"none by default \(trial on request\)", "기본 무료분 없음(체험은 문의)"), (r"s/day", "초/일")]


def free_text(pid: str, lang: str) -> str:
    t = FREE[pid]
    if lang == "ko":
        for a, b in KO_FREE:
            t = re.sub(a, b, t)
    return t


def covers(s, lang: str) -> str:
    out = []
    for t in ("search", "extract"):
        if t in s.tasks:
            out.append(T[lang]["kinds"][t])
    if "social" in s.tasks:
        plats = defaultdict(set)
        for pl, op in s.social:
            plats[pl].add(op)
        out.append(T[lang]["kinds"]["social"] + ": " + ", ".join(PLATFORM.get(p, p.capitalize()) for p in SOCIAL_FIRST if p in plats))
    return ", ".join(out)


def card(pid: str, lang: str) -> str:
    c = CARD.get(pid, "none"); t = T[lang]
    return {"none": t["nocard"], "yes": t["cardyes"], "phone": t["phone"], "?": t["unknown"], "-": t["dash"], "monthly free credit": t["monthlycard"]}[c]


def status(pid: str, s, lang: str) -> str:
    t = T[lang]
    if s.retired:
        return t["gone"]
    return t["ok"] if s.verified else t["todo"]


def usable(s) -> bool:
    return not s.retired and s.overage != "unknown" and any(lim.spend == "free" for lim in s.limits)


def build(lang: str) -> str:
    t = T[lang]
    providers = registry.load()
    n, v = len(providers), sum(p.spec.verified for p in providers.values())
    kind_order = {"social": 0, "search": 2, "extract": 1}
    def key(item):
        s = item[1].spec
        return (min(kind_order[x] for x in s.tasks) if "social" not in s.tasks else 0, not s.verified, s.name.lower())
    lines = [f"# {t['title']}", "", t["ko_link"], "", t["intro"].format(n=n, v=v), "", t["legend"], "", f"## {t['social']}", "", t["social_note"], ""]
    ops_present = [op for op in OPS if any(op == o for p in providers.values() for _, o in p.spec.social)]
    lines += ["| " + " | ".join([t["platform"], *ops_present]) + " |", "| --- " * (len(ops_present) + 1) + "|"]
    for pl in SOCIAL_FIRST:
        cells = []
        for op in ops_present:
            names = [p.spec.name for p in sorted(providers.values(), key=lambda p: (not p.spec.verified, p.spec.name.lower()))
                     if (pl, op) in p.spec.social and not p.spec.retired]
            cells.append(", ".join(f"{x}" for x in names) or "-")
        if any(c != "-" for c in cells):
            lines.append("| " + " | ".join([PLATFORM.get(pl, pl.capitalize()), *cells]) + " |")
    lines += ["", f"## {t['all']}", "", "| " + " | ".join(t["cols"]) + " |", "| --- " * len(t["cols"]) + "|"]
    for pid, p in sorted(providers.items(), key=key):
        s = p.spec
        signup = f"[{s.signup_url.split('//')[1].split('/')[0]}]({s.signup_url})" if s.signup_url and s.needs_key else (t["nokey"] if not s.needs_key else "-")
        routing = t["yes"] if usable(s) else t["no"]
        if not s.needs_key:
            card_text = t["dash"]
        else:
            card_text = card(pid, lang)
        lines.append("| " + " | ".join([f"**{s.name}** `{pid}`", covers(s, lang), free_text(pid, lang), card_text, signup, status(pid, s, lang), routing]) + " |")
    lines += ["", t["foot"], ""]
    return "\n".join(lines)


if __name__ == "__main__":
    for lang, name in (("en", "PROVIDERS.md"), ("ko", "PROVIDERS.ko.md")):
        (ROOT / "docs" / name).write_text(build(lang))
        print("wrote", name)
