#!/usr/bin/env python3
"""Dry-run placeholder images ($0). Never used for real submissions.

  python3 scripts/placeholders.py packshot OUT.png --name "Brand Product"
  python3 scripts/placeholders.py character cast/<id>/refs --label "Name"   # front, 3/4, full-body cards
"""
from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from storyboard import font


def packshot(out: Path, name: str):
    im = Image.new("RGB", (1200, 1200), (239, 234, 226))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([430, 230, 770, 1000], radius=60, fill=(40, 90, 120))
    d.rounded_rectangle([470, 470, 730, 760], radius=20, fill=(245, 245, 240))
    d.text((490, 560), name[:14], fill=(20, 20, 20), font=font(34))
    d.text((40, 1130), "PLACEHOLDER PACKSHOT - dry run only", fill=(120, 120, 120), font=font(28))
    out.parent.mkdir(parents=True, exist_ok=True)
    im.save(out)
    print(f"wrote {out}")


def character(outdir: Path, label: str):
    outdir.mkdir(parents=True, exist_ok=True)
    for view in ("front", "three_quarter", "full_body"):
        im = Image.new("RGB", (768, 1365), (210, 214, 222))
        d = ImageDraw.Draw(im)
        d.ellipse([284, 250, 484, 470], fill=(150, 156, 170))
        d.rounded_rectangle([214, 490, 554, 1100 if view == "full_body" else 1365], radius=80, fill=(150, 156, 170))
        d.text((40, 40), f"PLACEHOLDER REF\n{label}\n{view}", fill=(40, 40, 40), font=font(40))
        im.save(outdir / f"{view}.png")
    print(f"wrote 3 placeholder refs in {outdir}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("kind", choices=["packshot", "character"])
    ap.add_argument("out")
    ap.add_argument("--name", default="Product")
    ap.add_argument("--label", default="Character")
    a = ap.parse_args()
    if a.kind == "packshot":
        packshot(Path(a.out), a.name)
    else:
        character(Path(a.out), a.label)


if __name__ == "__main__":
    main()
