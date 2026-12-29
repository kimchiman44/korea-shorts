"""Offline editorial preview. Run with the project's existing studio dependencies.

python -B -m daily.preview_feedback --competitors sample.json --as-of 2026-12-27
python -B -m daily.preview_feedback --insights queue/plan.json
"""
import argparse
import datetime as dt
import json
import math
import os
import re
import statistics
from pathlib import Path

from . import editorial
from .insights import KST, SECTIONS


def _read(path):
    if not path.is_file() or path.stat().st_size > 4_000_000:
        raise ValueError
    return json.loads(path.read_text(encoding='utf-8-sig'))


def _comparable(row, today):
    try:
        stamp = dt.datetime.fromisoformat(row['publishedAt'].replace('Z', '+00:00'))
        duration = row['duration']
        if isinstance(duration, str):
            match = re.fullmatch(r'PT(?:(\d{1,2})M)?(?:(\d{1,2})S)?', duration)
            if not match:
                return False
            duration = int(match[1] or 0)*60 + int(match[2] or 0)
        return bool(stamp.tzinfo and 3 <= (today-stamp.astimezone(KST).date()).days <= 14
                    and 25 <= duration <= 60)
    except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
        return False


def _inputs(args):
    data = _read(args.insights) if args.insights else {}
    if args.insights and not isinstance(data.get('insights',data).get('curves'),list):
        raise ValueError
    data = data.get('insights', data)
    competitors = _read(args.competitors) if args.competitors else data.get('competitors', [])
    rows = competitors.get('videos') if isinstance(competitors, dict) else competitors
    if not isinstance(rows, list) or len(rows) > 2000:
        raise ValueError
    today = dt.date.fromisoformat(args.as_of) if args.as_of else None
    selected = [row for row in rows if isinstance(row, dict)
                and isinstance(row.get('title'), str) and len(row['title']) <= 200
                and (today is None or _comparable(row, today))]
    data['competitors'] = (dict(competitors, videos=selected)
                           if isinstance(competitors, dict) else selected)
    data['sections'] = {k: v for k, v in data.get('sections', {}).items()
                        if k in SECTIONS and type(v.get('videos')) is int
                        and type(v.get('medianViewPercentage')) in (float, int)
                        and math.isfinite(v['medianViewPercentage'])}
    if not isinstance(data.get('curves', []), list) or len(data.get('curves', [])) > 200:
        raise ValueError
    return data


def _examples(profile):
    # studio.base prepares its cache directory on import. Reuse the existing
    # workspace. No downloads, check_sources(), matching claims or rendering.
    previous = os.environ.get('DISCO_CACHE')
    os.environ['DISCO_CACHE'] = str(Path.cwd())
    try:
        from .desk import SEEDS, build_story
    finally:
        if previous is None:
            os.environ.pop('DISCO_CACHE', None)
        else:
            os.environ['DISCO_CACHE'] = previous
    local = Path(__file__).parent
    regular = list(SEEDS.values()) + [c for c in _read(local/'cards.json') if c['kind'] == 'story']
    for label, rows in [('정규편', regular), ('헌정편', _read(local/'tribute.json'))]:
        hooks, pairs = [], []
        for row in rows:
            episode = build_story(row, row['sources'])
            _, receipt = editorial.decide(episode, profile)
            hooks.append((receipt['baseline']['score'], receipt['opening']['score']))
            pairs.append((receipt['originalPair']['score'], receipt['packaging']['score']))
        def change(scores):
            old, new = zip(*scores)
            return f'{statistics.mean(old):.1f} → {statistics.mean(new):.1f}'
        yield f'{label} {len(rows)}편  |  첫 문장 {change(hooks)}점  |  제목·표지 문구 {change(pairs)}점'


def preview(data):
    """Return only fixed labels and aggregates. Titles and per-video data stay private."""
    profile = editorial.analyze(data)
    signals = profile['competition']
    if signals['samples']:
        yield (f"경쟁 표본 {signals['samples']}편 중 채널별 중앙값의 2배 이상은 "
               f"{signals['outliers']}편입니다. 누적 조회수 기준입니다.")
        cues = [s for s in signals['themes'] + signals['forms'] if s in editorial.THEMES or s in editorial.FORMS]
        yield '반복해서 나타난 소재·질문 유형  |  ' + (' · '.join(cues) or '근거 부족')
    else:
        yield '경쟁 표본이 없거나 채널별 비교에 필요한 자료가 부족합니다.'
    channel = profile['channel']
    metrics = [('views', '조회수', '회'), ('averageViewPercentage', '평균 시청 비율', '%'),
               ('netSubscribers', '순구독자 증감', '명'), ('subsPer1000', '조회 1천 회당 신규 구독자', '명')]
    fields = [f'{name} {channel[k]:,}{unit}' for k, name, unit in metrics
              if type(channel.get(k)) in (int, float) and math.isfinite(channel[k])]
    yield '채널 집계  |  ' + (' · '.join(fields) or '제공된 실측값 없음')
    for group, name in [('regular', '정규편'), ('tribute', '헌정편')]:
        audience = profile['audience'][group]
        n = len(audience['samples'])
        if n:
            line = f"{name} {n}편의 첫 3초 시청 비율 하락 중앙값 {audience['openingMedian']:.1f}%p"
            if audience['refocus'] is not None:
                line += f"  |  재주목 컷 시험 지점은 영상 길이의 {audience['refocus']:.0%} 부근"
            yield line
    yield '편집 제안  |  ' + profile['action']
    yield '기존 대본의 평균 점수 비교  |  원안 → 선택안'
    yield from _examples(profile)
    yield '문구 평가 점수는 조회수 예측값이 아닙니다. 출처 재검증과 게시는 하지 않았습니다.'


def main(argv=None):
    parser = argparse.ArgumentParser(description='로컬 자료로 한국의 발견 쇼츠 제작 피드백을 미리 봅니다.')
    parser.add_argument('--competitors', type=Path, help='공개 영상 배열 또는 videos 배열을 포함한 JSON')
    parser.add_argument('--insights', type=Path, help='queue/plan.json 또는 insights 객체 JSON')
    parser.add_argument('--as-of', metavar='YYYY-MM-DD', help='한국 기준 3~14일 전 공개한 25~60초 영상만 비교')
    args = parser.parse_args(argv)
    try:
        lines = list(preview(_inputs(args)))
    except ModuleNotFoundError:
        parser.error('기존 스튜디오 패키지가 설치된 프로젝트 가상환경에서 실행하세요.')
    except (OSError, ValueError, KeyError, TypeError, OverflowError, AttributeError, RecursionError):
        parser.error('로컬 파일의 경로, 날짜, 스킬 파일과 JSON 형식을 확인하세요.')
    if args.as_of:
        print('경쟁 표본 범위  |  한국 날짜 기준 3~14일 전 공개 · 길이 25~60초')
    print(*lines, sep='\n')


if __name__ == '__main__':
    main()
