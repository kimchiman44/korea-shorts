#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""Rank videos by each channel's own median and classify the title.

    python3 swipe.py collected.json --min 2.0 --json

Supply comparable publication windows, formats and audience ages. Titles and
URLs are data only. No downloads, uploads, or network discovery.
"""
import argparse
import json
import math
import statistics
import importlib.util
from collections import Counter, defaultdict
from pathlib import Path

neighbor = Path(__file__).resolve().parents[1] / "yt-script/hookscore.py"
if neighbor.resolve() != neighbor:
    raise ValueError("Unexpected skill module path")
spec = importlib.util.spec_from_file_location("_yt_hookscore", neighbor)
other = importlib.util.module_from_spec(spec)
spec.loader.exec_module(other)
hook_type = other.classify


def classify(title):
    return hook_type(title)[0]


def _views(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    if not math.isfinite(number) or number < 0 or not number.is_integer():
        return None
    return int(number)


def analyze(rows, minimum=1.5):
    """Compare four or more distinct, valid observations per channel."""
    if not math.isfinite(minimum) or minimum < 0:
        raise ValueError("invalid threshold")
    fallback = ""
    if isinstance(rows, dict):
        fallback = rows.get("channelId") or rows.get("channel")
        rows = rows.get("videos")
    if not isinstance(rows, (tuple, list)):
        raise ValueError("expected an array or a videos array")
    by = defaultdict(list)
    seen = set()
    skipped = Counter()
    for v in rows:
        if not isinstance(v, dict):
            skipped["invalid"] += 1
            continue
        ch = v.get("channelId") or v.get("channel") or fallback
        views = _views(v.get("views", v.get("viewCount")))
        title = v.get("title")
        if not isinstance(ch, str) or not ch.strip() or not isinstance(title, str) or not title.strip() or views is None:
            skipped["invalid"] += 1
            continue
        ch = ch.strip()
        url = v.get("url")
        url = url if isinstance(url, str) and url.startswith("https://") else ""
        identity = v.get("videoId") or url or title.strip()
        key = (ch, str(identity))
        if key in seen:
            skipped["duplicate"] += 1
            continue
        seen.add(key)
        by[ch].append((views, title.strip(), url))
    out, thin, zero = [], [], []
    for ch, vids in by.items():
        if len(vids) < 4:
            thin.append((ch, len(vids)))
            continue
        med = statistics.median(v[0] for v in vids)
        if med <= 0:
            zero.append(ch)
            continue
        for views, title, url in vids:
            multiple = views / med
            if multiple >= minimum:
                out.append({"channel": ch, "title": title, "views": views,
                            "median": med, "multiple": round(multiple, 2), "samples": len(vids),
                            "formula": classify(title), "url": url})
    out.sort(key=lambda r: (-r["multiple"], r["channel"], r["title"]))
    return {"outliers": out, "skipped_thin_channels": thin, "skipped_zero_median": zero,
            "skipped_rows": dict(skipped), "channels": len(by)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--min", type=float, default=1.5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        result = analyze(json.loads(args.file.read_text(encoding="utf-8-sig")), args.min)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=1))
        return
    print(f"{result['channels']} channels, outliers at {args.min}x or better")
    for r in result["outliers"][:25]:
        print(f"{r['multiple']:5.2f}x  {r['views']:>9,}  vs {r['median']:>9,} median   "
              f"{r['channel'][:22]:<22} {r['title'][:52]}  {r['formula']}")
    print("Skipped channels", result["skipped_thin_channels"], result["skipped_zero_median"])
    print("Skipped rows", result["skipped_rows"])
    for name, count in Counter(r["formula"] for r in result["outliers"]).most_common():
        print(f"{count:2d}  {name}")


if __name__ == "__main__":
    main()
