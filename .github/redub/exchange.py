"""One bounded revision of the three confirmed Jan 1 deliveries.

Only the daily publisher calls apply(). Stock YouTube video IDs never leave the
runner. Stage all three validated films privately before releasing any slot.
"""
import datetime as dt
import json
import time

# p, r, c are the existing isolated publisher and owner checks, bound by publish.exchange.
DAY = '2027-01-01'
SLOTS = [DAY+'T'+clock+':00+09:00' for clock in ('10:00','12:30','20:00')]
PREVIOUS = '1749b294ec1e979629f90069ece93541f3666b5ee6f3cd870c33562fd14cf00b'


def notice(message):
    print('::notice title=Voice exchange::'+message, flush=True)


def window():
    at = p.now()
    return at.date().isoformat() == DAY and at + dt.timedelta(hours=3) <= c.parse(SLOTS[0])


def targets(config, roster, state):
    jobs = state['jobs']
    c.check(state['clearedAt'] and not state.get('superseded')
            and r.digest(json.dumps(jobs,sort_keys=True)) == PREVIOUS,
            'Original reservations have changed or were already attempted')
    keys = config['originals']
    c.check(config.get('exchange') == DAY and config['recordedOn'] == '2026-12-31'
            and len(keys) == 3 and set(keys) == jobs.keys()
            and [jobs[k]['slot'] for k in keys] == SLOTS, 'Wrong revision batch')
    return {key:roster[key] for key in keys}


def identity(video, source, fresh):
    sn, st = video['snippet'],video['status']
    c.check(sn['channelId']==c.CHANNEL and sn.get('liveBroadcastContent','none')=='none'
            and st['uploadStatus']=='processed' and st['privacyStatus']=='private'
            and c.fingerprint(sn['title'])==source['title']
            and 'kd-'+source['topic'] in sn.get('tags',[])
            and ('Typecast 재준' if fresh else 'Typecast 미소') in sn.get('description',''),
            'Narration, ownership, subject or privacy changed')


def at_slot(video, slot):
    return r.scheduled(video,p.now()) and c.parse(video['status']['publishAt']) == c.parse(slot)


def verify(videos, roster, jobs, *, fresh=False):
    """All target slots, original source holds and active video identities must match."""
    lookup = {r.digest(vid):v for vid,v in videos.items()}
    c.check(len(jobs)==3 and jobs.keys()==roster.keys()
            and sorted(job['slot'] for job in jobs.values())==SLOTS, 'Unexpected target list')
    active = {}
    for key,job in jobs.items():
        source = roster[key]
        c.check(key in lookup and r.private(lookup[key]) and job['state']=='confirmed'
                and job['topic']==source['topic'] and job['video'] in lookup, 'Missing or changed target')
        v = lookup[job['video']]
        identity(v,source,fresh)
        c.check(at_slot(v,job['slot']), 'Reserved time changed')
        active[key] = v
    scheduled = {vid for vid,v in videos.items() if v['status'].get('publishAt')
                 and c.parse(v['status']['publishAt']).date().isoformat()==DAY}
    c.check(scheduled=={v['id'] for v in active.values()} and len(scheduled)==3,
            'Unexpected reservation on target day')
    return active


def no_copies(videos, sources, allowed):
    for vid,v in videos.items():
        if r.digest(vid) in allowed:
            continue
        sn = v['snippet']
        c.check(not any(c.fingerprint(sn['title'])==s['title'] or 'kd-'+s['topic'] in sn.get('tags',[])
                        for s in sources.values()), 'Untracked copy already exists')


def preflight(token, config, roster, state):
    sources = targets(config,roster,state)
    videos = r.inventory(token)
    active = verify(videos,sources,state['jobs'])
    no_copies(videos,sources,set(sources)|{job['video'] for job in state['jobs'].values()})
    notice('Matched all three scheduled Miso videos; Jan 1 KST 10:00, 12:30, 20:00')
    return sources,active


def staged(token, vid, source):
    # A processed upload can take a little while to appear in videos.list.
    for delay in (0,2,4,8,12,16,24,32,40,45):
        if delay:
            time.sleep(delay)
        rows = c.yt(token,'videos',part='snippet,status,contentDetails',id=vid)['items']
        if not rows:
            continue
        v, = rows
        c.check(v['id']==vid and r.private(v)
                and v['status']['uploadStatus'] in ('uploaded','processed'), 'Unexpected staged status')
        if v['status']['uploadStatus']=='processed':
            identity(v,source,True)
            return
    raise c.Closed('Private processing uncertain. Do not upload again.')


def upload(token, key, source, old):
    item,meta,path = p.reviewed(p.DIRECTORY/key,source)
    sha,state = p.current()
    _,legacy = c.ledger()
    at = p.now()
    c.check(window() and p.quota(state,legacy,at)>0 and state['jobs'][key]==old
            and key not in state.get('superseded',{}) and old['sha256']!=item['sha256']
            and old['category']==item['category'], 'Private staging guard')
    location = p.begin(token,item,meta,path,source,None,sha,state,at)
    state.setdefault('superseded',{})[key] = old
    job = dict(state='pending',phase='sending',slot=old['slot'],reservedAt=at.isoformat(),
               topic=source['topic'],sha256=item['sha256'],category=item['category'])
    state['jobs'][key] = job
    sha = p.store(sha,state)
    result = c.request(location,'PUT',token,path.read_bytes(),{'Content-Type':'video/mp4'},
                       label='Send private replacement',session='stream')
    vid = result.get('id')
    c.check(vid and r.digest(vid)!=old['video'] and r.digest(vid)!=key,'Invalid new video receipt')
    job.update(video=r.digest(vid),phase='processing')
    sha = p.store(sha,state)
    staged(token,vid,source)
    job.update(phase='private')
    p.store(sha,state)
    notice('Processed private Jaejun version for '+old['slot'])
    return vid


def reserve(token, video, slot):
    status = r.preserved(video)
    c.check(window() and r.private(video) and video.get('etag')
            and set(r.WRITABLE[:4])<=status.keys() and slot in SLOTS, 'Unsafe reservation update')
    status.update(publishAt=c.parse(slot).astimezone(c.UTC).isoformat().replace('+00:00','Z'),
                  containsSyntheticMedia=True)
    response = c.request(c.API+'videos?part=status','PUT',token=token,headers={'If-Match':video['etag']},
                         body=dict(id=video['id'],status=status),label='Reserve revised narration')
    c.check(response.get('id')==video['id'],'Reservation receipt mismatch')
    c.status(token,video['id'],slot)


def exchange_pair(token, source, old, new_id):
    key = source['key']
    sha,state = p.current()
    job = state['jobs'][key]
    slot,old_id = job['slot'],old['id']
    c.check(window() and job['state']=='pending' and job['phase']=='private'
            and state['superseded'][key]['video']==r.digest(old_id)
            and state['superseded'][key]['slot']==slot and job['video']==r.digest(new_id),
            'Unexpected staged pair')
    both = r.fetch(token,[old_id,new_id])
    before,new = both[old_id],both[new_id]
    identity(before,source,False)
    identity(new,source,True)
    c.check(at_slot(before,slot) and before.get('etag') and new.get('etag') and r.private(new),
            'Scheduled pair changed')
    job.update(phase='exchanging')
    sha = p.store(sha,state)
    c.check(window(), 'Slot no longer safe')
    r.cancel_one(token,old_id,r.record(before))
    both = r.fetch(token,[old_id,new_id])
    c.check(r.private(both[old_id]) and r.private(both[new_id]),'Pair is not private')
    identity(both[new_id],source,True)
    try:
        reserve(token,both[new_id],slot)
    except c.Closed as err:
        # Restore continuity only after an explicit rejection and a fresh, empty
        # slot. A timeout or missing receipt is ambiguous: stop without a retry.
        if str(err).startswith(('Reserve revised narration HTTP 400 ', 'Reserve revised narration HTTP 403 ')):
            live = r.inventory(token)
            prior = live[old_id]
            identity(prior,source,False)
            if (r.private(prior) and r.private(live[new_id]) and
                    not any(v['status'].get('publishAt') and c.parse(v['status']['publishAt'])==c.parse(slot)
                            for v in live.values())):
                reserve(token,prior,slot)
                notice('Previous reservation restored after explicit rejection '+slot)
        raise
    pair = r.fetch(token,[old_id,new_id])
    identity(pair[new_id],source,True)
    c.check(at_slot(pair[new_id],slot) and r.private(pair[old_id]),'Exchange status not confirmed')
    job.pop('phase')
    job.update(state='confirmed',voice='재준')
    p.store(sha,state)
    notice('Confirmed Jaejun; prior version private without schedule '+slot)


def apply(token, config, roster):
    _,state = p.current()
    _,legacy = c.ledger()
    c.check(window() and p.quota(state,legacy,p.now())==3,'Exchange window or quota closed')
    sources,active = preflight(token,config,roster,state)
    original = state['jobs']
    new = {k:upload(token,k,sources[k],original[k]) for k in config['originals']}
    c.check(len(set(new.values()))==3,'Duplicate receipts')
    # All three new files must be processed before the first unscheduling.
    live = r.inventory(token)
    live.update(r.fetch(token,list(new.values())))
    verify(live,sources,original)
    no_copies(live,sources,set(sources)|{job['video'] for job in original.values()}|
              {r.digest(vid) for vid in new.values()})
    for k,vid in new.items():
        identity(live[vid],sources[k],True)
        c.check(r.private(live[vid]),'Unexpected reservation on new upload')
    for k,vid in new.items():
        exchange_pair(token,sources[k],active[k],vid)
    _,final = p.current()
    live = r.inventory(token)
    live.update(r.fetch(token,list(new.values())+[v['id'] for v in active.values()]))
    verify(live,sources,final['jobs'],fresh=True)
    c.check(all(r.private(live[v['id']]) for v in active.values()),'Prior schedule still active')
    notice('Final owner read: 3 new reservations, 3 superseded private, 0 slot conflicts')
