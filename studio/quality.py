"""Offline delivery checks on the encoded movie, narration and editorial manifest."""
import json
import math
import re
import subprocess
import tempfile
from fractions import Fraction
from pathlib import Path

import cv2
import numpy as np
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont
from scipy.signal import correlate

from .base import FPS, H, W, SR, now, write

SAFE = (52, 220, 910, 1480)
TW, TH = 270, 480
LIMITS = [
    "자막은 SRT·편집 좌표와 발화 시각을 대조했다. 영상 속 글자를 OCR로 인식하거나 실제 발음을 전사하지 않았다.",
    "검은 화면·정지·중복은 픽셀 통계로 탐지한다. 다른 크롭과 서로 다른 영상 구간은 별도 컷으로 허용한다.",
    "원본과 장면의 연결, 허용 라이선스와 출처 필드를 확인한다. 주제 적합성, 사실의 의미, 제삼자 권리는 자동 판정할 수 없다.",
    "콘택트 시트와 실제 재생본에서 장면 맥락, 합성 음성의 발음, 기기별 쇼츠 UI를 게시 전에 확인해야 한다.",
]


def _streams(folder, scenes, assets, report):
    raw = subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(folder/"film.mp4")
    ], stderr=subprocess.PIPE)
    probe = json.loads(raw)
    video, = [s for s in probe["streams"] if s["codec_type"] == "video"]
    audio, = [s for s in probe["streams"] if s["codec_type"] == "audio"]
    fps = float(Fraction(video["avg_frame_rate"]))
    duration = float(probe["format"]["duration"])
    vsec, asec = float(video["duration"]), float(audio["duration"])
    report["media"] = dict(width=video["width"], height=video["height"], fps=fps,
                           video=video["codec_name"], audio=audio["codec_name"],
                           rate=int(audio["sample_rate"]), channels=audio["channels"],
                           seconds=duration, video_seconds=vsec, audio_seconds=asec)
    errors = report["errors"]
    if (video["width"], video["height"]) != (W, H) or video["codec_name"] != "h264":
        errors.append("H.264 세로 1080×1920 규격 위반")
    if abs(fps - FPS) > .01 or abs(float(Fraction(video["r_frame_rate"])) - FPS) > .01:
        errors.append("30fps 프레임 속도 불일치")
    if (audio["codec_name"], int(audio["sample_rate"]), audio["channels"]) != ("aac", SR, 2):
        errors.append("AAC 스테레오 48kHz 규격 위반")
    if not 25 <= duration <= 60:
        errors.append("재생 시간이 25~60초 범위를 벗어남")
    if abs(vsec - asec) > .08 or abs(float(video.get("start_time", 0)) - float(audio.get("start_time", 0))) > .04:
        errors.append("영상과 오디오 트랙 길이 또는 시작점 불일치")


def _rights(folder, scenes, assets, report):
    errors = report["errors"]
    seen, ids = {}, set()
    needed = ("id", "title", "by", "page", "source", "original", "license", "license_url",
              "attribution", "edits", "role", "checked", "sha1")
    for m in assets:
        num = m.get("id")
        ids.add(num)
        missing = [k for k in needed if not str(m.get(k) or "").strip()]
        if missing or not isinstance(m.get("attribution_required"), bool):
            errors.append(f"자료 {num} 출처·표기 조건 누락 {', '.join(missing)}")
        if not re.fullmatch(r"CC BY (?:2\.0|2\.5|3\.0|4\.0)|CC0(?: 1\.0)?|Public domain|KOGL Type 1", m.get("license", "")):
            errors.append(f"자료 {num} 허용 목록 밖의 라이선스")
        if not all(str(m.get(k,"")).startswith(("https://","http://")) for k in ("source","page","original","license_url")):
            errors.append(f"자료 {num} 출처 또는 라이선스 URL 오류")
        if min(m.get("width", 0),m.get("height", 0)) < 850 or max(m.get("width", 0),m.get("height", 0)) < 1280:
            errors.append(f"자료 {num} 원본 해상도 부족")
        sha = m.get("sha1", "")
        if not re.fullmatch(r"[0-9a-fA-F]{40}", sha):
            errors.append(f"자료 {num} 원본 체크섬 누락 또는 형식 오류")
        elif seen.setdefault(sha.lower(), num) != num:
            errors.append(f"자료 {num} 다른 ID로 같은 원본 중복 등록")
    used = {s["media"] for s in scenes} - {"map"}
    if not used or used - ids:
        errors.append(f"장면에 대응하는 외부 자료 기록 누락 {sorted(map(str, used - ids))}")
    report["sources"] = dict(used=len(used), unique_files=len(seen),
                             map_scenes=sum(s["media"] == "map" for s in scenes))
    description = (folder/"description.txt").read_text(encoding="utf-8-sig").strip()
    if not description or "https://" not in description or len(description) > 5000:
        errors.append("설명란 누락, 출처 링크 없음 또는 5천 자 초과")
    with Image.open(folder/"thumbnail.jpg") as im:
        im.load()
        report["thumbnail"] = list(im.size)
        if im.width * 16 != im.height * 9 or np.std(im.convert("L").resize((54, 96))) < 5:
            errors.append("썸네일 화면비 오류 또는 단색 이미지")


def _seconds(ts):
    h, m, s, ms = map(int, re.split("[:,.]", ts))
    if m >= 60 or s >= 60:
        raise ValueError("잘못된 SRT 시간")
    return h*3600 + m*60 + s + ms/1000


def _captions(folder, scenes, assets, report):
    errors = report["errors"]
    text = (folder/"captions.srt").read_text(encoding="utf-8-sig").strip()
    blocks = re.split(r"\n[ \t]*\n", text) if text else []
    report["captions"] = dict(cues=len(blocks), safe_area=list(SAFE))
    if len(blocks) != len(scenes) or not scenes:
        errors.append("SRT 구절 수와 장면 수 불일치 또는 빈 자막")
    total, maxdiff, prior = 0, 0, 0
    stamp = r"\d{2}:\d{2}:\d{2}[,.]\d{3}"
    for n, s in enumerate(scenes, 1):
        start, end = s["start"], s["end"]
        if s["frames"] <= 0 or end <= start or abs(start-total/FPS) > 1/FPS or abs(end-(total+s["frames"])/FPS) > 1/FPS:
            errors.append(f"{n}번 자막 시각과 장면 프레임 불일치")
        total += s["frames"]
        x1, y1, x2, y2 = s["box"]
        if not (SAFE[0] <= x1 < x2 <= SAFE[2] and SAFE[1] <= y1 < y2 <= SAFE[3]):
            errors.append(f"{n}번 자막 안전 영역 이탈")
        if n > len(blocks):
            continue
        lines = blocks[n-1].splitlines()
        timing = re.fullmatch(f"({stamp}) +--> +({stamp})", lines[1].strip()) if len(lines) > 2 else None
        if not timing or lines[0].strip() != str(n):
            errors.append(f"{n}번 SRT 형식 오류")
            continue
        a,b = map(_seconds, timing.groups())
        maxdiff = max(maxdiff, abs(a-start), abs(b-end))
        if a < prior-.001 or b <= a:
            errors.append(f"{n}번 SRT 구간 겹침 또는 역전")
        prior = b
        if not s["text"].strip() or "".join("".join(lines[2:]).split()) != "".join(s["text"].split()):
            errors.append(f"{n}번 SRT와 대본 불일치")
    report["captions"]["max_error_ms"] = round(maxdiff*1000, 2)
    if maxdiff > 1/FPS:
        errors.append("SRT 시각 오차가 한 프레임 초과")


def _video(folder, scenes, assets, report):
    # Decode every frame, retaining just a contact sheet and three signatures per cut.
    errors = report["errors"]
    cmd = ["ffmpeg","-v","error","-nostdin","-xerror","-err_detect","explode","-i",str(folder/"film.mp4"),
           "-map","0:v:0","-vf",f"scale={TW}:{TH}:flags=area","-fps_mode","passthrough","-pix_fmt","rgb24","-f","rawvideo","pipe:1"]
    sheet = Image.new("RGB", (4*(TW+6)+6, math.ceil(len(scenes)/4)*(TH+34)+6), "#111a23")
    draw, font = ImageDraw.Draw(sheet), ImageFont.load_default(size=16)
    marks, signatures, expected = {}, [[] for _ in scenes], 0
    for i,s in enumerate(scenes):
        for j,frac in enumerate((.2,.5,.8)):
            marks[expected+int(frac*s["frames"])] = i,j
        expected += s["frames"]
    count = black = still = longest = 0
    prev = None
    with tempfile.TemporaryFile() as log, subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=log) as p:
        try:
            while True:
                frame = p.stdout.read(TH*TW*3)
                if not frame:
                    break
                if len(frame) != TH*TW*3:
                    errors.append(f"{count}번 프레임 손상")
                    break
                rgb = np.frombuffer(frame, dtype=np.uint8).reshape(TH,TW,3)
                gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
                # Ignore the upper brand mark and lower subtitles when judging motion.
                center = gray[80:274, 16:-16]
                if np.count_nonzero(gray > 14) < TH*TW*.012 or np.count_nonzero(center > 12) < center.size*.004:
                    black += 1
                if count % 3 == 0:
                    tiny = cv2.resize(center, (84,68), interpolation=cv2.INTER_AREA)
                    if prev is not None:
                        diff = cv2.absdiff(tiny, prev)
                        still = still + 3 if diff.mean() < .5 and (diff > 5).mean() < .01 else 0
                        longest = max(longest, still)
                    prev = tiny
                if count in marks:
                    i,j = marks[count]
                    signatures[i].append(cv2.resize(center, (96,78), interpolation=cv2.INTER_AREA))
                    if j == 1:
                        x,y = 6+(i%4)*(TW+6), 6+(i//4)*(TH+34)
                        sheet.paste(Image.fromarray(rgb), (x,y))
                        draw.text((x+4,y+TH+4), f"{i+1:02d}    {count/FPS:05.2f} s",font=font,fill="#e4edea")
                count += 1
        finally:
            p.stdout.close()
        code = p.wait()
        log.seek(0)
        if code or log.read(1):
            errors.append("FFmpeg 영상 디코딩 오류")
    if count != expected:
        errors.append(f"실제 프레임 {count}개, 계획 {expected}개")
    if black:
        errors.append(f"검은 화면 의심 {black}프레임")
    if longest >= FPS * 1.5:
        errors.append("화면 중앙 정지 구간 1.5초 이상")
    repeat = []
    for i, group in enumerate(signatures):
        for j, other in enumerate(signatures[:i]):
            if len(group) == len(other) == 3 and all(cv2.absdiff(a,b).mean() < 1.2 for a,b in zip(group,other)):
                repeat.append([j+1,i+1])
    if repeat:
        errors.append(f"동일한 컷 반복 의심 {repeat}")
    average = count / FPS / len(scenes)
    if not 1.5 <= average <= 3:
        errors.append("평균 장면 길이가 1.5~3초 범위를 벗어남")
    report["picture"] = dict(decoded=count, black=black, max_freeze_s=round(longest/FPS,3),
                             duplicate_pairs=repeat, mean_cut_s=round(average,3))
    sheet.save(folder/"contact.jpg", quality=92, subsampling=0)


def _db(sample):
    return round(20*math.log10(max(float(sample),1e-8)), 2)


def _audio(folder, scenes, assets, report):
    errors = report["errors"]
    # EBU R128 on the final AAC, before any channel or sample-rate conversion.
    cmd = ["ffmpeg","-nostdin","-hide_banner","-nostats","-xerror","-err_detect","explode",
           "-i",str(folder/"film.mp4"),"-map","0:a:0","-af","ebur128=peak=true:framelog=verbose",
           "-ac","2","-ar",str(SR),"-f","f32le","pipe:1"]
    result = subprocess.run(cmd, check=True, capture_output=True)
    summary = result.stderr.decode(errors="replace").rsplit("Summary:", 1)[-1]

    def level(name):
        found = re.search(rf"{name}:\s+(-?[\d.]+|-?inf)", summary, flags=re.I)
        if not found:
            raise ValueError(f"EBU R128 {name} 측정값 없음")
        return max(-160.0, float(found[1]))

    mix = np.frombuffer(result.stdout, dtype="<f4").reshape(-1,2)
    lufs, peak = level("I"), level("Peak")
    audio = report["sound"] = dict(lufs=lufs, true_peak_dbtp=peak, lra_lu=level("LRA"),
                                   decoded_s=round(len(mix)/SR,4))
    if abs(lufs+15) > 2:
        errors.append("완성본 음량이 -15±2 LUFS 범위를 벗어남")
    if peak > -.5 or (np.abs(mix) >= 1).any():
        errors.append("완성본 클리핑 위험 또는 트루피크 -0.5 dBTP 초과")
    elif peak > -1.5:
        report["warnings"].append("AAC 변환 후 트루피크가 목표 -1.5 dBTP를 초과함")
    if abs(_db(np.std(mix[:,0])) - _db(np.std(mix[:,1]))) > 3:
        errors.append("스테레오 좌우 음량 차이 3 dB 초과")
    voice, rate = sf.read(folder/"voice.wav",dtype="float32")
    if rate != SR or voice.ndim != 1 or not all(np.isfinite(x).all() for x in (voice, mix)):
        raise ValueError("정상적인 48kHz 모노 내레이션과 유한한 샘플 필요")
    if abs(len(mix)-len(voice)) > .05*SR or abs(len(voice)-round(scenes[-1]["end"]*SR)) > SR/FPS:
        errors.append("원음과 완성본 또는 자막 종료 시각 불일치")
    if np.max(np.abs(voice)) >= .9999:
        errors.append("내레이션 원음 클리핑 의심")
    # 20 ms RMS windows at a -45 dBFS voice-activity threshold.
    hop = SR//50
    rms = np.sqrt(np.mean(np.pad(voice, (0, -len(voice)%hop)).reshape(-1,hop)**2, axis=1))
    active = rms >= 10**(-45/20)
    edges = np.diff(np.r_[False, ~active, False].astype(int))
    gaps = np.flatnonzero(edges == -1) - np.flatnonzero(edges == 1)
    silence = int(gaps.max(initial=0))/50
    audio.update(voice_s=round(len(voice)/SR,4), max_silence_s=silence,
                 voice_active_dbfs=_db(np.sqrt(np.mean(rms[active]**2))) if active.any() else -160.)
    if silence >= 1.2:
        errors.append("1.2초 이상 내레이션 무음 감지")
    if abs(audio["voice_active_dbfs"]+19) > 4:
        errors.append("내레이션 유효 음량이 -19±4 dBFS를 벗어남")
    # Match each reference phrase with its actual location in the encoded mix.
    # A soundtrack without speech cannot pass this check on music energy alone.
    radius = int(SR*.2)
    padded = np.pad(mix.mean(axis=1), (radius, radius+max(0,len(voice)-len(mix))))
    levels = []
    for n, s in enumerate(scenes,1):
        start,end = round(SR*s["start"]), round(SR*s["end"])
        x = voice[start:end]
        idx = np.flatnonzero(active[round(start/hop):round(end/hop)])
        if idx.size < 8 or len(x) < SR*.15:
            errors.append(f"{n}번 구절 내레이션 누락")
            continue
        leading = int(idx[0])/50
        trailing = max(0,len(x)/SR-(int(idx[-1])+1)/50)
        if leading > .4 or trailing > .65:
            errors.append(f"{n}번 구절 발화와 자막 사이 과도한 간격")
        y = padded[start:end+radius*2]
        offset = int(correlate(y,x,mode="valid",method="fft").argmax())
        piece = y[offset:offset+len(x)]
        lag = round((offset-radius)*1000/SR,2)
        corr = float(np.dot(x,piece))/max(1.e-9, math.sqrt(float(np.dot(x,x))*float(np.dot(piece,piece))))
        levels.append(dict(scene=n, lag_ms=lag, similarity=round(corr,4),
                           leading_s=leading, trailing_s=round(trailing,3), rms_dbfs=_db(np.std(piece))))
        if abs(lag) > 80 or corr < .8:
            errors.append(f"{n}번 구절 완성본에서 원음 확인 실패 또는 동기 오차 80ms 초과")
    audio["phrases"] = levels
    if levels:
        audio["max_abs_lag_ms"] = max(abs(x["lag_ms"]) for x in levels)
        audio["min_similarity"] = min(x["similarity"] for x in levels)
        audio["rms_span_db"] = round(float(np.ptp([x["rms_dbfs"] for x in levels])),2)
        if audio["rms_span_db"] > 8:
            errors.append("구절 간 음량 차이 8 dB 초과")


def _markdown(report):
    sound, video, media, captions, sources = [report.get(k,{}) for k in
                                            ("sound","picture","media","captions","sources")]
    def show(d, key):
        return d.get(key, "—")

    verdict = "자동 검사 통과" if report["passed"] else "검사 실패 · 완성본 제외"
    lines = [
        f"# 한국의 발견 · {verdict}", "", report["checked"], "",
        "| 항목 | 측정값 | 기준 |", "|---|---|---|",
        f"| 영상 | {show(media,'video')} · {show(media,'width')}×{show(media,'height')} · {show(media,'fps')} fps | H.264 · 1080×1920 · 30 fps |",
        f"| 재생 시간 | {show(media,'seconds')}초 · {show(video,'decoded')}프레임 | 25~60초, 전 프레임 디코딩 |",
        f"| 평균 장면 | {show(video,'mean_cut_s')}초 | 1.5~3초 |",
        f"| 검은 화면 · 최장 정지 | {show(video,'black')}프레임 · {show(video,'max_freeze_s')}초 | 0프레임 · 1.5초 미만 |",
        f"| 중복 의심 컷 | {show(video,'duplicate_pairs')} | 20%, 50%, 80% 지점의 중앙부 비교 |",
        f"| 원본 수 · 자체 지도 | {show(sources,'used')}건 · {show(sources,'map_scenes')}컷 | 외부 자료별 저작자·권리·출처·수정 및 역할 기록 |",
        f"| 구절 자막 | {show(captions,'cues')}개 · 최대 오차 {show(captions,'max_error_ms')}ms | 1프레임 이내, 가로 52~910 · 세로 220~1480px |",
        f"| 오디오 | {show(media,'audio')} · {show(media,'rate')}Hz · {show(media,'channels')}채널 | AAC · 48kHz · 스테레오 |",
        f"| 통합 음량 · 트루피크 | {show(sound,'lufs')} LUFS · {show(sound,'true_peak_dbtp')} dBTP | -15±2 LUFS · -1.5 dBTP 목표, -0.5 초과 실패 |",
        f"| 원음 유효 음량 · 최장 무음 | {show(sound,'voice_active_dbfs')} dBFS · {show(sound,'max_silence_s')}초 | -19±4 dBFS · 1.2초 미만 |",
        f"| 원음 대비 최대 지연 · 최저 상관도 | {show(sound,'max_abs_lag_ms')}ms · {show(sound,'min_similarity')} | 80ms 이내 · 0.8 이상 |",
        f"| 구절 간 음량 차이 | {show(sound,'rms_span_db')} dB | 8 dB 이하 |",
        "", "## 발견 사항", "",
    ]
    lines += ["- 오류 · "+x for x in report["errors"]] + ["- 주의 · "+x for x in report["warnings"]]
    if not (report["errors"] or report["warnings"]):
        lines.append("설정한 자동 검사 기준에서 이상이 발견되지 않았다.")
    lines += ["", "## 검사 범위와 한계", ""] + ["- "+x for x in LIMITS]
    if "picture" in report:
        lines += ["", "## 장면별 중간 프레임", "", "![장면별 콘택트 시트](contact.jpg)"]
    return "\n".join(lines)+"\n"


def audit(folder: Path, scenes: list[dict], assets: list[dict]) -> dict:
    """Collect all independent errors. A failed or missing check blocks delivery."""
    folder = Path(folder)
    report = dict(checked=now(), passed=False, errors=[], warnings=[], limitations=LIMITS)
    for label, check in [("스트림",_streams),("출처 및 부속 파일",_rights),
                         ("자막",_captions),("영상",_video),("음성",_audio)]:
        try:
            check(folder, scenes, assets, report)
        except Exception as exc:
            report["errors"].append(f"{label} 검사 실패 · {type(exc).__name__} {str(exc)[:200]}")
    report["passed"] = not report["errors"]
    write(folder/"qa.json", report)
    write(folder/"QA.md", _markdown(report))
    return report
