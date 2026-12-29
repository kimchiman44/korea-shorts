#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""Propose DEAD, FILLER and REPEAT edits from SRT, VTT or Whisper JSON.

    python3 deadair.py transcript.srt --floor 0.35 --json

Caption gaps are review cues. This tool does not cut audio or change any file.
"""
import argparse
import json
import math
import re
from pathlib import Path
from unicodedata import normalize

FILLER = re.compile(r"um+|uh+|er+|ah+|so|okay|ok|right|yeah|like|anyway|basically|actually|"
                    r"어+|음+|으+|그니까|그러니까|아+|저기|말하자면", re.I)


def norm(text):
    return re.findall(r"[가-힣a-z0-9']+", normalize("NFKC", text).lower())


def filler_only(text):
    text = re.sub(r"\b(you know|i mean|let me see|hold on)\b", "um", text, flags=re.I)
    tokens = norm(text)
    return bool(tokens) and all(FILLER.fullmatch(w) for w in tokens)


def parse_ts(value):
    ts = re.fullmatch(r"(?:(\d+):)?(\d{1,2}):(\d{2}(?:[.,]\d+)?)", value.strip())
    if not ts:
        raise ValueError("invalid timestamp")
    h, m, s = ts.groups()
    seconds = float(s.replace(",", "."))
    if seconds >= 60 or int(m) >= 60:
        raise ValueError("invalid timestamp")
    return int(h or 0) * 3600 + int(m) * 60 + seconds


def _subtitles(raw):
    # Blank lines delimit cues. Keep numeric text like '399' inside a cue.
    for block in re.split(r"\n\s*\n", raw.strip()):
        lines = block.splitlines()
        if not lines or lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION")):
            continue
        i = 0 if "-->" in lines[0] else 1
        if i >= len(lines) or "-->" not in lines[i]:
            continue
        left, right = lines[i].split("-->", 1)
        if not right.strip():
            raise ValueError("missing end time")
        text = " ".join(t.strip() for t in lines[i+1:])
        yield parse_ts(left), parse_ts(right.strip().split()[0]), text


def load(path):
    path = Path(path)
    raw = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        segs = data.get("segments") if isinstance(data, dict) else data
        if not isinstance(segs, list) or not all(isinstance(s, dict) for s in segs):
            raise ValueError("expected JSON segments")
        rows = ((s.get("start"), s.get("end"), s.get("text")) for s in segs)
    else:
        rows = _subtitles(raw)
    cues = []
    for start, end, text in rows:
        try:
            s, e = float(start), float(end)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("missing or invalid cue time") from None
        if not math.isfinite(e) or not 0 <= s < e or (cues and s < cues[-1][1]):
            raise ValueError("expected ordered, non-overlapping cues")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("empty cue")
        cues.append((s, e, text.strip()))
    if not cues:
        raise ValueError("no cues found")
    return cues


def analyze(cues, floor=0.45):
    if not math.isfinite(floor) or floor < 0 or not cues:
        raise ValueError("invalid gap threshold or empty transcript")
    cuts = []
    previous_speech = None
    for i, (s, e, text) in enumerate(cues):
        if i:
            gap = s - cues[i-1][1]
            if gap > floor:
                keep = floor / 2
                cuts.append({"kind": "DEAD", "start": round(cues[i-1][1] + keep, 3),
                             "end": round(s - keep, 3), "why": f"{gap:.2f}s gap"})
        if filler_only(text):
            cuts.append({"kind": "FILLER", "start": s, "end": e, "why": text[:48]})
        else:
            first = norm(text)[:5]
            if previous_speech is not None:
                a, b, words = previous_speech
                if len(first) >= 3 and first == words:
                    cuts.append({"kind": "REPEAT", "start": a, "end": b,
                                 "why": f'restart of "{" ".join(first)}"'})
            previous_speech = s, e, first
    cuts = sorted((c for c in cuts if c["end"] > c["start"]), key=lambda c: c["start"])
    removed = sum(c["end"] - c["start"] for c in cuts)
    duration = cues[-1][1]
    return {"duration": duration, "cuts": cuts, "removed": round(removed, 3),
            "out": round(duration - removed, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--floor", type=float, default=0.45)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        cues = load(args.file)
        result = analyze(cues, args.floor)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    result["source"] = str(args.file)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print(f"{result['duration']:.2f}s in, {len(cues)} cues, floor {args.floor}s")
    for c in result["cuts"]:
        print(f"    {c['kind']:<7} {c['start']:8.2f} -> {c['end']:8.2f}   {c['why']}")
    print(f"{len(result['cuts'])} candidates, {result['removed']}s, {result['out']}s out")


if __name__ == "__main__":
    main()
