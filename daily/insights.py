"""Optional read-only analysis. Called from the isolated channel process only.

No external modules, filesystem operations, callbacks from data, or writes.
The caller supplies its existing Google-only GET clients with short timeouts.
https://developers.google.com/youtube/analytics/channel_reports
https://developers.google.com/youtube/analytics/dimensions#elapsedVideoTimeRatio
https://developers.google.com/youtube/analytics/metrics#audienceWatchRatio
"""
import datetime as dt
import math
import re
import statistics
import time
import unicodedata
from collections import defaultdict
from urllib.parse import urlencode

ANALYTICS = 'https://youtubeanalytics.googleapis.com/v2/reports'
BENCHMARK = 'UCxDnoRTT0ZJPWNVdVz3Db2g'
KST = dt.timezone(dt.timedelta(hours=9))
VIDEO = re.compile('[A-Za-z0-9_-]{11}')
SECTIONS = ('technology', 'industry', 'food', 'sports', 'nature', 'history', 'tribute')
STYLES = ('story', 'brisk', 'tribute-story', 'tribute-brisk')
SUMMARY = ('views', 'subscribersGained', 'subscribersLost', 'averageViewPercentage')
CURVE = ('elapsedVideoTimeRatio', 'audienceWatchRatio')
MAX_CURVES = 4
BUDGET_SECONDS = 30


def _number(value):
    if type(value) not in (int, float, str) or (isinstance(value, str) and len(value) > 32):
        raise ValueError
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 10**16:
        raise ValueError
    return value


def _count(value):
    number = _number(value)
    if not number.is_integer():
        raise ValueError
    return int(number)


def _items(data):
    values = data['items']
    if not isinstance(values, list) or len(values) > 50:
        raise ValueError
    return [item for item in values if isinstance(item, dict)]


def _competition(get, today):
    """One uploads page. Duration proxies for Shorts, not a format guarantee.

    Compare 25–60s publications 3–14 calendar days old in KST. Public views
    are cumulative, not matched first-24h counts. Titles are untrusted data.
    """
    channels = _items(get('channels', id=BENCHMARK, part='contentDetails',
                          fields='items(id,contentDetails/relatedPlaylists/uploads)'))
    if len(channels) != 1 or channels[0]['id'] != BENCHMARK:
        raise ValueError
    playlist = channels[0]['contentDetails']['relatedPlaylists']['uploads']
    if not re.fullmatch('[A-Za-z0-9_-]{10,80}', playlist):
        raise ValueError
    entries = _items(get('playlistItems', playlistId=playlist, part='contentDetails',
                         fields='items/contentDetails/videoId', maxResults=50))
    ids = set()
    for item in entries:
        details = item.get('contentDetails')
        vid = details.get('videoId') if isinstance(details, dict) else None
        if isinstance(vid, str) and VIDEO.fullmatch(vid):
            ids.add(vid)
    if not ids:
        return []
    videos = _items(get('videos', id=','.join(sorted(ids)),
                        part='snippet,contentDetails,statistics,status',
                        fields='items(id,snippet(channelId,title,publishedAt,liveBroadcastContent),'
                               'contentDetails/duration,statistics/viewCount,status/privacyStatus)'))
    result = []
    for item in videos:
        try:
            video, snippet = item['id'], item['snippet']
            if (video not in ids or snippet['channelId'] != BENCHMARK
                    or item['status']['privacyStatus'] != 'public'
                    or snippet.get('liveBroadcastContent', 'none') != 'none'):
                continue
            published = dt.datetime.fromisoformat(snippet['publishedAt'].replace('Z', '+00:00'))
            if not published.tzinfo:
                continue
            age = (today - published.astimezone(KST).date()).days
            duration = re.fullmatch(r'PT(?:(\d{1,2})M)?(?:(\d{1,2})S)?', item['contentDetails']['duration'])
            if not duration or not 3 <= age <= 14:
                continue
            seconds = int(duration[1] or 0) * 60 + int(duration[2] or 0)
            title = snippet['title']
            if not 25 <= seconds <= 60 or not isinstance(title, str) or len(title) > 200:
                continue
            title = ' '.join(''.join(c for c in title if not unicodedata.category(c).startswith('C')).split())
            if not title:
                continue
            result.append(dict(channel='끝에서 끝까지', title=title, duration=seconds, ageDays=age,
                               publishedAt=published.isoformat(), views=_count(item['statistics']['viewCount']),
                               url='https://www.youtube.com/watch?v=' + video))
            ids.remove(video)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue
    return result


def _report(get, names, video=None):
    params = dict(metrics=','.join(names))
    if video is not None:
        params.update(dimensions=CURVE[0], metrics=CURVE[1], filters='video==' + video)
    data = get(**params)
    headers = [col['name'] for col in data['columnHeaders']]
    if sorted(headers) != sorted(names):
        raise ValueError
    order = [headers.index(col) for col in names]
    rows = data['rows']
    if not isinstance(rows, list) or len(rows) != (100 if video else 1):
        raise ValueError
    result = []
    for row in rows:
        if not isinstance(row, list) or len(row) != len(names):
            raise ValueError
        result.append([_number(row[i]) for i in order])
    return result


def _summary(get):
    views, gained, lost, percent = _report(get, SUMMARY)[0]
    views, gained, lost = map(_count, (views, gained, lost))
    return dict(views=views, subscribersGained=gained, subscribersLost=lost,
                netSubscribers=gained-lost, averageViewPercentage=round(percent, 2),
                subsPer1000=round(gained * 1000 / views, 3) if views else None)


def _curve(get, video, duration):
    # Google gives the exclusive end of each of 100 equal-length intervals.
    # Don't infer drops across missing intervals or cap rewatches at 100%.
    points = []
    for i, (elapsed, watched) in enumerate(sorted(_report(get, CURVE, video)), 1):
        if not math.isclose(elapsed, i / 100, abs_tol=1e-6):
            raise ValueError
        points.append([round(elapsed * duration, 3), round(watched * 100, 3)])
    return points


def _groups(rows, variants, durations, sections):
    """Reuse the existing top-200 report. One entry per eligible public video."""
    entries = {}
    for row in rows[:200] if isinstance(rows, (list, tuple)) else ():
        try:
            video, views, percent = row
            if not VIDEO.fullmatch(video) or video in entries:
                continue
            duration = _count(durations[video])
            views, percent = _count(views), _number(percent)
            if not 25 <= duration <= 60 or views < 50:
                continue
            style = variants.get(video)
            style = style if style in STYLES else 'other'
            section = sections.get(video)
            if style.startswith('tribute-'):
                section = 'tribute'
            entries[video] = dict(variant=style, section=section if section in SECTIONS else 'other',
                                  duration=duration, views=views, percent=percent)
        except (KeyError, TypeError, ValueError, OverflowError, AttributeError):
            continue
    by_section = defaultdict(list)
    for entry in entries.values():
        by_section[entry['section']].append(entry)
    summary = {name: dict(videos=len(group), views=sum(row['views'] for row in group),
                          medianViewPercentage=round(statistics.median(row['percent'] for row in group), 2))
               for name, group in by_section.items()}
    # Interleave regular and tribute cohorts, giving high-view videos priority within each.
    ranked = sorted(entries, key=lambda v: -entries[v]['views'])
    cohorts = [[v for v in ranked if (entries[v]['section'] == 'tribute') == special]
               for special in (False, True)]
    selected = [group[i] for i in range(MAX_CURVES) for group in cohorts if i < len(group)]
    return summary, [(v, entries[v]) for v in selected[:MAX_CURVES]]


def collect(yt, request, token, today, variants, durations, sections, rows=()):
    """No retries here. At most 3 public metadata, 1 summary, 4 retention requests.

    Use the same trailing thirty Analytics report dates as learn(). These dates
    follow YouTube reporting time, unlike the public comparison's KST age.
    No own video identifiers, untrusted exception text or secrets in results.
    """
    deadline = time.monotonic() + BUDGET_SECONDS
    start, end = str(today-dt.timedelta(days=32)), str(today-dt.timedelta(days=3))
    out = dict(competitors=[], curves=[], channel={}, sections={}, warnings=[],
               startDate=start, endDate=end)

    def budget():
        if time.monotonic() >= deadline:
            raise TimeoutError

    def public(resource, **params):
        budget()
        return yt(token, resource, **params)

    def reports(**params):
        budget()
        query = dict(ids='channel==MINE', startDate=start, endDate=end, **params)
        return request(ANALYTICS + '?' + urlencode(query), token=token, label='Insights')

    # Independent read-only sources. An outage must not expose a raw exception
    # or disable editorial safeguards in the primary automation.
    out['sections'], selected = _groups(rows, variants, durations, sections)
    try:
        out['channel'] = _summary(reports)
    except Exception:
        out['warnings'].append('summary_unavailable')
    for video, sample in selected:
        try:
            points = _curve(reports, video, sample['duration'])
            out['curves'].append(dict(section=sample['section'], variant=sample['variant'],
                                      duration=sample['duration'], points=points))
        except Exception:
            if 'curve_unavailable' not in out['warnings']:
                out['warnings'].append('curve_unavailable')
    if not selected:
        out['warnings'].append('no_eligible_curves')
    try:
        out['competitors'] = _competition(public, today)
    except Exception:
        out['warnings'].append('benchmark_unavailable')
    if len(out['competitors']) < 4:
        out['warnings'].append('benchmark_thin')
    return out
