#!/usr/bin/env python3
"""Cross-brand uniqueness check (Trybe runs similarity detection; never reuse shots across brands).

  python3 scripts/uniqueness.py <video.mp4> [--threshold 6]

Computes a 64-bit difference hash (dHash) for 1 frame per second and compares it against every
final export of OTHER brands under deliverables/. Any frame pair within the Hamming threshold
is flagged. Same-brand reuse is allowed. Exit 1 if any cross-brand match.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

from common import p


def dhashes(video: Path) -> list[int]:
    with tempfile.TemporaryDirectory() as td:
        subprocess.run(["ffmpeg", "-v", "error", "-i", str(video), "-vf", "fps=1,scale=9:8,format=gray",
                        f"{td}/f_%04d.png"], check=True)
        out = []
        for f in sorted(Path(td).glob("f_*.png")):
            im = Image.open(f)
            px = list(im.get_flattened_data() if hasattr(im, "get_flattened_data") else im.getdata())
            bits = 0
            for r in range(8):
                for c in range(8):
                    bits = (bits << 1) | (px[r * 9 + c] > px[r * 9 + c + 1])
            out.append(bits)
        return out


def brand_of(video: Path) -> str:
    rel = video.resolve().relative_to(p("deliverables"))
    return rel.parts[0]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--threshold", type=int, default=6)
    a = ap.parse_args()
    video = Path(a.video).resolve()
    mine = brand_of(video)
    hv = dhashes(video)
    hits = []
    for other in p("deliverables").glob("*/*/final/*.mp4"):
        if brand_of(other) == mine:
            continue
        theirs = dhashes(other)
        for i, h1 in enumerate(hv):
            for j, h2 in enumerate(theirs):
                if bin(h1 ^ h2).count("1") <= a.threshold:
                    hits.append(f"{video.name}@{i}s ~ {other.relative_to(p())}@{j}s")
    if hits:
        print("UNIQUENESS: FAIL (near-duplicate frames vs other brands)")
        for h in hits[:20]:
            print("  " + h)
        sys.exit(1)
    print(f"UNIQUENESS: PASS ({len(hv)} frames checked against other brands' finals)")


if __name__ == "__main__":
    main()
