"""Isolated normal/tribute speech step, only when regular production resumes.

No channel OAuth, third-party packages or media fetches in this step. Only a
fingerprint and date are checkpointed before requesting speech. Never retry a
claimed script on an ephemeral runner, even if the previous response was lost.
"""
import datetime as dt
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.append(str(ROOT))
from daily import channel as c
from studio import narrator, typecast_api as tc


def claim(scripts, today):
    fingerprints = [narrator.speech_hash(lines) for lines in scripts]
    c.check(1 <= len(scripts) <= 3 and len(set(fingerprints)) == len(scripts), 'Invalid narration batch')
    cost = sum(tc.estimate(lines) for lines in scripts)
    c.check(cost <= 1050 and tc.remaining() >= tc.RESERVE + cost, 'Insufficient included credits')
    tc.choose_voice()
    sha, book = c.ledger()
    prior = book.voice_attempts
    c.check(not set(prior).intersection(fingerprints), 'Previous take needs review. Do not resubmit.')
    c.check(list(prior.values()).count(today) + len(scripts) <= 3, 'Daily recording cap')
    prior.update(dict.fromkeys(fingerprints, today))
    c.save(sha, book)  # GitHub rejects concurrent writes against a stale revision.


def run():
    env = os.environ
    c.check(not c.redubbing() and env.get('GITHUB_REPOSITORY') == c.REPO
            and env.get('GITHUB_REF') == 'refs/heads/main' and env.get('GITHUB_RUN_ATTEMPT') == '1'
            and env.get('GITHUB_EVENT_NAME') in ('schedule','workflow_dispatch')
            and env.get('PUBLISH') == 'true', 'Not an approved regular production run')
    c.check(env.get('TYPECAST_API_KEY'), 'Regular Typecast binding missing. No fallback narration.')
    tasks = c.read(c.WORK/'plan.json')['tasks']
    drafts = c.read(c.WORK/'drafts.json')
    c.check(1 <= len(drafts) <= len(tasks) <= 3, 'Invalid regular production count')
    scripts = []
    for row in drafts:
        ep = row['episode']
        c.check(tasks[row['index']] == row['task'] and ep['sources']
                and all(x['status']=='matched' and x['terms'] for x in ep['sources'])
                and len({m['sha1'] for m in row['assets']}) >= 7, 'Draft changed or not verified')
        scripts.append([beat[1] for beat in ep['beats']])
    folder = c.WORK/'audio'
    folder.mkdir(mode=0o700)
    claim(scripts, str(dt.datetime.now(c.KST).date()))
    takes = tc.synthesize_batch(scripts, folder/narrator.CACHE_NAME, max_credits=1050)
    for lines, record in zip(scripts, takes, strict=True):
        take = narrator.recorded_take(record, lines)
        key = take['speechHash']
        (folder/(key+'.wav')).hardlink_to(Path(take.pop('wav')))
        with (folder/(key+'.json')).open('x') as f:
            json.dump(take, f)


if __name__ == '__main__':
    os.umask(0o077)
    try:
        run()
    except (c.Closed, tc.TypecastError) as exc:
        print('::error::'+str(exc))
        sys.exit(1)
    except Exception:
        sys.exit('Regular narration held. Verify the existing attempt before continuing.')
