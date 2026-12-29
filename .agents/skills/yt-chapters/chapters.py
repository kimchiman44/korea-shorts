#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""Propose chapter titles and check the timing rules from a timestamped transcript.

    python3 chapters.py transcript.srt --target 8 --json

The final cue end is the assumed duration. Structural validity alone cannot
enable YouTube chapters. Use long-form sources and check each proposed title.
"""
import argparse
import json
import importlib.util
from collections import Counter
from pathlib import Path

neighbor = Path(__file__).resolve().parents[1] / "yt-edit/deadair.py"
if neighbor.resolve() != neighbor:
    raise ValueError("Unexpected skill module path")
spec = importlib.util.spec_from_file_location("_yt_deadair", neighbor)
other = importlib.util.module_from_spec(spec)
spec.loader.exec_module(other)
load, norm = other.load, other.norm

STOP = set("the a an of for to in on and or is are was were be been with this that it as at by from "
           "you your i my we our they them he she but so if then than there here what which who how "
           "when where why not no yes do does did just really very like about into over out up down "
           "can could will would should have has had get got make made go going went one two "
           "이제 그럼 다음 오늘 우리 이것 그게 정말 먼저 어디 어떻게 이번 그런데 여러분".split())


def keywords(text):
    return [w for w in norm(text) if w not in STOP and len(w) >= (4 if w.isascii() else 2)]


def mmss(t):
    h, ms = divmod(int(t), 3600)
    m, s = divmod(ms, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def analyze(cues, target=7):
    if not cues or not 3 <= target <= 100:
        raise ValueError("expected cues and 3–100 candidate chapters")
    dur = cues[-1][1]
    candidates = []
    for i in range(1, len(cues)):
        gap = cues[i][0] - cues[i - 1][1]
        before = " ".join(c[2] for c in cues[max(0, i - 12):i])
        after = " ".join(c[2] for c in cues[i:i + 12])
        kb, ka = set(keywords(before)), set(keywords(after))
        shift = 1 - len(kb & ka) / len(kb | ka) if kb | ka else 0
        # Apply the ten-second constraint to the actual displayed integer label.
        candidates.append((gap * 1.6 + shift * 3.2, int(cues[i][0])))
    def choose(order):
        picked = [0]
        for _, start in order:
            if len(picked) >= target:
                break
            if dur - start >= 10 and all(abs(start - p) >= 10 for p in picked):
                picked.append(start)
        return sorted(picked)
    picked = choose(sorted(candidates, reverse=True))
    if len(picked) < 3:
        # A long central pause may have hidden a valid split at 10s and 20s.
        picked = choose(candidates)
    chapters = []
    for start, end in zip(picked, picked[1:] + [dur]):
        text = " ".join(c[2] for c in cues if start <= c[0] < end)
        words = Counter(keywords(text)).most_common(3)
        title = " ".join(w.capitalize() for w, _ in words) or "Section"
        chapters.append({"start": start, "label": mmss(start), "draft_title": title,
                         "seconds": round(end - start, 2)})
    ok = len(chapters) >= 3 and chapters[0]["start"] == 0 and all(c["seconds"] >= 10 for c in chapters)
    return {"valid": ok, "chapters": chapters}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--target", type=int, default=7)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = analyze(load(args.file), args.target)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    for c in result["chapters"]:
        print(f"  {c['label']} {c['draft_title']}")
    if not result["valid"]:
        print("INVALID. Need 3+ chapters starting 00:00, each at least 10s long.")
    print("Review titles and timings before pasting.")


if __name__ == "__main__":
    main()
