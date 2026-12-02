#!/usr/bin/env python3
"""Storyboard contact sheet from keyframe stills (one per shot), for Max's approval.

  python3 scripts/storyboard.py deliverables/<brand>/<ad-id> [--placeholder]

Reads storyboard/<shot_id>.png (keyframes generated cheaply first). With --placeholder, draws
grey cards instead ($0 dry run). Writes storyboard/contact_sheet.png.
"""
from __future__ import annotations

import argparse
import textwrap
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from common import load_yaml


def font(size: int):
    for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/Library/Fonts/Arial.ttf",
              "/System/Library/Fonts/Supplemental/Arial.ttf"):
        if Path(f).exists():
            return ImageFont.truetype(f, size)
    return ImageFont.load_default()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ad_dir")
    ap.add_argument("--placeholder", action="store_true")
    a = ap.parse_args()
    ad = Path(a.ad_dir)
    plan = load_yaml(ad / "shot_plan.yaml")
    sb = ad / "storyboard"
    sb.mkdir(exist_ok=True)
    tw, th, cap = 270, 480, 150
    shots = plan["shots"]
    cols = min(6, len(shots))
    rows = -(-len(shots) // cols)
    sheet = Image.new("RGB", (cols * (tw + 16) + 16, rows * (th + cap + 16) + 70), "white")
    d = ImageDraw.Draw(sheet)
    d.text((16, 18), f"STORYBOARD {plan['brand']} / {plan['ad_id']}  (keyframes: approve before any video generation)",
           fill="black", font=font(22))
    for i, s in enumerate(shots):
        x = 16 + (i % cols) * (tw + 16)
        y = 70 + (i // cols) * (th + cap + 16)
        kf = sb / f"{s['id']}.png"
        if kf.exists() and not a.placeholder:
            im = Image.open(kf).convert("RGB")
            im.thumbnail((tw, th))
            sheet.paste(im, (x + (tw - im.width) // 2, y))
        else:
            d.rectangle([x, y, x + tw, y + th], fill=(200, 200, 205))
            d.text((x + 12, y + th // 2 - 20), f"PLACEHOLDER\n{s['type']}", fill=(60, 60, 60), font=font(20))
        label = f"{s['id']}{' ['+s['hook']+']' if s.get('hook') else ''} {s['type']} {s['duration']}s"
        body = s.get("dialogue") or s.get("onscreen_text") or s.get("prompt", "")
        d.text((x, y + th + 6), label, fill="black", font=font(15))
        d.text((x, y + th + 28), "\n".join(textwrap.wrap(body, 34)[:5]), fill=(70, 70, 70), font=font(13))
    out = sb / "contact_sheet.png"
    sheet.save(out)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
