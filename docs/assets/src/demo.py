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
    ("uvx freescraperapi social bluesky profile bsky.app", [
        ("# no API key needed for Bluesky", MUTED),
        ('"author": "bsky.app"', FG),
        ('"followers": 36040357, "posts": 930', FG),
    ]),
    ("fsa social instagram profile natgeo --full", [
        ('"author": "natgeo"  "full_name": "National Geographic"', FG),
        ('"followers": 267115911', FG),
        ('"provider": "toolzerhub"', TEAL),
        ('"usage": 1 credit, free tier', MUTED),
    ]),
    ("fsa social youtube transcript https://youtu.be/jNQXAC9IVRw", [
        ('"All right, so here we are, in front of the elephants"', FG),
        ('"the cool thing about these guys is that they have really..."', FG),
        ('"really really long trunks"', FG),
        ("# answered by supadata, 1 of 100 monthly credits", MUTED),
    ]),
    ("fsa social instagram profile natgeo --dry-run", [
        ("provider     eligible  score   reason", MUTED),
        ("toolzerhub   True      0.7346", TEAL),
        ("scrapely     True      0.5710", TEAL),
        ("supadata     False             instagram/profile not offered", FG),
        ("sociavault   False             credits is signup_credit, policy free_only", AMBER),
    ]),
    ("claude mcp add --scope user freescraperapi -- uvx freescraperapi mcp", [
        ("# your agent now has social_fetch, web_search,", MUTED),
        ("# web_extract and provider_quota", MUTED),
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
