#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""Inspect an audience retention curve locally. Input is position, then audience retention.

    python3 retention.py studio.csv --axis percent --unit percent --duration 36 --json
    python3 retention.py api.csv --axis ratio --unit ratio --duration 36 --transcript cues.srt

Units are required for unlabeled data. Percentages may exceed 100 on replay.
Drops are changes in percentage points, not counts of individual viewers.
"""
import argparse
import csv
import json
import math
import re
import importlib.util
from pathlib import Path

AXES = ("seconds", "percent", "ratio")
UNITS = ("percent", "ratio")


def _number(x):
    if isinstance(x, bool):
        raise ValueError("boolean in numeric data")
    try:
        n = float(x)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("invalid retention value") from None
    if not math.isfinite(n) or n < 0:
        raise ValueError("expected finite non-negative values")
    return n


def analyze(rows, duration=None, *, axis="seconds", unit="percent", cues=None, opening=None):
    """Process measured (position, retention) pairs, optionally matched with (s,e,text) cues."""
    if axis not in AXES or unit not in UNITS:
        raise ValueError("unrecognized units")
    if duration is not None:
        duration = _number(duration)
        if not duration:
            raise ValueError("duration must be positive")
    seconds = axis == "seconds" or duration is not None
    data = []
    for x, y in rows:
        x, y = _number(x), _number(y)
        if axis != "seconds":
            fraction = x if axis == "ratio" else x / 100
            if fraction > 1:
                raise ValueError("elapsed position outside the video")
            x = fraction * (duration if seconds else 100)
        elif duration and x > duration + 1e-6:
            raise ValueError("seconds exceed duration")
        if data and x <= data[-1][0]:
            raise ValueError("positions must be strictly increasing")
        data.append((x, _number(y * 100 if unit == "ratio" else y)))
    if len(data) < 8:
        raise ValueError("at least eight observations required")
    length = duration or data[-1][0]
    if opening is not None:
        if not seconds or _number(opening) <= 0:
            raise ValueError("a positive opening in seconds needs time units")
        cutoff = float(opening)
    elif seconds:
        cutoff = 3.0 if length <= 60 else 30.0
    else:
        cutoff = 10.0
    start = data[0][1]
    early = [y for x, y in data if x <= cutoff]
    if len(early) < 2:
        raise ValueError("insufficient observations in opening window")
    hook_leak = start - min(early)
    drops = []
    for (a, before), (b, after) in zip(data, data[1:]):
        lost = before - after
        if lost > 0.8:
            drops.append((_number(lost / (b - a)), a, b, lost))
    drops.sort(key=lambda item: -item[0])
    cliffs = [{"from": round(a, 3), "to": round(b, 3), "lost": round(lost, 2),
               "at_seconds": round(a, 3) if seconds else None}
              for _, a, b, lost in drops[:5]]
    # Weight uneven sampling by elapsed time, excluding the closing 10%.
    middle = [(x, y) for x, y in data if cutoff <= x <= length * 0.9]
    slide = None
    if len(middle) >= 2:
        a, b = middle[0], middle[-1]
        slide = round((a[1] - b[1]) / (b[0] - a[0]), 3)
        if not math.isfinite(slide):
            raise ValueError("invalid sampling interval")
    said = {}
    if cues and seconds:
        margin = 0.5 if length <= 60 else 4.0
        for c in cliffs:
            near = [text for s, e, text in cues if s <= c["to"] + margin and e >= c["from"] - margin]
            said[str(c["from"])] = " ".join(near)[:140]
    return {"points": len(data), "start": start, "end": data[-1][1],
            "hook_leak": round(hook_leak, 2), "opening": cutoff,
            "position_unit": "seconds" if seconds else "percent",
            "loss_unit": "percentage_points", "cliffs": cliffs,
            "slide_per_unit": slide, "said": said}


def _units(header, axis, unit):
    x, y = [s.replace(" ", "").lower() for s in header]
    if any(k in y for k in ("조회수", "시청자수", "viewcount", "views", "relativeretentionperformance", "count")):
        raise ValueError("expected retention, not counts or relative performance")
    xhint = ("ratio" if x == "elapsedvideotimeratio" else
             "percent" if "%" in x or "percent" in x else
             "seconds" if "second" in x or "초" in x else None)
    yhint = ("ratio" if y == "audiencewatchratio" else
             "percent" if "%" in y or "percent" in y else None)
    if (axis and xhint and axis != xhint) or (unit and yhint and unit != yhint):
        raise ValueError("specified units conflict with the header")
    axis, unit = axis or xhint, unit or yhint
    if not axis or not unit:
        raise ValueError("ambiguous CSV, specify --axis and --unit")
    return axis, unit


def load_csv(path, axis=None, unit=None):
    """Only the first two columns are read. Never shift cells around missing data."""
    with Path(path).open(newline="", encoding="utf-8-sig") as fh:
        records = [tuple(c.strip() for c in row[:2]) for row in csv.reader(fh) if row]
    if not records or any(len(row) != 2 for row in records):
        raise ValueError("missing CSV columns")
    first = records[0]
    numeric = lambda s: bool(re.fullmatch(r"[0-9,.+\-eE]+%?", s))
    if not any(numeric(s) for s in first):
        header = records.pop(0)
    else:
        header = tuple("%" if s.endswith("%") else "" for s in first)
    axis, unit = _units(header, axis, unit)
    rows = []
    for row in records:
        values = []
        for cell, role in zip(row, (axis, unit)):
            if cell.endswith("%") and role != "percent":
                raise ValueError("unexpected percent notation")
            value = cell.removesuffix("%").replace(",", ".")
            values.append(_number(value))
        rows.append(tuple(values))
    return rows, axis, unit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--axis", choices=AXES)
    parser.add_argument("--unit", choices=UNITS)
    parser.add_argument("--duration", type=float)
    parser.add_argument("--opening", type=float)
    parser.add_argument("--transcript", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        rows, axis, unit = load_csv(args.file, args.axis, args.unit)
        cues = None
        if args.transcript:
            neighbor = Path(__file__).resolve().parents[1] / "yt-edit/deadair.py"
            if neighbor.resolve() != neighbor:
                raise ValueError("Unexpected skill module path")
            spec = importlib.util.spec_from_file_location("_yt_deadair", neighbor)
            other = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(other)
            load = other.load
            cues = load(args.transcript)
        result = analyze(rows, args.duration, axis=axis, unit=unit, cues=cues, opening=args.opening)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    if args.json:
        print(json.dumps(result, ensure_ascii=False, allow_nan=False, indent=1))
        return
    print(f"{result['points']} points, opening {result['opening']} {result['position_unit']}")
    print(f"HOOK LEAK   {result['hook_leak']} pp")
    print("CLIFFS")
    for c in result["cliffs"]:
        print(f"    -{c['lost']} pp   {c['from']}–{c['to']} {result['position_unit']}"
              f"   {result['said'].get(str(c['from']), '')}")
    print("SLIDE", result["slide_per_unit"], "pp per", result["position_unit"])


if __name__ == "__main__":
    main()
