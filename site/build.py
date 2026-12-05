"""Builds the landing page into site/public: `uv run python site/build.py` (needs ffmpeg for the demo video).

The provider table and the "who would answer" box come from the registry, so the page cannot drift from the code."""

import html
import json
import shutil
import subprocess
from pathlib import Path

from freescraperapi import registry

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site" / "public"
ASSETS = ROOT / "docs" / "assets"
GITHUB = "https://github.com/Atipico1/freescraperapi"
PACKAGE = "freescraperapi"


def readme_free_tiers() -> dict[str, str]:
    """The free tier wording is kept in one place, the README table."""
    rows = {}
    for line in (ROOT / "README.md").read_text().splitlines():
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) == 6 and cells[1].startswith("`"):
            rows[cells[1].strip("`")] = cells[3]
    return rows


def main() -> None:
    providers = registry.load()
    free = readme_free_tiers()
    missing = set(providers) - set(free)
    if missing:
        raise SystemExit(f"README table lacks {sorted(missing)}")
    data, rows = [], []
    for pid, p in sorted(providers.items(), key=lambda kv: (not kv[1].spec.verified, kv[1].spec.name.lower())):
        s = p.spec
        tasks = [t for t in ("extract", "search", "social") if t in s.tasks]
        usable = not s.retired and s.overage != "unknown" and any(lim.spend == "free" for lim in s.limits)
        data.append({"name": s.name, "tasks": tasks, "platforms": sorted({pl for pl, _ in s.social}),
                     "free": free[pid], "usable": usable})
        mark = "retired" if s.retired else "yes" if s.verified else "not yet"
        rows.append("<tr>" + "".join(f"<td>{html.escape(v)}</td>" for v in (s.name, ", ".join(tasks), free[pid], mark)) + "</tr>")
    page = (ROOT / "site" / "index.template.html").read_text()
    for key, value in {"__TOTAL__": str(len(providers)), "__VERIFIED__": str(sum(p.spec.verified for p in providers.values())),
                       "__ROWS__": "\n".join(rows), "__DATA__": json.dumps(data).replace("<", "\\u003c"),
                       "__GH__": GITHUB, "__PKG__": PACKAGE}.items():
        page = page.replace(key, value)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    (OUT / "index.html").write_text(page)
    ffmpeg = ["ffmpeg", "-v", "error", "-y", "-i"]
    subprocess.run([*ffmpeg, str(ASSETS / "demo.gif"), "-movflags", "+faststart", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", "-crf", "26", str(OUT / "demo.mp4")], check=True)
    subprocess.run([*ffmpeg, str(ASSETS / "demo.gif"), "-ss", "9", "-vf", "scale=960:-2",
                    "-frames:v", "1", str(OUT / "demo.jpg")], check=True)
    for name in ("dashboard-overview", "dashboard-route", "dashboard-activity"):
        subprocess.run([*ffmpeg, str(ASSETS / f"{name}.png"), "-vf", "scale=1600:-2", "-q:v", "4",
                        str(OUT / f"{name}.jpg")], check=True)
    print(OUT)


if __name__ == "__main__":
    main()
