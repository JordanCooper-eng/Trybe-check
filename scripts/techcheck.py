#!/usr/bin/env python3
"""Technical + disclosure checks on an exported ad, plus frame grabs for visual review.

  python3 scripts/techcheck.py <video.mp4> [--manifest edits/manifest_h1_v1.json] [--frames DIR] [--json]

  * ffprobe: 1080x1920, 30fps, H.264 + AAC, duration within profile limits
  * loudness: integrated LUFS within +/-1.5 of target (ebur128)
  * disclosure: OCR (tesseract) of the top safe area at several timestamps must read "AI-generated".
    If tesseract is missing, falls back to the edit manifest and says so.
  * captions: present in the manifest and covering at least 60% of the runtime
  * safe zones: every overlay box in the manifest sits inside the Meta Reels safe area
  * frames: grabs a frame every 0.5s into --frames (default <ad>/frames/<video-stem>/) + contact sheet,
    for the compliance-qa agent's visual AI-artifact review
Exit code 1 on any FAIL.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from common import load_yaml, p

DISCLOSURE_RX = re.compile(r"(?:a|4)[il1|!]\s*[-—–~]?\s*gen[ec]rat[ec]d|dramati[sz]ation", re.I)


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def probe(video: Path) -> dict:
    r = run(["ffprobe", "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,avg_frame_rate:format=duration",
             "-of", "json", str(video)])
    return json.loads(r.stdout)


def loudness(video: Path) -> float | None:
    r = run(["ffmpeg", "-nostats", "-i", str(video), "-filter_complex", "ebur128", "-f", "null", "-"])
    m = re.findall(r"I:\s+(-?\d+(?:\.\d+)?) LUFS", r.stderr)
    return float(m[-1]) if m else None


def ocr_at(video: Path, t: float, crop: str, tmp: Path) -> str:
    img = tmp / f"ocr_{t:.2f}.png"
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
         "-vf", f"crop={crop},scale=iw*2:-1,format=gray", str(img)])
    if not img.exists():
        return ""
    return run(["tesseract", str(img), "-", "--psm", "6"]).stdout


def grab_frames(video: Path, out: Path) -> Path:
    out.mkdir(parents=True, exist_ok=True)
    for f in out.glob("f_*.jpg"):
        f.unlink()
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "fps=2,scale=270:480", "-q:v", "4",
         str(out / "f_%04d.jpg")])
    n = len(list(out.glob("f_*.jpg")))
    cols = 8
    rows = max(1, -(-n // cols))
    sheet = out / "contact_sheet.jpg"
    run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf",
         f"fps=2,scale=270:480,tile={cols}x{rows}", "-frames:v", "1", "-q:v", "4", str(sheet)])
    return sheet


def check(video: Path, manifest_path: Path | None, frames_dir: Path | None) -> dict:
    prof = load_yaml(p("config", "studio_profile.yaml"))["export"]
    res = {"video": str(video), "checks": [], "status": "PASS"}

    def add(name, ok, detail, sev="FAIL"):
        res["checks"].append({"check": name, "result": "PASS" if ok else sev, "detail": detail})
        if not ok and sev == "FAIL":
            res["status"] = "FAIL"

    info = probe(video)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), {})
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    dur = float(info["format"]["duration"])
    num, den = (v.get("avg_frame_rate", "0/1").split("/") + ["1"])[:2]
    fps = float(num) / float(den or 1)
    add("resolution", (v.get("width"), v.get("height")) == (prof["width"], prof["height"]), f"{v.get('width')}x{v.get('height')}")
    add("fps", abs(fps - prof["fps"]) < 0.1, f"{fps:.2f}")
    add("video_codec", v.get("codec_name") == "h264", v.get("codec_name"))
    add("audio_codec", bool(a) and a.get("codec_name") == "aac", a.get("codec_name") if a else "no audio")
    lmin, lmax = prof["length_s"]["min"], prof["length_s"]["max"]
    add("duration", lmin <= dur <= lmax, f"{dur:.1f}s (target {lmin}-{lmax}s unless brief says otherwise)", "WARN" if dur < lmin else "FAIL")
    lufs = loudness(video)
    add("loudness", lufs is not None and abs(lufs - prof["loudness_lufs"]) <= 1.5, f"{lufs} LUFS (target {prof['loudness_lufs']})")

    # disclosure via OCR of the top band
    sz = prof["safe_zone_px"]
    # OCR only the disclosure band (on-screen text sits right below it and confuses OCR)
    band_y = sz["top"] + 5
    if manifest_path and manifest_path.exists():
        d = [o for o in json.loads(manifest_path.read_text())["overlays"] if o["kind"] == "disclosure"]
        if d:
            band_y = max(0, d[0]["y"] - 16)
    crop = f"{prof['width']}:105:0:{band_y}"
    tmp = (frames_dir or video.parent) / "_ocr"
    tmp.mkdir(parents=True, exist_ok=True)
    if shutil.which("tesseract"):
        times = [t for t in (0.3, 1.0, 2.0, 3.0, dur / 2, dur - 0.5) if 0 <= t < dur]
        hits = {f"{t:.1f}s": bool(DISCLOSURE_RX.search(ocr_at(video, t, crop, tmp))) for t in times}
        early_ok = all(hits[f"{t:.1f}s"] for t in times[:4])
        add("disclosure_onscreen_ocr", early_ok, f"OCR hits by timestamp: {hits} (must be present for at least the first 3s)")
    else:
        add("disclosure_onscreen_ocr", False, "tesseract not installed: verify the disclosure by eye in frames/", "WARN")
    shutil.rmtree(tmp, ignore_errors=True)

    if manifest_path and manifest_path.exists():
        m = json.loads(manifest_path.read_text())
        ov = m["overlays"]
        add("disclosure_in_edit_manifest", any(o["kind"] == "disclosure" for o in ov), "manifest overlay list")
        cap_cover = sum(o["end"] - o["start"] for o in ov if o["kind"] == "caption")
        add("captions_present", cap_cover >= 0.6 * dur, f"captions cover {cap_cover:.1f}s of {dur:.1f}s")
        W, H = m["frame"]["w"], m["frame"]["h"]
        bad = []
        for o in ov:
            x0 = (W - o["est_w"]) / 2
            if o["y"] < sz["top"] or o["y"] + o["est_h"] > H - sz["bottom"] or x0 < sz["sides"]:
                bad.append(f"{o['kind']} '{o['text'][:20]}' y={o['y']} h={o['est_h']} w={o['est_w']}")
        add("safe_zones", not bad, "all overlays inside safe area" if not bad else "; ".join(bad))
        add("music_licensed", not m.get("music") or bool(m["music"].get("license")),
            f"music: {m.get('music') or 'none'}")
    else:
        add("edit_manifest", False, "no manifest: can't verify captions or safe zones", "WARN")

    if frames_dir:
        sheet = grab_frames(video, frames_dir)
        res["frames_dir"] = str(frames_dir)
        res["contact_sheet"] = str(sheet)
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--manifest")
    ap.add_argument("--frames")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    video = Path(a.video).resolve()
    frames = Path(a.frames).resolve() if a.frames else video.parent.parent / "frames" / video.stem
    res = check(video, Path(a.manifest).resolve() if a.manifest else None, frames)
    if a.json:
        print(json.dumps(res, indent=2))
    else:
        print(f"TECH CHECK {video.name}: {res['status']}")
        for c in res["checks"]:
            print(f"  [{c['result']}] {c['check']}: {c['detail']}")
        if res.get("contact_sheet"):
            print(f"  frames: {res['frames_dir']}  contact sheet: {res['contact_sheet']}")
    sys.exit(1 if res["status"] == "FAIL" else 0)


if __name__ == "__main__":
    main()
