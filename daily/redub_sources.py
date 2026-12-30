"""Recover one reviewed episode. No credentials, speech synthesis, uploads or queue writes."""
import hashlib
import json
from pathlib import Path

import requests

from studio.base import read, validate
from . import batch, channel, desk, editorial, feeds, heritage, markets, scripts
from .channel import fingerprint
from .heritage import Skip

_ROSTER = read(Path(__file__).with_name('redub-20261230.json'))
_LAST_YEAR = channel.parse(_ROSTER['reviewed']).year - 1

# SHA-256 of each reviewed title + ordered [caption, pronunciation] pairs.
# These lock the public source scripts from the original production revisions,
# including the one editorial opening confirmed by its alternative title.
_TEXT = frozenset({
    "0421790213062745af80d3ae15893e015334dbfe187072074533f1a62619e84c",
    "10e9c5fb6ddf6febfcf2b0bcce8d0859747562b58083933c79a06577346d745c",
    "1c45d7daf53e7f54fc256861e0ea697d817b526b115d5925e778ad4957a91a31",
    "2e8b4148f55882665a63a814e76b79625c4d69cfc495a72e48acdcf910da5dc4",
    "7eb284e6f42a9fe5a89551517fb967ad104ded841934b94a57ae62ab3efe0015",
    "9cf41102a9dbad3b63269713735c940dfb5596d04dbc230fada85efcc5063012",
    "a041abb25eadeb4ae3ea018e584af2da3df2a194e38d2fe4b7a301690a0b7556",
    "d3c5fb1d1597116e7c48bacec22b7f2fd5c0f52143b4d44615e32ac6a6b5a61e",
    "de5b4c165f8d5640b71e444d71d8612267137e997b357453c49f3bd417cdd919",
    "ecdedf46fdefe06eb4c604c7a7afba5287eb61da4f7a57d0154ce1fa92e650a5",
})


def _resolve(source):
    # A time alone is ambiguous. Two original videos shared a publication time.
    if not isinstance(source, dict) or not source.get('topic') or type(source.get('captions')) is not bool:
        raise Skip('No verified original topic')
    rows = [r for r in _ROSTER['reservations'] if r['key'] == source.get('key')]
    if rows != [source]:
        raise Skip('Original reservation mismatch')
    topic = source['topic']
    matches = [('heritage', r) for r in batch.starters() if fingerprint(r['ccbaMnm1']) == topic]
    matches.extend((r.get('kind', 'story'), r) for r in (*desk.SEEDS.values(), *feeds.CLIPS)
                   if fingerprint(r['topic']) == topic)
    for r in markets.CATALOG:
        for year in (_LAST_YEAR, _LAST_YEAR - 1):
            if fingerprint(f"유럽연합의 한국산 {r['name']} 수입 {year}년") == topic:
                matches.append(('imports', r))
    if len(matches) != 1:
        raise Skip('No unique original source')
    return matches[0]


def source_kind(source):
    """Classify without external requests. Untagged or changed rows are held."""
    kind, _ = _resolve(source)
    if kind in ('heritage', 'story'):
        return 'static'
    if kind in ('wdi', 'sport', 'imports'):
        return 'revalidated'
    raise Skip('Unsupported source')


def _land(row):
    info = heritage.record(row)
    ep, preferred = scripts.feature(info)
    ep.update(section='nature' if row['ccbaKdcd'] in ('15', '16') else 'history',
              angle=fingerprint('story' + info['key']))
    assets = heritage.photos(info, preferred, ep['sources'][0]['terms'][3:])
    if not set(preferred) <= {a['position'] for a in assets}:
        raise Skip('Original directed shot missing')
    if any(a['license_url'] != heritage.LICENCE for a in assets):
        raise Skip('Heritage licence changed')
    return ep, assets


def _refresh(kind, row, source):
    # Use only the original generator. Never search for a similar substitute.
    if kind == 'wdi':
        data = feeds.chart(row)
    elif kind == 'sport':
        data = feeds.sport(row)
    elif kind == 'imports':
        data = markets.report(row, channel.parse(source['slot']).date())
    else:
        raise Skip('Unsupported data series')
    if fingerprint(data['topic']) != source['topic'] or data.get('kind') != kind:
        raise Skip('Live topic changed')
    if not data['facts'] or any(not f.get('body_sha256') for f in data['facts']):
        raise Skip('Missing live source receipt')
    if kind in ('wdi', 'imports'):
        if not data['bars'] or any(bar[1] > _LAST_YEAR for bar in data['bars'].values()):
            raise Skip('Reporting period changed')
    return data


def _copy(source, ep, kind):
    if fingerprint(ep['title']) != source['title']:
        # Only a previously reviewed alternate can qualify. An original title
        # must keep the original opening, even if today's ranking would differ.
        ep, _ = editorial.decide(ep, editorial.analyze({}))
        ep.pop('trial', None)
    if fingerprint(ep['title']) != source['title'] or fingerprint(ep['topic']) != source['topic']:
        raise Skip('Original title or topic changed')
    validate(ep)
    if kind in ('heritage', 'story'):
        body = json.dumps([ep['title'], [b[:2] for b in ep['beats']]],
                          ensure_ascii=False, separators=(',', ':')).encode()
        if hashlib.sha256(body).hexdigest() not in _TEXT:
            raise Skip('Original script changed')
        ep['redub_source'] = 'static'
    else:
        # Historical raw data may have been revised by the publisher.
        ep['redub_source'] = 'revalidated'
    return ep


def _check(ep, assets):
    if not ep['sources'] or any(f.get('status') != 'matched' or not f.get('terms')
                                or not f.get('checked') for f in ep['sources']):
        raise Skip('Unconfirmed evidence')
    if len(assets) < 7 or len({m['sha1'] for m in assets}) != len(assets):
        raise Skip('Insufficient unique media')
    category = ep.get('section', ep.get('category'))
    for m in assets:
        # Check each prospective credit before narration. The normal delivery
        # gate checks all of them again in the final YouTube description.
        credit = ' '.join(m[k] for k in ('attribution', 'license', 'page', 'license_url'))
        if not channel.valid_photo(m, ep['topic'], credit, category):
            raise Skip('Media or licence mismatch')


def prepare(source):
    """Return (episode, licensed assets) for exactly one original roster entry."""
    try:
        kind, row = _resolve(source)
        if kind == 'heritage':
            ep, assets = _land(row)
        else:
            card = row if kind == 'story' else _refresh(kind, row, source)
            ep, assets = desk.prepare(card)
        ep = _copy(source, ep, kind)
        _check(ep, assets)
        return ep, assets
    except Skip:
        raise
    except (requests.RequestException, RuntimeError, KeyError, ValueError, TypeError,
            OSError, IndexError, AttributeError, ArithmeticError):
        raise Skip('Source or media could not be reverified') from None


def original_text(source):
    """Return only a complete static script after comparison to the review digest.

    This offline path cannot authorize distribution. prepare() must independently
    re-fetch sources and media in the rendering job.
    """
    kind, row = _resolve(source)
    if kind == 'heritage':
        key = row['ccbaCpno']
        title, cover, terms, claim, _, script, graphics = scripts.FEATURES[key]
        info = dict(key=key, ccbaMnm1=row['ccbaMnm1'],
                    ccmaName={'13':'사적','12':'보물','15':'명승'}[row['ccbaKdcd']])
        evidence = dict(name='국가유산청 · '+row['ccbaMnm1'], terms=terms.split('|'),
                        claim=claim, url='https://www.heritage.go.kr/', status='pending')
        ep=scripts.episode(info,title,cover,script,evidence,graphics,
                           'nature' if row['ccbaKdcd']=='15' else 'history')
        category=ep['style']
    elif kind == 'story':
        ep=desk.build_story(row,[dict(f,status='pending') for f in row['sources']])
        category=row['category']
    else:
        raise Skip('Live reference script required')
    ep=_copy(source,ep,kind)
    return category,[b[1] for b in ep['beats']]
