"""Credential-free editorial decisions. All skill paths and all new copy are local."""
import importlib.util
import json
import re
import statistics
from collections import Counter
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / '.agents' / 'skills'
TOOLS = {'hooks': 'yt-script/hookscore.py', 'pair': 'yt-package/title.py',
         'retention': 'yt-retention/retention.py', 'viral': 'yt-viral/swipe.py',
         'edit': 'yt-edit/deadair.py'}
# Competitor language never becomes a search query, caption, title, or fact.
# Only these broad labels can reach the candidate selector.
THEMES = {
    '이동 거리': r'철도|열차|거리|노선|도로|고속|비행|항공|교통',
    '생활 기술': r'핸드폰|전화|휴대폰|인터넷|스마트폰|통신|전자|컴퓨터',
    '자동차': r'충전|전기차|자동차|배터리',
    '공간 비교': r'지도|우리 동네|도시|도심|수도를|면적|지역|고향|한반도',
    '운동 경기': r'올림픽|월드컵|스포츠|축구|메달|경기장',
    '식재료': r'음식|국물|쌀|고기|요리|식재료|채소|물고기',
    '문자 기록': r'한글|문자|글자|비문|한자|글씨',
}
FORMS = {'가정': r'다면|라면|으면|지우면|빼면|늘리면|없애면|바꾸면',
         '수량': r'몇|얼마|숫자|개일까|길이|규모',
         '비교': r'다를|다른|달라|차이|비교|어느|보다|반대|같을'}
BAD = re.compile(r'한국의\s*발견|AI\s*합성\s*음성|[<>\r\n]', re.I)


@lru_cache(maxsize=None)
def tool(name):
    path = SKILLS / TOOLS[name]
    if path.is_symlink() or path.parent.is_symlink() or path.resolve() != path:
        raise ValueError('Unexpected skill path')
    spec = importlib.util.spec_from_file_location('_discovery_' + name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def labels(text, groups):
    return {name for name, expression in groups.items() if re.search(expression, text)}


def competition(rows):
    # Four distinct uploads minimum per channel. Compare like with like upstream.
    report = tool('viral').analyze(rows, minimum=0)
    baseline = report['outliers']
    hits = [v for v in baseline if v['views'] >= 2 * v['median']]
    result = dict(samples=len(baseline), outliers=len(hits), themes=[], forms=[])
    # Repeated patterns have to be more frequent among hits than in the sample.
    for key, groups in [('themes', THEMES), ('forms', FORMS)]:
        def counts(videos):
            return Counter(t for v in videos for t in labels(v['title'], groups))
        total, high = counts(baseline), counts(hits)
        result[key] = sorted(t for t, n in high.items() if n >= 2
                             and n / len(hits) - total[t] / len(baseline) >= .05)
    return result


def retention(curves):
    """Separate regular and tribute trials. A dip is a lead, not proof of an exit."""
    cohort = {'regular': [], 'tribute': []}
    for video in curves:
        try:
            duration = video['duration']
            if not 25 <= duration <= 60:
                continue
            detail = tool('retention').analyze(video['points'], duration,
                                              axis='seconds', unit='percent', opening=3)
            drops = [p for p in detail['cliffs'] if 3 <= p['from'] < .9 * duration and p['lost'] >= 5]
            sample = dict(section=video['section'], duration=duration, opening=detail['hook_leak'],
                          cliffs=detail['cliffs'], slide=detail['slide_per_unit'],
                          dip=drops[0]['from'] / duration if drops else None)
            group = 'tribute' if video['section'] == 'tribute' else 'regular'
            cohort[group].append(sample)
        except (TypeError, ValueError, IndexError, KeyError, OverflowError):
            continue
    output = {}
    for group, samples in cohort.items():
        losses = [v['opening'] for v in samples]
        dips = [v['dip'] for v in samples if v['dip'] is not None]
        # Need the same pattern in at least two different videos. At most
        # one middle intervention per film, bounded away from the last beat.
        clusters = [[j for j in dips if abs(i-j) <= .075] for i in dips]
        repeated = max(clusters, key=len, default=[])
        output[group] = dict(samples=samples, openingMedian=statistics.median(losses) if losses else None,
                             direct=sum(n >= 15 for n in losses) >= 2 and statistics.median(losses) >= 15,
                             refocus=round(statistics.median(repeated), 3) if len(repeated) >= 2 else None)
    return output


def analyze(data):
    """Only a rolling in-memory report. Do not publish the owner's measurements."""
    signal = competition(data.get('competitors', []))
    audience = retention(data.get('curves', []))
    sections = data.get('sections', {})
    medians = {k: v['medianViewPercentage'] for k, v in sections.items()
               if k not in ('other', 'tribute') and v['videos'] >= 3}
    preferred = []
    if len(medians) >= 2:
        center = statistics.median(medians.values())
        preferred = sorted(k for k, v in medians.items() if v >= center + 4)
    if any(v['direct'] for v in audience.values()):
        action = '첫 3초에 질문의 대상을 보여 주고 첫 문장을 짧게 시험한다.'
    elif any(v['refocus'] is not None for v in audience.values()):
        action = '여러 영상에서 하락한 상대 시점 직전의 구도를 바꿔 본다.'
    elif not any(v['samples'] for v in audience.values()):
        action = '유지율 곡선이 없어 편집 속도와 컷을 추가 변경하지 않는다.'
    else:
        action = '반복 하락 근거가 부족하다. 기존 두 속도의 비교를 이어 간다.'
    return dict(competition=signal, audience=audience, preferred=preferred, action=action,
                channel=data.get('channel', {}), sections=sections,
                period=[data.get('startDate'), data.get('endDate')], warnings=data.get('warnings', []))


def rank(rows, profile):
    """Stable sort of existing candidates before any source or asset request."""
    if not profile:
        return rows
    signal = profile['competition']
    def weight(row):
        text = ' '.join(str(row.get(k, '')) for k in ('topic', 'title', 'name', 'lead', 'intro', 'headline'))
        return (2 * len(labels(text, THEMES).intersection(signal['themes']))
                + len(labels(text, FORMS).intersection(signal['forms'])))
    return sorted(rows, key=weight, reverse=True)


def categories(options, profile):
    # Preserve the first field in the eight-day rotation and the exclusive tribute slot.
    if not profile or len(options) < 3:
        return options
    return options[:1] + sorted(options[1:], key=lambda k: k not in profile['preferred'])


@lru_cache(maxsize=1)
def alternatives():
    return json.loads(Path(__file__).with_name('openings.json').read_text(encoding='utf-8'))


def decide(ep, profile, *, blocked=lambda title: False):
    """Only use reviewed copy for an exact matching first beat and subject.

    Keep the number of beats, factual references and image order unchanged.
    The script has already cleared check_sources in the production path.
    """
    category = ep.get('category', ep.get('section'))
    group = 'tribute' if category == 'tribute' else 'regular'
    policy = profile['audience'][group]
    original = ep['beats'][0][0]
    extra = alternatives().get(ep['topic'], {})
    if extra.get('original') != original:
        extra = {}
    hooks = [original] + extra.get('hooks', [])
    for text in hooks[1:]:
        if BAD.search(text) or re.search(r'[0-9A-Za-z]', text) or not 3 <= len(text) <= 22:
            raise ValueError('Unreviewed opening')
    readings = []
    for text in hooks:
        parts, score, formula, _ = tool('hooks').score(text)
        readings.append(dict(text=text, score=score, formula=formula, parts=parts))
    forms = set(profile['competition']['forms']) if group == 'regular' else set()
    # Avoid rewriting for a tiny score difference. A strong repeated early
    # loss permits a shorter, near-equivalent opening as a controlled trial.
    def objective(row):
        bonus = 2 if labels(row['text'], FORMS) & forms else 0
        if policy['direct']:
            bonus += min(8, max(0, len(original) - len(row['text'])))
        return row['score'] + bonus
    winner = max(readings, key=objective)
    if objective(winner) < objective(readings[0]) + 4:
        winner = readings[0]
    opening = winner['text']

    titles = [ep['title']] + extra.get('titles', [])
    covers = [ep['cover']] + extra.get('covers', [])
    # Dynamic statistics keep both years and the exact scope in their titles.
    # The alternate visual labels only compare the already verified endpoints.
    if ep.get('bars') and category != 'tribute':
        a, b, _, _, old, *_ = next(iter(ep['bars'].values()))
        stamp = f'{a}년과 {b}년 비교'
        if ep['title'].endswith(stamp):
            titles.append(ep['title'][:-len(stamp)] + f'({a}년·{b}년)')
            covers.append([ep['cover'][0], f'{b-a}년 뒤엔?'])
        elif ep['topic'].startswith('유럽연합의 한국산 ') and ep['title'].endswith(f'({a}~{b})'):
            product = ep['cover'][0]
            titles.append(f'유럽연합의 한국산 {product} 수입액, 얼마나 바뀌었나? ({a}~{b})')
            covers.append([f'약 {old}', f'{b-a}년 뒤엔?'])
    pairs = []
    for title in titles:
        if not 1 <= len(title) <= 95 or BAD.search(title) or blocked(title):
            continue
        if title != ep['title'] and ep['topic'] not in title and not any(
                ep['topic'] in fact.get('name', '') for fact in ep.get('sources', [])):
            # The publisher checks that the topic is still in the description.
            continue
        for cover in covers:
            if len(cover) != 2 or any(not s.strip() or BAD.search(s) for s in cover):
                continue
            report = tool('pair').check(title, cover)
            pairs.append(dict(title=title, cover=cover, score=report['score'],
                              issues=[x[0] for x in report['issues']]))
    if not pairs:
        raise ValueError('No eligible title')
    pair = max(pairs, key=lambda row: row['score'])
    first = list(ep['beats'][0])
    if opening != original:
        first[0] = first[1] = opening
        first[3] = max(opening.rstrip(',.?!').split(), key=len)
    updated = dict(ep, beats=[first, *ep['beats'][1:]], title=pair['title'], cover=pair['cover'],
                   trial=dict(direct=policy['direct'], refocus=policy['refocus']))
    # This limited editorial receipt contains only our copy and heuristic scores.
    receipt = dict(opening=winner, baseline=readings[0], hookCandidates=len(readings),
                   packaging=pair, originalPair=pairs[0], pairCandidates=len(pairs))
    return updated, receipt


def apply_cuts(scenes, trial):
    """Zoom into the subject at the edit preceding a repeated retention drop."""
    if not trial or not scenes:
        return
    indexes = {0} if trial['direct'] else set()
    if trial['refocus'] is not None:
        moment = scenes[-1]['end'] * trial['refocus']
        before = [i for i, s in enumerate(scenes[:-1]) if s['start'] < moment
                  and not any(s.get(k) for k in ('panorama', 'bars', 'diagram', 'callout'))]
        if before and moment - scenes[before[-1]]['start'] <= 3:
            indexes.add(before[-1])
    for i in indexes:
        scene = scenes[i]
        if any(scene.get(k) for k in ('panorama', 'diagram', 'bars', 'callout')):
            continue
        # A modest change of framing, never a change of source, caption or speech rate.
        scene['camera'][2:] = [1.13, 1.035]
        scene['transition'] = ''
        scene['trial_focus'] = True
