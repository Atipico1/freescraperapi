"""Renders docs/assets/demo.gif: `python3 docs/assets/src/demo.py` (needs Pillow, ffmpeg and a monospace font).

The outputs are from real runs of these commands, trimmed to fit."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H, PAD, LINE = 960, 540, 28, 24
BG, FG, MUTED, TEAL, AMBER = "#071a1f", "#e7f4f4", "#7f9ea3", "#5fe0d0", "#f2b544"
FONT = "/System/Library/Fonts/Menlo.ttc"
FPS = 15

SCENES = [
    ("fsa extract https://peps.python.org/pep-0020/", [
        ("# works with no API key", MUTED),
        ('"title": "PEP 20 – The Zen of Python | peps.python.org"', FG),
        ('"content": "... Beautiful is better than ugly.', FG),
        ("              Explicit is better than implicit.", FG),
        ('              Simple is better than complex. ..."', FG),
    ]),
    ('fsa search "model context protocol" --limit 3 --full', [
        ('"provider": "tavily"', TEAL),
        ("Model Context Protocol", FG),
        ("  https://en.wikipedia.org/wiki/Model_Context_Protocol", MUTED),
        ("What is Model Context Protocol (MCP)? A guide | Google Cloud", FG),
        ("  https://cloud.google.com/discover/what-is-model-context-protocol", MUTED),
    ]),
    ('fsa search "llm routers" --dry-run', [
        ("provider     eligible  score   reason", MUTED),
        ("tavily       True      0.6009", TEAL),
        ("keenable     True      0.5932", TEAL),
        ("brave        False             no API key", FG),
        ("brightdata   False             overage unknown: needs spend allow_paid", AMBER),
        ("serper       False             credits is signup_credit, policy free_only", AMBER),
    ]),
    ("claude mcp add --scope user freescraperapi -- \\\n    uvx --from git+https://github.com/Atipico1/freescraperapi fsa mcp", [
        ("# your agent now has web_extract, web_search,", MUTED),
        ("# social_fetch and provider_quota", MUTED),
    ]),
]


def main() -> None:
    font, bold = ImageFont.truetype(FONT, 16, index=0), ImageFont.truetype(FONT, 16, index=1)
    frames: list[tuple[Image.Image, float]] = []

    def draw(lines: list[tuple[str, str]], cursor: bool) -> Image.Image:
        img = Image.new("RGB", (W, H), BG)
        d = ImageDraw.Draw(img)
        for i, color in enumerate(("#ff5f57", "#febc2e", "#28c840")):
            d.ellipse((PAD + i * 22, 18, PAD + i * 22 + 12, 30), fill=color)
        d.text((W - PAD, 17), "FreeScraperAPI", font=font, fill=MUTED, anchor="ra")
        y = 56
        for text, color in lines:
            if text.startswith("$ "):
                d.text((PAD, y), "$", font=bold, fill=TEAL)
                d.text((PAD + 20, y), text[2:], font=bold, fill=FG)
            else:
                d.text((PAD, y), text, font=font, fill=color)
            y += LINE
        if cursor:
            text = lines[-1][0]
            x = PAD + 20 + d.textlength(text[2:], font=bold) if text.startswith("$ ") else PAD + d.textlength(text, font=font)
            d.rectangle((x + 2, y - LINE, x + 11, y - LINE + 18), fill=FG)
        return img

    for command, output in SCENES:
        typed = command.split("\n")
        done: list[tuple[str, str]] = []
        for n, part in enumerate(typed):
            prefix = "$ " if n == 0 else "  "
            for end in range(0, len(part) + 1, 3):
                frames.append((draw(done + [(prefix + part[:end], FG)], True), 1 / FPS))
            done.append((prefix + part, FG))
        frames.append((draw(done, True), 0.4))
        done.append(("", FG))
        for line in output:
            done.append(line)
            frames.append((draw(done, False), 0.12))
        frames.append((draw(done, False), 2.6))

    out = Path(__file__).resolve().parents[1] / "demo.gif"
    with tempfile.TemporaryDirectory() as tmp:
        listing = []
        for i, (img, seconds) in enumerate(frames):
            img.save(f"{tmp}/{i:04}.png")
            listing.append(f"file '{i:04}.png'\nduration {seconds:.3f}")
        listing.append(f"file '{len(frames) - 1:04}.png'")
        Path(tmp, "list.txt").write_text("\n".join(listing))
        subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-y", "-f", "concat", "-i", f"{tmp}/list.txt", "-vf",
                        "fps=15,split[a][b];[a]palettegen=max_colors=64[p];[b][p]paletteuse=dither=none", "-loop", "0",
                        str(out)], check=True)
    print(out, out.stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
