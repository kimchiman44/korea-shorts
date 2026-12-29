#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""title.py - lint a YouTube title and thumbnail pairing before you publish it.

    python3 title.py --title "..." --thumb "AI RAN IT"
    python3 title.py titles.txt            # one per line, ranked
    python3 title.py --title "..." --json

The pairing is the unit, not the title. A title that repeats the thumbnail text wastes half the
click surface, and that is the single most common mistake this checks for.
Length: YouTube truncates around 60 characters on desktop search and around 40 on a mobile home
feed. Both limits are reported because they are different failures - a desktop truncation loses the
tail, a mobile one can lose the subject.
"""
import argparse
import json
import re
from pathlib import Path
from unicodedata import normalize
DESKTOP, MOBILE, HARD = 60, 40, 100
VAGUE = {"amazing","incredible","insane","crazy","huge","massive","ultimate","best","powerful",
         "secret","revolutionary","mindblowing","epic","perfect","complete","everything"}
STOP = {"the","a","an","of","for","to","in","on","and","or","is","are","with","your","you","my","i",
        "this","that","it","how","what","why"}

VAGUE.update("충격 충격적인 경악 놀라운 대박 엄청난 무조건 역대급 상상초월 최고 세계최고".split())
STOP.update("이 저 그 오늘 왜 언제 어디 무엇 얼마나 어떻게 일까 을까 될까 이유".split())
PARTICLE = re.compile(r"([가-힣]{2,}?)(?:에서|으로|까지|부터|보다|처럼|에게|은|는|을|를|과|와|가|이|의|에|도|만)$")

def words(t):
    # Approximation. Stripping only one suffix limits damage to short names.
    tokens = re.findall(r"[가-힣a-z0-9']+", normalize("NFKC", t).lower())
    return [PARTICLE.sub(r"\1", w) for w in tokens]

def check(title, thumb=None):
    t = normalize("NFKC", title).strip()
    if isinstance(thumb, (list, tuple)):
        thumb = " ".join(thumb)
    n = len(t)
    issues, good = [], []
    if not re.search(r"[가-힣a-zA-Z0-9]", t):
        return {"title": t, "chars": n, "score": 0, "issues": [("empty", "제목 없음")], "good": []}
    if n > HARD: issues.append(("length", f"{n} characters - YouTube's hard limit is {HARD}"))
    elif n > DESKTOP: issues.append(("length", f"{n} characters - desktop search cuts near {DESKTOP}"))
    else: good.append(f"{n} characters, inside the {DESKTOP}-character desktop cut")
    if n > MOBILE:
        head = t[:MOBILE].rsplit(" ", 1)[0]
        issues.append(("mobile", f'a mobile feed shows about "{head}..." - check the subject survives'))
    caps = [w for w in t.split() if len(w) > 2 and w.isupper()]
    if len(caps) > 2: issues.append(("shouting", f"{len(caps)} all-caps words - two is the ceiling before it reads as spam"))
    elif caps: good.append(f"{len(caps)} all-caps word for emphasis")
    v = [w for w in words(t) if w in VAGUE]
    if v: issues.append(("vague", f"{', '.join(sorted(set(v)))} - swap for a number, a name or a date"))
    nums = re.findall(r"\d[\d,.]*%?", t)
    if nums: good.append(f"carries a concrete figure ({', '.join(nums[:3])})")
    elif not re.search("[가-힣]", t):
        issues.append(("no-number", "check that the subject is concrete"))
    elif not any(len(w) >= 2 and w not in STOP | VAGUE for w in words(t)):
        issues.append(("subject", "제목에 확인 가능한 소재를 넣으세요."))
    if t.endswith("?"): good.append("open question in the title")
    front = [w for w in words(t)[:3] if w not in STOP]
    if not front: issues.append(("front-load", "the first three words are all filler - move the subject forward"))
    if thumb:
        tw, hw = set(words(t)) - STOP, set(words(thumb)) - STOP
        shared = tw & hw
        if shared:
            issues.append(("duplicate", f"thumbnail repeats the title on {', '.join(sorted(shared))} - "
                                        "the thumbnail should say what the title does not"))
        else:
            good.append("thumbnail and title carry different words")
        if len(words(thumb)) > 3:
            issues.append(("thumb-length", f"{len(words(thumb))} words on the thumbnail - three is the ceiling at feed size"))
    # Preserve headroom so ordinary clean pairs do not all tie at 100.
    score = max(0, min(100, 80 - 14 * len(issues) + 3 * len(good)))
    return {"title": t, "chars": n, "score": score, "issues": issues, "good": good}
def show(r):
    print(f'\n  "{r["title"]}"')
    print(f"  {r['chars']} chars   score {r['score']}/100")
    for k, m in r["issues"]: print(f"    x  {k:<12} {m}")
    for m in r["good"]:      print(f"    ok              {m}")
def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--title")
    source.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--thumb")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    lines = args.file.read_text(encoding="utf-8-sig").splitlines() if args.file else [args.title]
    rows = [check(t, args.thumb) for t in lines if t.strip()]
    if not rows:
        parser.error("no titles")
    rows.sort(key=lambda r: -r["score"])
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
    else:
        for row in rows:
            show(row)

if __name__ == "__main__":
    main()
