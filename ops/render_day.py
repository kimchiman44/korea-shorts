"""Send the recorded batch encrypted, and stage only a receipt of a successful QA job."""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
PRIVATE=ROOT.parent/'redub'
REPO='kimchiman44/korea-shorts'
KST=dt.timezone(dt.timedelta(hours=9))
transport=runpy.run_path(str(ROOT/'.github/redub/transport.py'))
check=transport['check']


def command(*args,data=None,env=None):
    return subprocess.run(args,cwd=ROOT,input=data,capture_output=True,check=True,timeout=180,env=env).stdout.decode().strip()


def api(path):
    return json.loads(command('gh','api','repos/'+REPO+'/actions/'+path))


def wait_for(fn,checks,interval):
    for _ in range(checks):
        value=fn()
        if value:
            return value
        time.sleep(interval)
    raise RuntimeError('No confirmed runner result. Do not regenerate audio.')


def receipt(run,folder,day,publish_on=None):
    info=api(f'runs/{run}')
    check(info['status']=='completed' and info['conclusion']=='success' and info['run_attempt']==1
          and info['path']=='.github/workflows/redub-render.yml' and info['event']=='push')
    sha=hashlib.sha256(transport['pack'](folder)).hexdigest()
    if run==52751159680:
        check(info['head_sha'].startswith('e13610a') and sha=='037e7bfe7718a6e22911c4d74637b7e8e9060e75ae2463cd08410987e4a0df1d')
    else:
        check(info['head_branch'].endswith('-'+sha))
    matches=[a for a in api(f'runs/{run}/artifacts')['artifacts']
             if a['name']==f'reviewed-redub-{run}' and not a['expired']]
    check(len(matches)==1)
    art=matches[0]
    check(re.fullmatch('sha256:[a-f0-9]{64}',art['digest']))
    keys=[json.loads(p.read_text())['source'] for p in folder.glob('*.json')]
    order=json.loads((folder/'order').read_text())
    check(sorted(order)==sorted(keys) and 1<=len(keys)<=3)
    result=dict(artifact=art['id'],sha256=art['digest'][7:],run=run,originals=order,recordedOn=day)
    if publish_on is not None:
        result['publishOn']=dt.date.fromisoformat(publish_on).isoformat()
    return result


def review_base():
    check((ROOT/'daily/redub.hold').is_file() and command('git','branch','--show-current')=='main')
    check(command('git','status','--porcelain')=='')
    base=command('git','rev-parse','HEAD')
    check(command('git','ls-remote','origin','refs/heads/main').split()[0]==base)
    return base


def ensure_triggerable(message):
    if re.search(r'\[(?:skip ci|ci skip|no ci|skip actions|actions skip)\]|^skip-checks:\s*true\s*$',
                 message,re.I|re.M):
        raise RuntimeError('Main commit suppresses push checks. No tag sent. Reuse the saved takes.')


def dispatch(folder,base):
    ensure_triggerable(command('git','log','-1','--format=%B',base))
    payload=transport['pack'](folder)
    tag=f'redub-review-v1-{int(time.time())}-'+hashlib.sha256(payload).hexdigest()
    command('git','push','origin',base+':refs/tags/'+tag)
    def lookup():
        return next((r['id'] for r in api('workflows/redub-render.yml/runs?per_page=12')['workflow_runs']
            if r['head_branch']==tag and r['head_sha']==base and r['run_attempt']==1),None)
    run=wait_for(lookup,60,5)
    print('Render',run,flush=True)
    def pubkey():
        if api(f'runs/{run}')['status']=='completed':
            raise RuntimeError('Review stopped before audio transfer. Inspect the existing run.')
        return next((a['name'][8:] for a in api(f'runs/{run}/artifacts')['artifacts']
                     if re.fullmatch('receive-[a-f0-9]{64}',a['name'])),None)
    key=wait_for(pubkey,36,5)
    enc=transport['seal'](payload,bytes.fromhex(key))
    with tempfile.TemporaryDirectory(dir=PRIVATE) as tmp:
        env=dict(os.environ,GIT_INDEX_FILE=tmp+'/index')
        command('git','read-tree',base,env=env)
        blob=command('git','hash-object','-w','--stdin',data=enc)
        command('git','update-index','--add','--cacheinfo','100644,'+blob+',takes.enc',env=env)
        tree=command('git','write-tree',env=env)
        commit=command('git','-c','user.email=206394919+kimchiman44@users.noreply.github.com',
                       '-c','user.name=kimchiman44','commit-tree',tree,'-p',base,'-m',
                       f'Sealed audio for disposable runner {run} [skip ci]')
        check(command('git','diff','--name-only',base,commit)=='takes.enc')
        command('git','push','origin',commit+f':refs/heads/voice-batch-{run}')
    wait_for(lambda:api(f'runs/{run}')['status']=='completed',95,30)
    check(api(f'runs/{run}')['conclusion']=='success')
    return run


def main():
    os.umask(0o077)
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recorded_on',type=dt.date.fromisoformat)
    parser.add_argument('run',nargs='?',type=int)
    parser.add_argument('--publish-on',type=dt.date.fromisoformat,help='Limit this review to one KST release date')
    args=parser.parse_args()
    with (PRIVATE/'daily.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        stage(args.recorded_on.isoformat(),args.run,args.publish_on)


def stage(day,run,publish_on):
    base=review_base()
    folder=PRIVATE/('take1' if day=='2026-12-30' else day)
    check(folder.is_dir() and not folder.is_symlink())
    destination=ROOT/'daily/redub-ready.json'
    old=json.loads(destination.read_text())
    state=json.loads((ROOT/'daily/redub-state.json').read_text())
    jobs=state['jobs']
    order=json.loads((folder/'order').read_text())
    check(state['clearedAt'] and all(j['state']=='confirmed' for j in jobs.values()))
    check(1<=len(order)<=3 and len(set(order))==len(order) and set(order)-jobs.keys())
    same=old and old['originals']==order
    check(same or not old or all(k in jobs for k in old['originals']))
    if same and old.get('publishOn'):
        saved=dt.date.fromisoformat(old['publishOn'])
        check(publish_on in (None,saved))
        publish_on=saved
    if publish_on:
        check(publish_on>=dt.datetime.now(KST).date())
    if run is None:
        run=dispatch(folder,base)
    result=receipt(run,folder,day,publish_on.isoformat() if publish_on else None)
    check(result['originals']==order and review_base()==base)
    destination.write_text(json.dumps(result,sort_keys=True,indent=1)+'\n')
    print('Verified candidate receipt. No upload has been initiated.')


if __name__=='__main__':
    main()
