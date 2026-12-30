"""Commercial Typecast only. Run on Linux with an exclusive subscription budget.

Pass a persistent, private cache directory. An incomplete job directory means
a potentially billed request: never discard it or resubmit automatically.
Serialize across runners, too. A GET balance cannot reserve credits against
unrelated users of the same account.
"""
import base64
import fcntl
import hashlib
import io
import json
import os
import re
import wave
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError
from pathlib import Path
from urllib.parse import urlencode

MODEL = 'ssfm-v30'
RESERVE = 1000
MAX_RESPONSE = 24 * 1024 * 1024


class TypecastError(RuntimeError):
    """Sanitized failure. Do not log requests, headers, scripts or response bodies."""


def _check(ok, message):
    if not ok:
        raise TypecastError(message)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def _api(path, body=None):
    key = os.environ.get('TYPECAST_API_KEY', '')
    _check(re.fullmatch(r'[!-~]+', key), 'TYPECAST_API_KEY missing or invalid')
    # Use the managed proxy for host-scoped HTTP secrets. Do not follow redirects.
    _check(path.startswith(('/v1/', '/v3/')) and not any(c in path for c in '\n\r#'), 'Invalid API path')
    try:
        headers = {'X-API-KEY': key, 'Accept': 'application/json'}
        payload = None
        if body is not None:
            headers['Content-Type'] = 'application/json'
            payload = json.dumps(body, ensure_ascii=False).encode()
        req = Request('https://api.typecast.ai' + path, data=payload, headers=headers)
        with build_opener(_NoRedirect()).open(req, timeout=120) as response:
            _check(response.status == 200, f'Typecast HTTP {response.status}')
            raw = response.read(MAX_RESPONSE + 1)
        _check(len(raw) <= MAX_RESPONSE, 'Typecast response too large')
        return json.loads(raw)
    except HTTPError as err:
        raise TypecastError(f'Typecast HTTP {err.code}') from None
    except TypecastError:
        raise
    except Exception:
        raise TypecastError('Typecast response unconfirmed') from None


def remaining():
    """Remaining included credits. Unknown and free plans are ineligible."""
    info = _api('/v1/users/me/subscription')
    _check(isinstance(info, dict) and info.get('plan') in ('lite', 'plus'),
           'Commercial Typecast API subscription not verified')
    credits = info.get('credits')
    _check(isinstance(credits, dict), 'Typecast credits unavailable')
    total, used = credits.get('plan_credits'), credits.get('used_credits')
    _check(type(total) is int and type(used) is int and 0 <= used <= total,
           'Typecast included credits unavailable or exceeded')
    return total - used


def choose_voice(preferred=None):
    """Choose a stock female narrator. Never send script content for discovery."""
    voices = _api('/v3/voices?' + urlencode(dict(model=MODEL, gender='female', voice_type='original')))
    _check(isinstance(voices, list), 'Typecast voice catalog unavailable')
    eligible = {}
    for v in voices:
        if (isinstance(v, dict) and v.get('voice_type') == 'original'
                and v.get('gender') == 'female' and v.get('age') in ('young_adult', 'middle_age')
                and re.fullmatch(r'tc_[a-zA-Z0-9_-]{8,64}', str(v.get('voice_id')))
                and any(m.get('version') == MODEL for m in (v.get('models') or []) if isinstance(m, dict))):
            eligible[v['voice_id']] = (v.get('voice_name') or {}).get('kor')
    if preferred is not None:
        matches = [key for key, name in eligible.items() if preferred in (key, name)]
        _check(len(matches) == 1, 'Requested stock voice unavailable or ambiguous')
        return matches[0]
    params = dict(query='자연스럽고 따뜻한 한국어 여성 다큐멘터리 내레이션, 차분한 중저음과 또렷한 발음', count=10)
    ranked = _api('/v1/voices/recommendations?' + urlencode(params))
    _check(isinstance(ranked, list), 'Voice recommendations unavailable')
    for candidate in ranked:
        if isinstance(candidate, dict) and candidate.get('voice_id') in eligible:
            return candidate['voice_id']
    raise TypecastError('No matching stock female narrator')


def _text(spoken):
    _check(isinstance(spoken, (list, tuple)) and spoken and all(
        isinstance(line, str) and line.strip() and line.isprintable() for line in spoken),
        'Expected nonempty spoken lines')
    text = ' '.join(line.strip() for line in spoken)
    _check(len(text) <= 2000 and re.search('[가-힣]', text), 'Invalid Korean narration length or language')
    return text


def estimate(spoken):
    """One credit per character including spaces. Count astral characters twice."""
    return len(_text(spoken).encode('utf-16-le')) // 2


def _timings(characters, spoken, duration):
    """Require full alignment of each beat to original spoken text."""
    spans = []
    cursor = 0.
    for part in characters:
        start, end = float(part['start']), float(part['end'])
        _check(0 <= start <= end <= duration + .02 and start >= cursor - .002,
               'Invalid Typecast timestamps')
        cursor = end
        spans.extend((c, start, end) for c in part['text'] if not c.isspace())
    result = []
    pos = 0
    for line in spoken:
        target = ''.join(line.split())
        word = spans[pos:pos+len(target)]
        _check(''.join(c for c, _, _ in word) == target and word[-1][2] > word[0][1],
               'Typecast timing text mismatch')
        result.append((word[0][1], word[-1][2]))
        pos += len(target)
    _check(pos == len(spans), 'Unexpected Typecast timing suffix')
    return result


def _save(path, data):
    with path.open('xb') as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def _decode(response, spoken, wav_path):
    try:
        _check(response['audio_format'] == 'wav', 'Expected Typecast WAV')
        raw = base64.b64decode(response['audio'], validate=True)
        with wave.open(io.BytesIO(raw)) as wav:
            frames = wav.getnframes()
            rate = wav.getframerate()
            _check(wav.getnchannels() == 1 and wav.getsampwidth() == 2 and
                   16000 <= rate <= 96000 and len(wav.readframes(frames)) == 2 * frames,
                   'Invalid Typecast PCM')
        duration = frames / rate
        _check(.45 < duration <= 150 and abs(duration - float(response['audio_duration'])) < .05,
               'Typecast WAV duration mismatch')
        # Preserve valid audio for manual alignment if the timing check fails.
        _save(wav_path, raw)
        timings = _timings(response['characters'], spoken, duration)
        return raw, timings, duration
    except TypecastError:
        raise
    except Exception:
        raise TypecastError('Invalid Typecast recording') from None


def _job(folder, body, spoken, *, new):
    wav = folder / 'voice.wav'
    metadata = folder / 'timing.json'
    if not new:
        _check(not folder.is_symlink() and wav.is_file() and metadata.is_file()
               and not wav.is_symlink() and not metadata.is_symlink(), 'Unconfirmed recording held for review')
        try:
            record = json.loads(metadata.read_bytes())
            _check(hashlib.sha256(wav.read_bytes()).hexdigest() == record['sha256'],
                   'Changed recording held for review')
            duration = float(record['duration'])
            timings = _timings(record['characters'], spoken, duration)
        except Exception:
            raise TypecastError('Damaged recording held for review') from None
        charged = 0
    else:
        # Atomic claim BEFORE the only potentially billable request.
        folder.mkdir(mode=0o700)
        _save(folder / 'requested', b'1')
        response = _api('/v1/text-to-speech/with-timestamps?granularity=char', body)
        raw, timings, duration = _decode(response, spoken, wav)
        record = dict(sha256=hashlib.sha256(raw).hexdigest(), characters=response['characters'], duration=duration)
        _save(metadata, json.dumps(record, ensure_ascii=False).encode())
        charged = estimate(spoken)
    return dict(wav=wav, timings=timings, duration=duration, voice_id=body['voice_id'], credits=charged)


def synthesize_batch(scripts, cache, *, voice_id=None, max_credits):
    """One continuous reading per film. Reuse identical successful requests."""
    scripts = list(scripts)
    _check(scripts and type(max_credits) is int and max_credits >= 0, 'Explicit credit cap required')
    costs = [estimate(lines) for lines in scripts]
    cache = Path(cache)
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    _check(not cache.is_symlink(), 'Unsafe Typecast cache')
    with (cache / 'typecast.lock').open('ab') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        balance = remaining()
        selected = cache / 'voice.id'
        if selected.exists():
            saved = selected.read_text(encoding='ascii')
            voice = choose_voice(voice_id if voice_id is not None else saved)
            _check(voice == saved, 'Voice changed in existing cache')
        else:
            voice = choose_voice(voice_id)
            _save(selected, voice.encode('ascii'))
        work = []
        needed = {}
        for lines, cost in zip(scripts, costs):
            body = dict(model=MODEL, language='kor', voice_id=voice, text=_text(lines),
                        output=dict(audio_format='wav', target_lufs=-18),
                        prompt=dict(emotion_type='smart'))
            folder = cache / hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
            if not folder.exists():
                needed[folder] = cost
            work.append((folder, body, lines))
        pending = sum(needed.values())
        _check(pending <= max_credits and (not pending or pending + RESERVE <= balance),
               'Typecast batch exceeds included credits or cap')
        # Resolve all previous claims before billing any other recording.
        results = [None if folder in needed else _job(folder, body, lines, new=False)
                   for folder, body, lines in work]
        for index, (folder, body, lines) in enumerate(work):
            if results[index] is not None:
                continue
            new = folder in needed
            if new:
                balance = min(balance, remaining())  # Include unreflected charges.
                _check(pending + RESERVE <= balance, 'Typecast credit margin exhausted')
                amount = needed.pop(folder)
                pending -= amount
                balance -= amount
            results[index] = _job(folder, body, lines, new=new)
        return results
