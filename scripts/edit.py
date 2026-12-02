#!/usr/bin/env python3
"""Assemble an ad from its shot plan: clips + voice + captions + on-screen text + AI disclosure,
loudness-normalised to -14 LUFS, one export per hook variant.

  python3 scripts/edit.py deliverables/<brand>/<ad-id> [--version 1] [--simulate] [--hooks h1,h2,h3]

Sources per shot (first match wins):
  shots/<shot_id>_final.mp4        keeper render from Runway (downloaded immediately)
  source: packshot_local           free local camera move over the real brand packshot (plan `refs[0]`)
  --simulate                       SMPTE colour bars + label (dry run, $0)
Audio per shot: audio/<shot_id>.wav (character voice line). Otherwise the clip's own audio if it
has native audio. Otherwise, with --simulate, espeak-ng speaks the line (test voice only). Otherwise silence.

Writes final/<brand>_<ad-id>_h<n>_v<version>.mp4 (+ .srt) and edits/manifest_h<n>_v<version>.json.
Clips are cached in edits/ so a revision only rebuilds the shots that changed.
`--qa-test-omit-disclosure` exists ONLY to plant a violation for QA tests (it writes to qa_tests/).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

from common import load_yaml, p

CLIP_RECIPE_VERSION = 2  # bump when build_clip() rendering changes, to invalidate cached clips


def sh(cmd: list[str]) -> str:
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"command failed: {' '.join(cmd[:6])} ...\n{r.stderr[-1500:]}")
    return r.stdout


def font_file(profile: dict) -> str | None:
    f = profile.get("export", {}).get("font")
    if f and Path(f).exists():
        return f
    if shutil.which("fc-match"):
        out = subprocess.run(["fc-match", "-f", "%{file}", "DejaVu Sans:bold"], capture_output=True, text=True).stdout
        if out and Path(out).exists():
            return out
    return None


def probe_duration(path: Path) -> float:
    return float(sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).strip())


def has_audio(path: Path) -> bool:
    return bool(sh(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                    "-of", "csv=p=0", str(path)]).strip())


def esc(path: Path) -> str:
    return str(path).replace("\\", "/").replace(":", "\\:").replace("'", "\\'")


def drawtext(textfile: Path, font: str | None, size: int, y: int, start: float, end: float,
             box_alpha: float = 0.55) -> str:
    ff = f"fontfile='{esc(Path(font))}':" if font else ""
    return (f"drawtext={ff}textfile='{esc(textfile)}':fontsize={size}:fontcolor=white:"
            f"line_spacing=8:box=1:boxcolor=black@{box_alpha}:boxborderw=14:"
            f"x=(w-text_w)/2:y={y}:enable='between(t,{start:.2f},{end:.2f})'")


def build_clip(ad: Path, shot: dict, plan: dict, simulate: bool, font: str | None, W: int, H: int, fps: int) -> tuple[Path, float]:
    sid = shot["id"]
    edits = ad / "edits"
    dur = float(shot["duration"])
    # --- audio source ---
    wav = ad / "audio" / f"{sid}.wav"
    if not wav.exists() and shot.get("dialogue") and simulate:
        wav.parent.mkdir(exist_ok=True)
        if not shutil.which("espeak-ng"):
            sys.exit("espeak-ng is missing (needed for simulated voice lines)")
        sh(["espeak-ng", "-v", shot.get("sim_voice", "en-us"), "-s", "165", "-w", str(wav), shot["dialogue"]])
    if wav.exists():
        dur = max(dur, probe_duration(wav) + 0.3)
    # --- video source ---
    final = ad / "shots" / f"{sid}_final.mp4"
    if final.exists():
        vin, vf_pre = ["-i", str(final)], "[0:v]"
        src = str(final.relative_to(ad))
    elif shot.get("source") == "packshot_local":
        img = p(shot["refs"][0])
        frames = int(dur * fps)
        vin = ["-loop", "1", "-t", f"{dur}", "-i", str(img)]
        vf_pre = (f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,"
                  f"pad={W}:{H}:(ow-iw)/2:(oh-ih)/2:color=0x{plan.get('bg_hex','EFEAE2')},"
                  f"zoompan=z='min(zoom+0.0007,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':"
                  f"d={frames}:s={W}x{H}:fps={fps}")
        src = f"packshot_local:{shot['refs'][0]}"
    elif simulate:
        label = edits / f"label_{sid}.txt"
        label.write_text(f"SIMULATED SHOT {sid}\n{shot['type']}\n{dur:.1f}s")
        vin = ["-f", "lavfi", "-i", f"smptehdbars=s={W}x{H}:r={fps}:d={dur}"]
        vf_pre = "[0:v]" + drawtext(label, font, 56, int(H * 0.27), 0, dur, 0.8) + ","
        vf_pre = vf_pre.rstrip(",")
        src = "simulated:smptehdbars"
    else:
        sys.exit(f"Shot {sid}: no shots/{sid}_final.mp4. Generate it (or use --simulate).")
    sep = "" if vf_pre.endswith("]") else ","
    vf = (f"{vf_pre}{sep}scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps={fps},"
          f"format=yuv420p,trim=duration={dur:.3f},setpts=PTS-STARTPTS[v]")
    if wav.exists():
        ain, af = ["-i", str(wav)], "[1:a]"
        asrc = str(wav.relative_to(ad))
    elif final.exists() and has_audio(final):
        ain, af = [], "[0:a]"
        asrc = "native"
    else:
        ain, af = ["-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"], "[1:a]"
        asrc = "silence"
    fc = f"{vf};{af}aresample=48000,aformat=channel_layouts=stereo,apad,atrim=duration={dur:.3f},asetpts=PTS-STARTPTS[a]"
    # cache key: rebuild only if inputs changed
    key = hashlib.sha1(json.dumps([CLIP_RECIPE_VERSION, shot, src, asrc, W, H, fps]).encode()).hexdigest()[:10]
    out = edits / f"clip_{sid}_{key}.mp4"
    if not out.exists():
        for old in edits.glob(f"clip_{sid}_*.mp4"):
            old.unlink()
        sh(["ffmpeg", "-y", "-v", "error", *vin, *ain, "-filter_complex", fc, "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-ar", "48000", "-ac", "2",
            "-t", f"{dur:.3f}", str(out)])
    return out, probe_duration(out)


def chunk_caption(text: str, start: float, end: float, words_per: int = 5) -> list[tuple[float, float, str]]:
    words = text.split()
    if not words:
        return []
    groups = [words[i:i + words_per] for i in range(0, len(words), words_per)]
    span = (end - start) / len(groups)
    return [(start + i * span, start + (i + 1) * span, textwrap.fill(" ".join(g), 22)) for i, g in enumerate(groups)]


def srt_time(t: float) -> str:
    ms = int(round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ad_dir")
    ap.add_argument("--version", type=int, default=1)
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--hooks", default="")
    ap.add_argument("--qa-test-omit-disclosure", action="store_true")
    a = ap.parse_args()

    ad = Path(a.ad_dir).resolve()
    plan = load_yaml(ad / "shot_plan.yaml")
    profile = load_yaml(p("config", "studio_profile.yaml"))
    ex = profile["export"]
    W, H, fps = ex["width"], ex["height"], ex["fps"]
    sz = ex["safe_zone_px"]
    font = font_file(profile)
    for d in ("edits", "final", "audio", "shots"):
        (ad / d).mkdir(exist_ok=True)

    hooks = [h for h in (a.hooks.split(",") if a.hooks else sorted({s["hook"] for s in plan["shots"] if s.get("hook")}))]
    if not hooks:
        hooks = ["h1"]
    disc = plan.get("disclosure") or {}
    disc_text = disc.get("text") or profile["brand_voice"]["disclosure_line_default"]

    outputs = []
    for hv in hooks:
        seq = [s for s in plan["shots"] if s.get("hook") in (None, hv)]
        clips, t, caps, texts = [], 0.0, [], []
        for s in seq:
            clip, d = build_clip(ad, s, plan, a.simulate, font, W, H, fps)
            clips.append(clip)
            line = s.get("caption") or s.get("dialogue") or ""
            caps += chunk_caption(line, t, t + d)
            if s.get("onscreen_text"):
                texts.append((t, t + d, s["onscreen_text"]))
            t += d
        total = t
        lst = ad / "edits" / f"concat_{hv}.txt"
        lst.write_text("".join(f"file '{c}'\n" for c in clips))
        concat = ad / "edits" / f"concat_{hv}.mp4"
        sh(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(concat)])

        # overlays (all text is added here, never generated inside the video)
        filters, manifest_overlays = [], []
        txt_y, disc_y = int(sz["top"] + 110), int(sz["top"] + 21)
        tdir = ad / "edits" / f"text_{hv}"
        tdir.mkdir(exist_ok=True)
        for i, (s0, s1, txt) in enumerate(caps):
            f = tdir / f"cap_{i:03d}.txt"; f.write_text(txt)
            est_h = 72 * (txt.count("\n") + 1) + 28
            y = H - sz["bottom"] - est_h - 12          # sit as low as the safe zone allows
            filters.append(drawtext(f, font, 54, y, s0, s1))
            manifest_overlays.append({"kind": "caption", "text": txt, "start": round(s0, 2), "end": round(s1, 2),
                                      "y": y, "est_h": est_h,
                                      "est_w": int(max(len(x) for x in txt.split("\n")) * 54 * 0.58) + 28})
        for i, (s0, s1, txt) in enumerate(texts):
            f = tdir / f"txt_{i:03d}.txt"; f.write_text(txt)
            filters.append(drawtext(f, font, 60, txt_y, s0, s1, 0.45))
            manifest_overlays.append({"kind": "onscreen_text", "text": txt, "start": round(s0, 2), "end": round(s1, 2),
                                      "y": txt_y, "est_h": 80, "est_w": int(len(txt) * 60 * 0.58)})
        omit = a.qa_test_omit_disclosure
        if not omit:
            f = tdir / "disclosure.txt"; f.write_text(disc_text)
            d_end = total if disc.get("end", "full") == "full" else float(disc["end"])
            filters.append(drawtext(f, font, 36, disc_y, 0, d_end, 0.6))
            manifest_overlays.append({"kind": "disclosure", "text": disc_text, "start": 0, "end": round(d_end, 2),
                                      "y": disc_y, "est_h": 64, "est_w": int(len(disc_text) * 36 * 0.58) + 28})
        vf = ",".join(filters) if filters else "null"
        outdir = (ad / "qa_tests") if omit else (ad / "final")
        outdir.mkdir(exist_ok=True)
        name = f"{plan['brand']}_{plan['ad_id']}_{hv}_v{a.version}" + ("_NO_DISCLOSURE" if omit else "")
        out = outdir / f"{name}.mp4"
        # two-pass loudness normalisation (single pass undershoots on clips that open silent)
        target = f"I={ex['loudness_lufs']}:TP=-1.5:LRA=11"
        m = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(concat), "-af", f"loudnorm={target}:print_format=json",
                            "-f", "null", "-"], capture_output=True, text=True).stderr
        meas = json.loads(m[m.rindex("{"):m.rindex("}") + 1])
        af = (f"loudnorm={target}:measured_I={meas['input_i']}:measured_TP={meas['input_tp']}:"
              f"measured_LRA={meas['input_lra']}:measured_thresh={meas['input_thresh']}:"
              f"offset={meas['target_offset']}:linear=true")
        sh(["ffmpeg", "-y", "-v", "error", "-i", str(concat), "-vf", vf,
            "-af", af, "-ar", "48000",
            "-c:v", ex["vcodec"], "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p", "-r", str(fps),
            "-c:a", ex["acodec"], "-b:a", "160k", "-movflags", "+faststart", str(out)])
        srt = out.with_suffix(".srt")
        srt.write_text("".join(f"{i+1}\n{srt_time(s0)} --> {srt_time(s1)}\n{txt}\n\n" for i, (s0, s1, txt) in enumerate(caps)))
        manifest = {"ad_id": plan["ad_id"], "brand": plan["brand"], "hook": hv, "version": a.version,
                    "output": str(out.relative_to(ad)), "duration": round(total, 2), "simulated": a.simulate,
                    "shots": [{"id": s["id"], "clip": c.name} for s, c in zip(seq, clips)],
                    "overlays": manifest_overlays, "frame": {"w": W, "h": H}, "safe_zone_px": sz,
                    "music": plan.get("music") or None}
        (ad / "edits" / f"manifest_{hv}_v{a.version}{'_NO_DISCLOSURE' if omit else ''}.json").write_text(json.dumps(manifest, indent=2))
        outputs.append(out)
        print(f"exported {out.relative_to(p())} ({total:.1f}s)")
    return outputs


if __name__ == "__main__":
    main()
