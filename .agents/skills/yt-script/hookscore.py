#!/usr/bin/env python3
# MIT, copyright (c) 2026 Jake Schincariol. Korean Shorts adaptation, see ../LICENSE.
"""hookscore.py - score a YouTube hook before you waste a take on it.

Five properties, 0-100 each, and a verdict that is 60% the mean and 40% the weakest one. The
weakest-link weighting is deliberate: a hook with four strong properties and one dead one is a hook
that leaks at the dead one, and averaging hides that.
    python3 hookscore.py hooks.txt            # one hook per line, ranked
    python3 hookscore.py --hook "one line"    # score a single hook
    python3 hookscore.py --json hooks.txt     # machine-readable
Korean and English signals are editorial prompts, not predictions of watch time or views.
"""
import argparse
import json
import re
from pathlib import Path
from unicodedata import normalize

FORMULAS = json.loads(Path(__file__).with_name("hooks.json").read_text(encoding="utf-8"))["hooks"]
FILLER = {"basically","actually","literally","just","really","very","so","kind","sort","like",
          "guys","hey","welcome","today","video","subscribe","channel"}
VAGUE = {"amazing","incredible","insane","crazy","huge","massive","game","changer","secret",
         "powerful","ultimate","best","revolutionary","mind","blowing","unbelievable"}
FILLER.update("일단 오늘은 안녕하세요 채널 구독 좋아요 사실 그냥 정말".split())
VAGUE.update("충격 충격적인 경악 놀라운 대박 엄청난 무조건 역대급 경이로운 놀라운 상상초월".split())
CONCRETE = re.compile(
    r"\d+(?:[.,]\d+)*(?:\s?[%배만억])?|(?:한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s?(?:개|장|번|척|대|가지|명|곳|줄)"
    r"|[일이삼사오육칠팔구십백천만억]{2,}\s?(?:년|미터|킬로|퍼센트|명|톤|원)")
YOU = re.compile(r"\b(you|your|you're|youre|yourself)\b|여러분|당신|우리|아버지|어르신|보셨|시겠|시나요|아세요|나요[?？]|을까요|볼까요", re.I)
STAKE = re.compile(
    r"\b(lose|lost|wasting|waste|quit|fail|broke|cost|risk|before|stop|never|die|dying|dead)\b"
    r"|사라지|남을|남긴|바뀌|변하|달라|잃|위험|가격|비용|차이|지켜|살아남|아끼|줄이|바꾼|버틴|견딘|없다면|빼면", re.I)
CURIOSITY = re.compile(
    r"\b(why|how|what|which|until|before|but|nobody|almost|except|reason|actually)\b"
    r"|왜|무엇|언제|몇|어떻게|얼마|어디|누구|그런데|하지만|이유|어느|뜻밖|다면|을까|일까|나요", re.I)
KOREAN = re.compile("[가-힣]")
def words(t):
    return re.findall(r"[가-힣a-z0-9'%$.]+", t.lower())

def specificity(t):
    w = words(t)
    if not w: return 0
    nums = len(CONCRETE.findall(t))
    vague = sum(1 for x in w if x in VAGUE)
    filler = sum(1 for x in w if x in FILLER)
    s = 34 + nums * 22 - vague * 16 - filler * 5
    if KOREAN.search(t):
        # Subject particles and common Korean units are hints, not a fact check.
        anchor = any(re.fullmatch(r"[가-힣]{2,}(?:에서|까지|보다|만|은|는|이|가|을|를|에)", x)
                     and x not in FILLER for x in w)
        s += 12 * anchor
    # proper nouns that are not sentence-initial read as named things
    s += min(18, 6 * sum(1 for x in t.split()[1:] if x[:1].isupper()))
    return max(0, min(100, s))
def address(t):
    n = len(YOU.findall(t))
    first = 30 if YOU.search(" ".join(t.split()[:6])) else 0
    invited = 10 if KOREAN.search(t) and t.endswith("?") else 0
    return max(0, min(100, 26 + n * 20 + first + invited))

def stakes(t):
    n = len(STAKE.findall(t))
    return max(0, min(100, 22 + n * 26 + (14 if CONCRETE.search(t) else 0)))
def curiosity(t):
    n = len(CURIOSITY.findall(t))
    q = 18 if t.strip().endswith("?") else 0
    # a hook that resolves itself has no gap left
    closed = -18 if re.search(r"\b(because|so that|which means)\b|때문입니다|때문이죠", t, re.I) else 0
    return max(0, min(100, 24 + n * 17 + q + closed))
def brevity(t):
    n = len(words(t))
    if n == 0: return 0
    if KOREAN.search(t):
        # A screen-space proxy only. F1 waveform QA is authoritative for timing.
        length = len(re.sub(r"[^가-힣a-zA-Z0-9]", "", t))
        return max(10, 100 - 8 * max(0, 7-length) - 4 * max(0, length-22))
    # 9-24 words is the band a spoken hook lands in at ~150wpm inside 10 seconds
    if 9 <= n <= 24: return 100
    if n < 9:  return max(30, 100 - (9 - n) * 11)
    return max(10, 100 - (n - 24) * 7)

PROPS = [("SPECIFICITY", specificity), ("ADDRESS", address), ("STAKES", stakes),
         ("CURIOSITY", curiosity), ("BREVITY", brevity)]
def classify(t):
    t = normalize("NFKC", t).strip().split("#", 1)[0].strip()[:512]
    best, hits = None, 0
    for f in FORMULAS:
        n = sum(1 for p in f["match"] if re.search(p, t, re.I))
        if n > hits: best, hits = f, n
    return (best["name"] if best else "Unclassified"), hits

def score(t):
    t = normalize("NFKC", t).strip()
    if not re.search("[가-힣a-zA-Z0-9]", t):
        return {name: 0 for name, _ in PROPS}, 0, "Unclassified", 0
    parts = {n: fn(t) for n, fn in PROPS}
    vals = list(parts.values())
    verdict = round(0.6 * (sum(vals) / len(vals)) + 0.4 * min(vals))
    name, hits = classify(t)
    return parts, verdict, name, hits
def band(v): return "STRONG" if v >= 72 else "WORKABLE" if v >= 55 else "WEAK"
def report(t, parts, verdict, name, hits):
    print(f"\n  {t.strip()}")
    print(f"  {'-' * min(72, max(20, len(t.strip())))}")
    for k, v in parts.items():
        print(f"    {k:<12} {v:3d}  {'#' * (v // 5)}")
    print(f"    {'VERDICT':<12} {verdict:3d}  {band(verdict)}")
    print(f"    formula      {name}" + (f"  ({hits} pattern{'s' if hits != 1 else ''} matched)" if hits else "  (no formula matched - that is usually a summary, not a hook)"))
    low = min(parts, key=parts.get)
    print(f"    weakest      {low} - {FIX[low]}")
FIX = {
 "SPECIFICITY": "검증한 사물, 장소, 수치 중 하나를 첫 문장에 넣어 보세요.",
 "ADDRESS": "시청자가 떠올릴 수 있는 경험이나 질문을 건네 보세요.",
 "STAKES": "무엇이 달라지는지 한 가지로 좁혀 보세요.",
 "CURIOSITY": "결론을 먼저 밝히지 않고 화면에 단서를 보여 주세요.",
 "BREVITY": "첫 문장을 짧게 읽어 보고 실제 F1 음성 길이를 확인하세요.",
}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--hook")
    source.add_argument("file", nargs="?", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.file:
        lines = args.file.read_text(encoding="utf-8-sig").splitlines()
    else:
        lines = [args.hook]
    out = []
    for t in lines:
        if not t.strip():
            continue
        parts, verdict, name, hits = score(t)
        out.append({"hook": t.strip(), "properties": parts, "verdict": verdict,
                    "band": band(verdict), "formula": name, "matched": hits})
    if not out:
        parser.error("no hooks")
    out.sort(key=lambda r: -r["verdict"])
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
    else:
        for row in out:
            report(row["hook"], row["properties"], row["verdict"], row["formula"], row["matched"])

if __name__ == "__main__":
    main()
