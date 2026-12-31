"""Cloud-only rehearsal and one daily batch of verified narration. No YouTube client."""
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from daily import channel as c, redub_sources as sources
from studio import narrator, typecast_api as tc

PRIVATE=ROOT.parent/'redub'
VOICE=narrator.VOICE
SNAPSHOT='501434fce66f0c05d9ad3e40abdee982f3388c8cbe89d40f577b536d727f19ad'


def pick(roster,done):
    todo=[]
    categories=set()
    for original in roster:
        if (not original['topic'] or original['key'] in done
                or sources.source_kind(original)!='static'):
            continue
        category,text=sources.original_text(original)
        field='heritage' if category in ('history','nature') else category
        if field in categories:
            continue
        categories.add(field)
        todo.append((original,text))
        if len(todo)==3:
            break
    return todo


def plan(state,ready,roster,today):
    if not state['clearedAt']:
        return [],'waiting for confirmed unscheduling'
    if not ready or not ready.get('originals'):
        return [],'no previous approved batch'
    jobs=state['jobs']
    if any(row['state']!='confirmed' for row in jobs.values()):
        return [],'pending YouTube confirmation'
    if any(k not in jobs for k in ready['originals']):
        return [],'previous batch has unconfirmed originals'
    if ready.get('recordedOn','')>=today:
        return [],'batch already recorded today'
    return pick(roster,set(jobs)),'verified static scripts'


def run(execute):
    raw=(ROOT/'daily/redub-20261230.json').read_bytes()
    state=c.read(ROOT/'daily/redub-state.json')
    c.check(hashlib.sha256(raw).hexdigest()==SNAPSHOT==state['snapshot'] and c.redubbing(),
            'Reissue mode is not active')
    day=str(dt.datetime.now(c.KST).date())
    rows,reason=plan(state,c.read(ROOT/'daily/redub-ready.json'),json.loads(raw)['reservations'],day)
    print(day,len(rows),reason)
    if not rows or not execute:
        return
    c.check(sys.argv[1:]==['record'] and len(rows)<=3,'Expected explicit recording command')
    PRIVATE.mkdir(mode=0o700,exist_ok=True)
    c.check(not PRIVATE.is_symlink() and PRIVATE.stat().st_mode & 0o077 == 0,'Private workspace required')
    with (PRIVATE/'daily.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        dest=PRIVATE/day
        order=[r['key'] for r,_ in rows]
        if dest.exists():
            c.check(c.read(dest/'order')==order,'Different recording request for same date')
            c.check((dest/'profile').is_file() and (dest/'profile').read_text()==narrator.REVISION,
                    'Existing recording profile differs. Do not resynthesize.')
        else:
            dest.mkdir(mode=0o700)
            (dest/'order').write_text(json.dumps(order))
            (dest/'profile').write_text(narrator.REVISION)
        records=tc.synthesize_batch([text for _,text in rows],PRIVATE/narrator.CACHE_NAME,
                                     voice_id=VOICE,max_credits=1050)
        for (row,text),rec in zip(rows,records,strict=True):
            take=dest/(row['topic']+'.json')
            data=dict(narrator.recorded_take(rec,text),source=row['key'])
            if take.exists():
                c.check(c.read(take)['sha256']==data['sha256'],'Existing audio differs')
            else:
                with take.open('x') as stream:
                    json.dump(data,stream)
        print('Completed',len(records),'estimated new credits',sum(r['credits'] for r in records))


if __name__=='__main__':
    os.umask(0o077)
    run(sys.argv[1:]==['record'])
