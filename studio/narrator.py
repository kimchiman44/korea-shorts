"""One stock voice and delivery profile shared by recording and production."""
import hashlib
import json
from pathlib import Path

PROFILE = json.loads((Path(__file__).resolve().parents[1] / 'daily/narrator.json').read_text(encoding='utf8'))
VOICE = PROFILE['voice_id']
MODEL = PROFILE['model']
REVISION = hashlib.sha256(json.dumps(PROFILE, sort_keys=True).encode()).hexdigest()
# The adapter fingerprints the full API request inside this voice namespace.
# A postproduction-only edit must never cause a second charge.
CACHE_NAME = 'voice-cache-' + hashlib.sha256(VOICE.encode()).hexdigest()[:16]


def request(text):
    return {k: PROFILE[k] for k in ('model', 'language', 'voice_id', 'output', 'prompt')} | {'text': text}


def speech_hash(lines):
    return hashlib.sha256(json.dumps(lines, ensure_ascii=False).encode()).hexdigest()


def recorded_take(record, lines):
    path = Path(record['wav'])
    return dict(record, wav=str(path), speechHash=speech_hash(lines),
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())
