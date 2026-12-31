"""Isolated, quota-limited reissue of specific, hash-pinned reviewed originals."""
import base64
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import zipfile
import types

spec=importlib.util.spec_from_file_location('review',Path(__file__).with_name('channel_review.py'))
r=importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)
c=r.c
DIRECTORY=c.WORK/'reissue'
STATE=c.STATE.replace('ledger.json','redub-state.json')
SLOTS=('10:00','12:30','20:00')
FILES={'redub.json','delivery.json','sources.json','upload.json','qa.json','film.mp4'}


def exchange():
    rev=importlib.util.spec_from_file_location('exchange',Path(__file__).with_name('exchange.py'))
    x=importlib.util.module_from_spec(rev)
    rev.loader.exec_module(x)
    x.c,x.r=c,r
    x.p=types.SimpleNamespace(now=now,current=current,store=store,quota=quota,reviewed=reviewed,
                              begin=begin,DIRECTORY=DIRECTORY)
    return x


def now():
    return dt.datetime.now(c.KST)


def current():
    reply=c.request(STATE+'?ref=main',token=os.environ['GH_STATE'],label='Read reissue ledger')
    state=json.loads(base64.b64decode(reply['content']))
    c.check(state['snapshot']==r.SNAPSHOT and state.get('version')==1,'Wrong batch ledger')
    return reply['sha'],state


def store(sha,state):
    raw=json.dumps(state,sort_keys=True,indent=1).encode()+b'\n'
    reply=c.request(STATE,'PUT',token=os.environ['GH_STATE'],label='Save reissue ledger',
        body=dict(branch='main',sha=sha,message='Checkpoint narration replacement [skip ci]',
                  content=base64.b64encode(raw).decode()))
    return reply['content']['sha']


def quota(state,legacy,at):
    if getattr(legacy,'retry_after',None) and legacy.retry_after>at:
        return 0
    if state.get('retryAfter') and c.parse(state['retryAfter'])>at:
        return 0
    records=list(legacy.values())+list(state['jobs'].values())+list(state.get('superseded',{}).values())
    return max(0,3-sum(1 for row in records if row.get('reservedAt')
                   and c.parse(row['reservedAt']).date()==at.date()))


def slot(videos,state,at):
    occupied=[]
    for video in videos.values():
        status=video['status']
        if status.get('publishAt'):
            occupied.append(c.parse(status['publishAt']))
        elif status['privacyStatus']=='public':
            occupied.append(c.parse(video['snippet']['publishedAt']))
    for item in state['jobs'].values():
        booked=c.parse(item['slot'])
        if booked not in occupied:
            occupied.append(booked)
    for date in (at.date(),at.date()+dt.timedelta(days=1)):
        if sum(s.date()==date for s in occupied)>=3:
            continue
        for clock in SLOTS:
            t=dt.datetime.combine(date,dt.time.fromisoformat(clock),c.KST)
            if t>=at+dt.timedelta(hours=3) and all(abs((t-s).total_seconds())>=c.MIN_GAP for s in occupied):
                return t.isoformat()


def original_only(videos,source,roster):
    originals={r.digest(vid):v for vid,v in videos.items() if r.digest(vid) in roster}
    c.check(originals.keys()==roster.keys(),'Incomplete original inventory')
    c.check(all(not v['status'].get('publishAt') for v in originals.values()),'Original remains scheduled')
    original=originals[source['key']]
    c.check(r.private(original) and original['status']['uploadStatus']=='processed','Original not private or complete')
    c.check(c.fingerprint(original['snippet']['title'])==source['title'],'Original title changed')
    c.check('kd-'+source['topic'] in original['snippet'].get('tags',[]),'Original subject changed')
    for v in videos.values():
        if v['id']==original['id']:
            continue
        sn=v['snippet']
        c.check(c.fingerprint(sn['title'])!=source['title'] and 'kd-'+source['topic'] not in sn.get('tags',[]),
                'Another upload matches this replacement')


def reviewed(folder,source):
    item,meta,mp4=c.validate(folder)
    # c.validate checks the channel voice profile and disclosure before either upload path.
    receipt=c.read(folder/'redub.json')
    c.check(receipt['source']==source['key'] and receipt['kind'] in ('static','revalidated')
            and c.fingerprint(meta['title'])==source['title'] and c.fingerprint(item['topic'])==source['topic'],
            'Reviewed subject mismatch')
    return item,meta,mp4


def unpack(bundle,folder,config,roster):
    expected=config['originals']
    c.check(1<=len(expected)<=3 and len(set(expected))==len(expected)
            and all(k in roster and roster[k]['topic'] for k in expected),'Unexpected original batch')
    c.check(bundle.is_file() and bundle.stat().st_size<680_000_000 and
            hashlib.sha256(bundle.read_bytes()).hexdigest()==config['sha256'],'Review archive mismatch')
    folder.mkdir(mode=0o700,parents=True)
    with zipfile.ZipFile(bundle) as archive:
        names={k+'/'+name for k in expected for name in FILES}
        files=[item for item in archive.infolist() if not item.is_dir()]
        c.check(len(files)==len(names) and {item.filename for item in files}==names,'Unexpected files')
        for info in files:
            limit=220_000_000 if info.filename.endswith('.mp4') else 2_000_000
            c.check(0<info.file_size<limit,'Unexpected payload size')
            target=folder/info.filename
            target.parent.mkdir(exist_ok=True)
            with target.open('xb') as dest:
                dest.write(archive.read(info))
    for key in expected:
        reviewed(folder/key,roster[key])


def begin(token,item,meta,path,source,target,sha,state,at):
    category=item['category']
    c.check(category!='tribute','Unexpected tribute')
    tags=['kd-section-'+category,'kd-'+source['topic'],'kd-style-'+item['variant'],
          item['topic'],'한국의발견','Shorts']
    payload=dict(snippet=dict(title=meta['title'],description=meta['description'],tags=tags,
                  categoryId={'technology':'28','sports':'17'}.get(category,'27'),
                  defaultLanguage='ko',defaultAudioLanguage='ko'),
                 status=dict(privacyStatus='private',
                      selfDeclaredMadeForKids=False,containsSyntheticMedia=True))
    if target is not None:
        payload['status']['publishAt']=c.parse(target).astimezone(c.UTC).isoformat().replace('+00:00','Z')
    url='https://www.googleapis.com/upload/youtube/v3/videos?part=snippet,status&uploadType=resumable&notifySubscribers=false'
    try:
        location=c.request(url,'POST',token,payload,{'X-Upload-Content-Type':'video/mp4',
                            'X-Upload-Content-Length':str(path.stat().st_size)},label='Begin insert',session=True)
    except c.Closed as error:
        if str(error).endswith(' uploadLimitExceeded'):
            state['retryAfter']=(at+dt.timedelta(hours=24)).isoformat()
            store(sha,state)
        raise
    u=c.urlsplit(location)
    c.check(u.scheme=='https' and u.netloc in ('www.googleapis.com','youtube.googleapis.com','upload.youtube.com')
          and u.path.startswith('/upload/youtube/'),'Unexpected upload host')
    return location


def submit(token,source,roster):
    key=source['key']
    item,meta,path=reviewed(DIRECTORY/key,source)
    sha,state=current()
    if key in state['jobs']:
        print('::notice title=Redub::Already attempted. Not resending.')
        return
    c.check(state['clearedAt'] and not any(j['state']=='pending' for j in state['jobs'].values()),
            'Unconfirmed reservation or original schedules')
    _,legacy=c.ledger()
    if not quota(state,legacy,now()):
        print('::notice title=Redub::KST upload budget exhausted')
        return
    videos=r.inventory(token)
    original_only(videos,source,roster)
    at=now()
    target=slot(videos,state,at)
    c.check(target and quota(state,legacy,at)>0,'No safe time available')
    category=item['category']
    location=begin(token,item,meta,path,source,target,sha,state,at)
    state['jobs'][key]=dict(state='pending',slot=target,reservedAt=at.isoformat(),
                            topic=source['topic'],sha256=item['sha256'],category=category)
    sha=store(sha,state)
    response=c.request(location,'PUT',token,path.read_bytes(),{'Content-Type':'video/mp4'},
                       label='Send replacement',session='stream')
    c.check(response.get('id'),'Missing receipt')
    c.status(token,response['id'],target)
    state['jobs'][key].update(state='confirmed',video=r.digest(response['id']))
    store(sha,state)
    print('::notice title=Redub::KST reservation confirmed '+target,flush=True)


def gate():
    token,edit=r.session()
    sha,state=current()
    config=c.read(r.root/'daily/redub-ready.json') or {}
    if config.get('exchange'):
        c.check(state['clearedAt'], 'Existing clearance required; never rerun batch cancellation for an exchange')
    if not state['clearedAt']:
        if not r.cancel(token,can_edit=edit):
            return
        state['clearedAt']=now().isoformat()
        store(sha,state)
    _,legacy=c.ledger()
    if quota(state,legacy,now())<=0 or any(j['state']=='pending' for j in state['jobs'].values()):
        print('::notice title=Redub::Daily limit or unconfirmed upload. No upload attempted.')
        return
    if config.get('exchange'):
        x=exchange()
        if state.get('superseded') or not x.window():
            print('::notice title=Voice exchange::Already attempted or outside the approved window.')
            return
        c.check(edit and quota(state,legacy,now())==3,'Exchange needs editing permission and three attempts')
        x.targets(config,r.roster(),state)
    elif not config or not set(config['originals'])-state['jobs'].keys():
        print('::notice title=Redub::No new reviewed deliveries waiting.')
        return
    c.check(type(config['artifact']) is int and config['artifact']>0,'Bad artifact')
    with open(os.environ['GITHUB_OUTPUT'],'a') as out:
        print('artifact='+str(config['artifact']),file=out)


def jan01():
    # Manual release of one inspected archive on exactly the reviewed main.
    # This cannot run the ordinary cancellation, insert or slot selection paths.
    env=os.environ
    c.check(env.get('GITHUB_REPOSITORY')==c.REPO and env.get('GITHUB_EVENT_NAME')=='create'
            and env.get('GITHUB_REF')=='refs/heads/jan01-2027-approve-b2f6d513b124'
            and env.get('GITHUB_ACTOR_ID')=='206394919' and env.get('GITHUB_RUN_ATTEMPT')=='1'
            and c.redubbing(),'Unexpected release event')
    file=r.root/'daily/redub-ready.json'
    c.check(hashlib.sha256(file.read_bytes()).hexdigest()=='b2f6d513b124d799f797aeed874abbeb1d5a91434f79c55c8345f21c642a8e8a',
            'Unapproved review receipt')
    config=c.read(file)
    roster=r.roster()
    unpack(c.WORK/'review.zip',DIRECTORY,config,roster)
    _,state=current()
    if state.get('superseded'):
        print('::notice title=Voice exchange::Already claimed. No action.')
        return
    remote=c.request('https://api.github.com/repos/'+c.REPO+'/commits/main',
                     token=env['GH_STATE'],label='Verify main revision')
    c.check(remote['sha']==env.get('GITHUB_SHA'),'Superseded commit')
    x=exchange()
    x.targets(config,roster,state)
    c.check(x.window(),'Window closed')
    token,edit=r.session()
    c.check(edit,'Editing permission missing')
    x.apply(token,config,roster)


def main():
    if sys.argv[1:]==['jan01']:
        return jan01()
    c.check(os.environ.get('GITHUB_REPOSITORY')==c.REPO and c.redubbing()
            and os.environ.get('GITHUB_REF')=='refs/heads/main','Main and active hold required')
    op=sys.argv[1:]
    if op==['inspect']:
        c.check(os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('PUBLISH')=='false',
                'Read-only inspection on main only')
        config=c.read(r.root/'daily/redub-ready.json')
        if config.get('exchange'):
            token,edit=r.session()
            c.check(edit,'Editing permission missing')
            exchange().preflight(token,config,r.roster(),current()[1])
        return
    if op!=['validate']:
        c.check(os.environ.get('GITHUB_EVENT_NAME') in ('schedule','workflow_dispatch')
                and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('PUBLISH')=='true',
                'Unexpected delivery event')
    if op==['gate']:
        return gate()
    c.check(op in (['validate'],['send']),'Unknown command')
    roster=r.roster()
    config=c.read(r.root/'daily/redub-ready.json')
    unpack(c.WORK/'review.zip',DIRECTORY,config,roster)
    print('::notice title=Redub::All included deliveries verified against QA and original records.')
    if op==['send']:
        if config.get('exchange'):
            token,edit=r.session()
            c.check(edit,'Editing permission missing')
            return exchange().apply(token,config,roster)
        for key in config['originals']:
            submit(c.auth(),roster[key],roster)


if __name__=='__main__':
    try:
        main()
    except c.Closed as err:
        print('::error::'+str(err))
        sys.exit(1)
    except Exception as err:
        print('::error::Reissue held ('+type(err).__name__+')')
        sys.exit(1)
