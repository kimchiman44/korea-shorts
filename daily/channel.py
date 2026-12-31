"""Privileged boundary. Run with python -I. No model, renderer or pip imports."""
import base64, datetime as dt, hashlib, json, math, os, re, statistics, sys, time
from collections import Counter
from pathlib import Path
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.parse import urlencode, urlsplit
from urllib.error import HTTPError

CHANNEL='UCjn1TXesnwVh-vEKk7nUJ-g'
REPO='kimchiman44/korea-shorts'
API='https://www.googleapis.com/youtube/v3/'
STATE='https://api.github.com/repos/'+REPO+'/contents/daily/ledger.json'
KST=dt.timezone(dt.timedelta(hours=9))
UTC=dt.timezone.utc
START=dt.date(2026,12,28)
CLOCKS=('10:00','12:30')
MAX_DAILY=3
MIN_GAP=2*60*60
TRIBUTE_START=dt.date(2026,12,26)
TRIBUTE_TIME='17:30'
WORK=Path('queue')
RAIL_TOPIC='한국 철도 노선 길이'
RAIL_TITLE='철길이 두 줄이면 노선 길이도 두 배일까요?'
RAIL_ALIAS='침목 위의 발자국'

class Closed(RuntimeError):pass

class Reservations(dict):
    retry_after=None
    slot_floor=None

def check(ok,why):
    if not ok:raise Closed(why)

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None

def request(url,method='GET',token='',body=None,headers=None,label='API',session=False,optional=False):
    h={'User-Agent':'Korea-Shorts-Schedule/1.0',**(headers or {})}
    if token:h['Authorization']='Bearer '+token
    if isinstance(body,dict):
        body=json.dumps(body,ensure_ascii=False).encode()
        h['Content-Type']='application/json'
    req=Request(url,data=body,method=method,headers=h)
    attempts=3 if method=='GET' and not optional else 1
    for attempt in range(attempts):
        try:
            with build_opener(NoRedirect()).open(req,timeout=6 if optional else 360 if session else 45) as r:
                if session is True:return r.headers['Location']
                return json.load(r)
        except HTTPError as e:
            if e.code in (429,500,502,503,504) and attempt+1<attempts:
                time.sleep(3*(attempt+1));continue
            reason=''
            try:
                err=json.load(e)['error']
                reason=err if isinstance(err,str) else err['errors'][0]['reason']
            except Exception:pass
            if not re.fullmatch('[a-zA-Z_]{1,45}',reason):reason=''
            raise Closed(f'{label} HTTP {e.code} {reason}') from None
        except (OSError,ValueError,KeyError):
            if attempt+1>=attempts:raise Closed(label+' response unconfirmed') from None
            time.sleep(3)

def grant():
    raw=os.environ.get('YOUTUBE_OAUTH','')
    check(raw,'YOUTUBE_OAUTH missing')
    cfg=json.loads(raw)
    check(set(cfg)=={'client_id','client_secret','refresh_token'} and all(cfg.values()),'OAuth format')
    grant=request('https://oauth2.googleapis.com/token','POST',
             body=urlencode(dict(cfg,grant_type='refresh_token')).encode(),label='OAuth')
    return grant

def auth():
    return grant()['access_token']

def yt(token,endpoint,**params):
    return request(API+endpoint+'?'+urlencode(params),token=token,label=endpoint)

def channel(token):
    channels=yt(token,'channels',mine='true',part='id,contentDetails')['items']
    check([c['id'] for c in channels]==[CHANNEL],'Channel mismatch')
    return channels[0]['contentDetails']['relatedPlaylists']['uploads']

def fingerprint(s):
    return hashlib.sha256(re.sub(r'[^가-힣a-z0-9]','',s.lower()).encode()).hexdigest()[:24]

def parse(s):
    return dt.datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(KST)

def inventory(token,book=None,sections=None):
    by_topic={entry['topic']:slot for slot,entry in (book or {}).items()}
    playlist=channel(token)
    slots={}; topics=set(); titles=set(); variants={}; durations={}; page=''; completed=set()
    for _ in range(100):
        params=dict(playlistId=playlist,part='contentDetails',maxResults=50)
        if page:params['pageToken']=page
        result=yt(token,'playlistItems',**params)
        ids=[it['contentDetails']['videoId'] for it in result['items']]
        if ids:
            data=yt(token,'videos',id=','.join(ids),part='snippet,status,contentDetails')['items']
            check(len(data)==len(ids),'Incomplete channel inventory')
            for it in data:
                st=it['status'];sn=it['snippet']
                check(sn['channelId']==CHANNEL,'Inventory channel mismatch')
                if 'publishAt' in st:slots[it['id']]=parse(st['publishAt']).isoformat()
                elif st.get('privacyStatus')=='public':slots[it['id']]=parse(sn['publishedAt']).isoformat()
                titles.add(fingerprint(sn['title']))
                for tag in sn.get('tags',[]):
                    if re.fullmatch('kd-[0-9a-f]{24}',tag):
                        topics.add(tag[3:])
                        # A tagged public video can appear a few seconds after its
                        # planned time. Never collapse unrelated simultaneous videos.
                        planned=by_topic.get(tag[3:])
                        if planned and st.get('privacyStatus')=='public':
                            actual=slots[it['id']]
                            if actual[:10]==planned[:10] and abs((parse(actual)-parse(planned)).total_seconds())<120:
                                slots[it['id']]=planned
                        if st.get('publishAt') and st.get('uploadStatus')=='processed':
                            completed.add((parse(st['publishAt']).isoformat(),tag[3:]))
                    if sections is not None and tag.startswith('kd-section-') and tag[11:] in CATEGORIES:
                        sections[it['id']]=tag[11:]
                    if tag in ('kd-style-story','kd-style-brisk'):
                        special='kd-section-tribute' in sn.get('tags',[])
                        variants[it['id']]=('tribute-' if special else '')+tag[9:]
                if st.get('privacyStatus')=='public':
                    match=re.fullmatch(r'PT(?:(\d+)M)?(?:(\d+)S)?',it['contentDetails']['duration'])
                    if match:
                        m,s=match.groups();d=int(m or 0)*60+int(s or 0)
                        if 25<=d<=60:durations[it['id']]=d
        page=result.get('nextPageToken')
        if not page:break
    else:raise Closed('Inventory pagination incomplete')
    return list(slots.values()),topics,titles,variants,durations,completed

def infer(rows,variants,durations):
    # A bounded experiment, not a causal claim. Give each film one vote.
    for split in (variants,{k:'brisk' if v<=35 else 'story' for k,v in durations.items()}):
        groups={'story':[],'brisk':[]}
        for video,views,percentage in rows:
            if video in split and views>=50 and percentage is not None:
                groups[split[video]].append(float(percentage))
        if min(map(len,groups.values()))>=3:
            diff=statistics.median(groups['story'])-statistics.median(groups['brisk'])
            if abs(diff)>=4:return 'story' if diff>0 else 'brisk'
    return ''

def learn(token,today,variants,durations,rows_out=None):
    params=dict(ids='channel==MINE',startDate=str(today-dt.timedelta(days=32)),
                endDate=str(today-dt.timedelta(days=3)),dimensions='video',
                metrics='views,averageViewPercentage',sort='-views',maxResults=200)
    try:
        report=request('https://youtubeanalytics.googleapis.com/v2/reports?'+urlencode(params),
                       token=token,label='Analytics')
        rows=[(video,int(views),float(percent)) for video,views,percent in report.get('rows',[])
              if isinstance(video,str) and percent is not None and int(views)>=0
              and math.isfinite(float(percent)) and float(percent)>=0]
        pick,tribute_pick=preferences(rows,variants,durations)
        if rows_out is not None:rows_out.extend(rows)
        print('Analytics connected. '+('Weighted pacing.' if pick else 'Balanced exploration.'))
        return pick,tribute_pick
    except (TypeError,AttributeError,ValueError,KeyError,OverflowError):
        print('::warning::Unrecognized Analytics response. Using balanced exploration.')
        return '',''
    except Closed as exc:
        print('::warning::'+str(exc)+'; use balanced exploration')
        return '',''

def preferences(rows,variants,durations):
    special={k:v[8:] for k,v in variants.items() if v.startswith('tribute-')}
    general={k:v for k,v in variants.items() if k not in special}
    return (infer(rows,general,{k:d for k,d in durations.items() if k not in special}),
            infer(rows,special,{}))

SECTIONS=('technology','industry','food','sports','nature','history')

CATEGORIES=SECTIONS+("tribute",)

def valid_photo(a,topic,description,category):
    if a.get('role')!=topic or not a.get('attribution') or a['attribution'] not in description:
        return False
    if category in ('nature','history'):
        return (a.get('code') in ('A','A/F') and a.get('license')=='KOGL Type 1'
                and a.get('original','').startswith('https://www.khs.go.kr/unisearch/images/')
                and a['original'] in description)
    if category not in CATEGORIES or a.get('provider')!='commons':return False
    page='https://commons.wikimedia.org/?curid='+str(a.get('id'))
    if (not isinstance(a.get('id'),int) or page!=a.get('page') or page not in description
            or not a.get('original','').startswith('https://upload.wikimedia.org/wikipedia/commons/')
            or not re.fullmatch('[0-9a-f]{64}',a.get('sha256',''))):return False
    lic=a.get('license','');terms=a.get('license_url','')
    if not terms or terms not in description or lic not in description:return False
    if lic=='KOGL Type 1':return urlsplit(terms).hostname in ['www.kogl.or.kr','kogl.or.kr'] and '/info/licenseType1.do' in terms
    if lic in ('CC0','CC0 1.0'):return terms=='https://creativecommons.org/publicdomain/zero/1.0/'
    return bool(re.fullmatch(r'CC BY (?:2\.0|2\.5|3\.0|4\.0)',lic)
                and terms.rstrip('/')=='https://creativecommons.org/licenses/by/'+lic.split()[-1])

def windows(now,book=None):
    day=max(START,now.date())
    # Manual previews can scan up to four weeks. The batch limit is still three.
    extra=(os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('EXTRA_DAY')=='true')
    last=now.date()+dt.timedelta(days=28 if extra else 21)
    # A partially processed manual day can be completed by the next cron.
    # Only the existing day is eligible, never an extra blank day.
    next_day=last+dt.timedelta(days=1)
    confirmed=sum(1 for k,v in (book or {}).items() if k[:10]==str(next_day) and v['state']=='confirmed' and v.get('category')!='tribute')
    if not extra and 0<confirmed<len(CLOCKS):last=next_day
    while day<=last:
        for clock in CLOCKS:
            stamp=dt.datetime.combine(day,dt.time.fromisoformat(clock),KST)
            if stamp>=now+dt.timedelta(hours=3):yield stamp.isoformat()
        day+=dt.timedelta(days=1)

def merge_slots(occupied,book):
    # A playlist page can omit existing manual reservations. Take the largest
    # count at each KST minute without adding the same video twice. Preserve
    # exact live times for the spacing check, including multiple simultaneous IDs.
    result=list(occupied)
    needed=Counter(getattr(book,'slot_floor',None) or {})
    needed |= Counter((book or {}).keys())
    visible=Counter(v[:16] for v in result)
    for stamp,n in needed.items():
        result.extend([stamp]*max(0,n-visible[stamp[:16]]))
    return result

def choose(now,occupied,book=None):
    free=[]
    occupied=merge_slots(occupied,book)
    for slot in windows(now,book):
        same=[v for v in occupied if v[:10]==slot[:10]]
        regular=sum(not is_tribute(v) and (book or {}).get(v,{}).get('category')!='tribute' for v in same)
        if len(same)>=MAX_DAILY or regular>=len(CLOCKS):continue
        if any(abs((parse(v)-parse(slot)).total_seconds())<MIN_GAP for v in same):continue
        occupied.append(slot)
        free.append(slot)
        if len(free)==len(CLOCKS):break
    return free

def is_tribute(slot):
    return slot[11:16]==TRIBUTE_TIME

def allocation(now,occupied,book):
    if getattr(book,'retry_after',None) and now<book.retry_after:return []
    # All production runs share the KST daily budget, including pending attempts.
    # Existing entries without reservedAt still occupy their release dates.
    sent=[v for v in book.values() if v.get('reservedAt') and parse(v['reservedAt']).date()==now.date()]
    budget=MAX_DAILY-len(sent)
    if budget<=0:return []
    occupied=merge_slots(occupied,book)
    tribute=[]
    today=now.date()
    for day in (today,today+dt.timedelta(days=1)):
        if any(v.get('category')=='tribute' for v in sent):break
        if day<TRIBUTE_START:continue
        time=dt.datetime.combine(day,dt.time.fromisoformat(TRIBUTE_TIME),KST)
        if time<now+dt.timedelta(hours=3):continue
        same=[x for x in occupied if x[:10]==str(day)]
        if len(same)>=MAX_DAILY or any(book.get(x,{}).get('category')=='tribute'
                or abs((parse(x)-time).total_seconds())<MIN_GAP for x in same):continue
        tribute=[time.isoformat()]
        break
    regular=choose(now,occupied+tribute,book)
    return (tribute+regular)[:budget]

def ledger():
    result=request(STATE+'?ref=main',token=os.environ['GH_STATE'],label='Read ledger')
    book=json.loads(base64.b64decode(result['content']))
    check(book.get('version')==1 and isinstance(book['slots'],dict),'State incompatible')
    slots=Reservations(book['slots'])
    slots.voice_attempts=book.get('voiceAttempts',{})
    check(isinstance(slots.voice_attempts,dict),'Invalid recording claims')
    if 'uploadRetryAt' in book:slots.retry_after=parse(book['uploadRetryAt'])
    slots.slot_floor=book.get('slotFloor',{})
    check(isinstance(slots.slot_floor,dict) and all(
        type(n) is int and 1<=n<=5000 and parse(k).isoformat()==k and k[16:]==':00+09:00'
        for k,n in slots.slot_floor.items()),'Invalid reservation counts')
    return result['sha'],slots

def save(sha,slots):
    doc=dict(version=1,slots=slots)
    if getattr(slots,'slot_floor',None):doc['slotFloor']=slots.slot_floor
    if getattr(slots,'voice_attempts',None):doc['voiceAttempts']=slots.voice_attempts
    if getattr(slots,'retry_after',None):doc['uploadRetryAt']=slots.retry_after.isoformat()
    data=json.dumps(doc,sort_keys=True,indent=1).encode()+b'\n'
    payload=dict(message='Record Shorts scheduling checkpoint [skip ci]',branch='main',
                 sha=sha,content=base64.b64encode(data).decode())
    return request(STATE,'PUT',token=os.environ['GH_STATE'],body=payload,label='Write ledger')['content']['sha']

def read_insights(token,today,variants,durations,sections,rows):
    """Only the trusted stdlib adapter runs with authorization. No skill code here."""
    import importlib.util
    path=Path(__file__).resolve().with_name('insights.py')
    check(path.resolve()==path and path.is_file(),'Unexpected analysis path')
    spec=importlib.util.spec_from_file_location('_channel_insights',path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    def metadata(token,resource,**params):
        check(resource in ('channels','playlistItems','videos'),'Unsupported read')
        return request(API+resource+'?'+urlencode(params),token=token,label=resource,optional=True)

    def analytics(url,*,token,label):
        check(url.startswith('https://youtubeanalytics.googleapis.com/v2/reports?'),'Unsupported report')
        return request(url,token=token,label=label,optional=True)

    return module.collect(metadata,analytics,token,today,variants,durations,sections,rows=rows)

def railway_task(items,topics,titles,booked):
    # Only consume an ordinary, already-allocated regular slot. A pending
    # upload is just as binding as a confirmed one. Never reserve by forecast.
    only=os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('RAIL_ONLY')=='true'
    hashes={fingerprint(RAIL_TOPIC),fingerprint(RAIL_ALIAS)}
    if hashes.intersection(topics) or fingerprint(RAIL_TITLE) in titles:
        topics.update(hashes)
        return [] if only else items
    for item in items:
        slot=item['slot']
        if is_tribute(slot) or any(day[:10]==slot[:10] and field=='industry' for day,field in booked.items()):
            continue
        item.update(rail=True,variant='story')
        return [item] if only else items
    return [] if only else items


def plan(token,now):
    sha,book=ledger()
    sections={}
    slots,topics,titles,variants,durations,completed=inventory(token,book,sections)
    updated=False
    for slot,entry in book.items():
        if entry['state']=='pending':
            if (slot,entry['topic']) in completed:
                entry['state']='confirmed'
                updated=True
            else:
                print('::warning::Unconfirmed upload held for review, not resending:',slot)
    if updated and os.environ.get('PUBLISH')=='true':save(sha,book)
    recent=[book[k].get('angle','') for group in (True,False)
            for k in sorted(s for s in book if is_tribute(s)==group)[-6:]]
    for v in book.values():topics.add(v['topic'])
    # Count only live public/scheduled videos here. No titles or private IDs in logs.
    days=[str(now.date()+dt.timedelta(days=i)) for i in range(1,22)]
    counts={day:0 for day in days}
    for s in slots:
        if s[:10] in counts:counts[s[:10]]+=1
    exceptions=[f'{day} {n}편' for day,n in counts.items() if n!=MAX_DAILY]
    print(f'::notice title=YouTube KST::예약 {days[0]} ~ {days[-1]} 중 '
          f'{len(days)-len(exceptions)}일은 각 {MAX_DAILY}편. 나머지 날짜는 '+(', '.join(exceptions) or '없음'))
    guarded=merge_slots(slots,book)
    held=sum(s[:10] in counts for s in guarded)-sum(counts.values())
    if held:print('::notice title=KST::Additional occupied slots from verified records:',held)
    free=allocation(now,slots,book)
    if os.getenv('GITHUB_EVENT_NAME')=='push' and os.getenv('TRIBUTE_PREVIEW')=='true':
        free=[s for s in free if is_tribute(s)]
    if os.getenv('RAIL_PREVIEW')=='true' and os.getenv('GITHUB_EVENT_NAME')=='push':
        # Forecast only. Never add the projected time to tasks or the ledger.
        tomorrow=dt.datetime.combine(now.date()+dt.timedelta(days=1),dt.time.min,KST)
        future=[k for k in allocation(tomorrow,slots,book) if not is_tribute(k)
                and not any(s[:10]==k[:10] and v.get('category')=='industry' for s,v in book.items())]
        print('::notice title=Rail outlook::Next KST candidate',next(iter(future),'none'))
    rows=[]
    pick,tribute_pick=learn(token,now.date(),variants,durations,rows)
    # Never pass private analytics to logs, artifacts, the public ledger or the NAS.
    insights=None
    push=os.getenv('GITHUB_EVENT_NAME')=='push'
    preview=push and os.getenv('CHECK_FEEDBACK')=='true' and os.getenv('PUBLISH')!='true'
    if os.getenv('YT_FEEDBACK','on')!='off' and (preview or (free and not push)):
        try:
            insights=read_insights(token,now.date(),variants,durations,sections,rows)
            print('Read-only analysis completed. Optional data gaps:',len(insights['warnings']))
            if preview:
                print('::notice title=Analysis sources::Aggregate / curves / public sample available:',
                      bool(insights['channel']),bool(insights['curves']),len(insights['competitors'])>=4)
                if insights['warnings']:
                    print('::notice title=Analysis gaps::',', '.join(insights['warnings']))
        except Exception:
            insights=None
            print('::warning::Optional analysis unavailable. Retaining existing selection.')
    print('::notice title=KST::Channel verified. Available KST slots:', ', '.join(free) or 'none')
    items=[]
    for i,slot in enumerate(free):
        if is_tribute(slot):
            # Keep the first two narrated pilots at the reviewed speed.
            tried=sum(entry.get('category')=='tribute' for entry in book.values())
            base=tribute_pick or 'story'
            other='brisk' if base=='story' else 'story'
            style='story' if tried<4 else (other if tried%(4 if tribute_pick else 2)==1 else base)
            items.append(dict(slot=slot,variant=style))
            continue
        j=CLOCKS.index(slot[11:16])
        other='brisk' if pick=='story' else 'story'
        # Keep one exploratory regular slot per three broadcasts.
        index=(parse(slot).date()-START).days*len(CLOCKS)+j
        style=(other if index%3==1 else pick) if pick else ['story','brisk'][(j+(parse(slot).date()-START).days)%2]
        items.append(dict(slot=slot,variant=style))
    booked={k:v.get('category','history') for k,v in book.items() if k[:10] in {s[:10] for s in free}}
    if os.getenv('GITHUB_EVENT_NAME') in ('workflow_dispatch','schedule'):
        items=railway_task(items,topics,titles,booked)
    WORK.mkdir(exist_ok=True)
    payload=dict(tasks=items,topics=sorted(topics),titles=sorted(titles),angles=recent,booked=booked)
    if insights is not None:payload['insights']=insights
    (WORK/'plan.json').write_text(json.dumps(payload),encoding='utf8')
    if 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'],'a') as f:
            print('count='+str(len(items)),file=f)
            print('rail='+str(any(t.get('rail') for t in items)).lower(),file=f)

def read(p):
    return json.loads(p.read_text(encoding='utf-8'))

def validate(folder):
    qa=read(folder/'qa.json')
    check(qa['passed'] is True and not qa['errors'] and not qa['warnings'],'QA failed')
    media=qa['media']
    check((media['width'],media['height'],media['fps'])==(1080,1920,30)
          and 25<=media['seconds']<=60,'Wrong format')
    item=read(folder/'delivery.json'); meta=read(folder/'upload.json')
    check(item['variant'] in ('brisk','story') and re.fullmatch(r'\d{13}',item['key']),'Invalid manifest')
    check(meta['handle']=='@한국의발견스토리' and 0<len(meta['title'])<=95 and
          0<len(meta['description'].encode())<=5000,'Invalid metadata')
    src=read(folder/'sources.json')
    # No untrusted imports in the OAuth process. Fail closed even on old review archives.
    approved=read(Path(__file__).with_name('narrator.json'))
    check(src.get('voice')==approved and approved.get('synthetic') is True
          and ('AI로 합성한 한국어 내레이션 · Typecast '+approved['preset']+' | ') in meta['description'],
          'Wrong channel narrator, delivery profile or voice disclosure')
    check(item['topic'] in meta['description'] and src['episode']=='90_k'+item['key'],'Topic mismatch')
    check(src['facts'] and all(x['status']=='matched' and x['terms'] for x in src['facts']),'Evidence missing')
    category=item.get('category')
    check(category in CATEGORIES and len({m['sha1'] for m in src['media']})>=7 and
          all(valid_photo(a,item['topic'],meta['description'],category) for a in src['media']),
          'Asset licence mismatch')
    path=folder/'film.mp4'
    check(path.is_file() and not path.is_symlink() and 100000<path.stat().st_size<220_000_000,'Invalid file')
    check(hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'],'Movie changed after QA')
    return item,meta,path

def status(token,video,slot):
    for attempt in range(7):
        if attempt:time.sleep(min(35,5*attempt))
        items=yt(token,'videos',part='status,snippet',id=video)['items']
        if not items:continue
        data=items[0];st=data['status']
        check(data['snippet']['channelId']==CHANNEL,'Wrong destination')
        check(st['uploadStatus'] not in ('deleted','rejected','failed'),'YouTube processing failed')
        if st.get('privacyStatus')=='private' and st.get('publishAt') and parse(st['publishAt'])==parse(slot):
            if st['uploadStatus']=='processed':return
    raise Closed('Processing or scheduled time not confirmed. Do not resubmit.')

def upload(token,slot,folder):
    item,meta,path=validate(folder)
    topic=fingerprint(item['topic']);title=fingerprint(meta['title'])
    sha,book=ledger()
    slots,topics,titles,_,_,_=inventory(token,book)
    now=dt.datetime.now(KST)
    check(slot in allocation(now,slots,book),'Slot unavailable or too close')
    check(topic not in topics and title not in titles and
          all(v['topic']!=topic for v in book.values()),'Duplicate video')
    rail_topics={fingerprint(RAIL_TOPIC),fingerprint(RAIL_ALIAS)}
    if topic in rail_topics:
        check(not (rail_topics & (topics | {v['topic'] for v in book.values()})), 'Duplicate railway subject')
        if topic==fingerprint(RAIL_TOPIC):
            check(meta['title']==RAIL_TITLE and item.get('category')=='industry','Wrong railway delivery')
    category=item.get('category','history')
    today=[v.get('category','history') for k,v in book.items() if k[:10]==slot[:10]]
    check((category=='tribute')==is_tribute(slot),'Incorrect programme for time')
    check(category not in today,'Category already scheduled today')
    if category in ('nature','history'):check(not set(today)&{'nature','history'},'Heritage quota')
    tags=['kd-section-'+category,'kd-'+topic,'kd-style-'+item['variant'],item['topic'],'한국의발견','Shorts']
    payload=dict(snippet=dict(title=meta['title'],description=meta['description'],tags=tags,
                       categoryId={'technology':'28','sports':'17'}.get(category,'27'),defaultLanguage='ko',defaultAudioLanguage='ko'),
                 status=dict(privacyStatus='private',publishAt=parse(slot).astimezone(UTC).isoformat().replace('+00:00','Z'),
                       selfDeclaredMadeForKids=False,containsSyntheticMedia=True))
    url='https://www.googleapis.com/upload/youtube/v3/videos?part=snippet,status&uploadType=resumable&notifySubscribers=false'
    location=request(url,'POST',token,payload,{'X-Upload-Content-Type':'video/mp4',
                  'X-Upload-Content-Length':str(path.stat().st_size)},label='Begin insert',session=True)
    u=urlsplit(location)
    check(u.scheme=='https' and u.netloc in ('www.googleapis.com','youtube.googleapis.com','upload.youtube.com')
          and u.path.startswith('/upload/youtube/'),'Unexpected upload host')
    # Transaction fence immediately before the single media PUT. An ambiguous
    # response must never be retried blindly, even after the runner disappears.
    angle=item.get('angle','')
    check(not angle or re.fullmatch('[0-9a-f]{24}',angle),'Bad angle fingerprint')
    book[slot]=dict(topic=topic,state='pending',angle=angle,category=category,reservedAt=now.isoformat())
    sha=save(sha,book)
    result=request(location,'PUT',token,path.read_bytes(),{'Content-Type':'video/mp4'},
                   label='Send video',session='stream')
    check(result.get('id'),'Upload result missing')
    status(token,result['id'],slot)
    book[slot]['state']='confirmed'
    save(sha,book)
    print('::notice title=YouTube KST::CONFIRMED',slot,flush=True)

def redubbing():
    return Path(__file__).with_name('redub.hold').exists()

def main():
    check(os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REF')=='refs/heads/main',
          'Authorized repository and branch required')
    command=sys.argv[1]
    if redubbing():
        check(command=='plan','Redubbing in progress. Uploads on hold.')
        WORK.mkdir(exist_ok=True)
        (WORK/'plan.json').write_text('{"tasks":[]}\n',encoding='utf-8')
        with open(os.environ['GITHUB_OUTPUT'],'a') as out:
            print('count=0',file=out)
            print('rail=false',file=out)
        print('::notice title=Redub::New reservations on hold while replacing the narration')
        return
    if command=='plan':
        plan(auth(),dt.datetime.now(KST))
    elif command=='publish':
        check(os.environ.get('GITHUB_EVENT_NAME') in ('workflow_dispatch','schedule')
              and os.environ.get('PUBLISH')=='true','Publishing disabled')
        tasks=read(WORK/'plan.json')['tasks']
        if os.getenv('GITHUB_EVENT_NAME')=='workflow_dispatch' and os.getenv('RAIL_ONLY')=='true':
            check(len(tasks)==1 and tasks[0].get('rail') is True,'Expected only the requested railway Short')
        extras=sum(is_tribute(task['slot']) for task in tasks)
        check(extras<=1 and len(tasks)-extras<=len(CLOCKS) and len(tasks)<=MAX_DAILY,'Batch limit')
        count=0
        for i,task in enumerate(tasks):
            folder=WORK/str(i)
            if not folder.exists() and (WORK/f'held-{i}').is_file():
                print('::warning::No film cleared review for',task['slot'])
                continue
            if not (folder/'delivery.json').is_file():raise Closed('Missing completed video')
            if task.get('rail'):
                check(read(folder/'delivery.json')['topic']==RAIL_TOPIC and
                      read(folder/'upload.json')['title']==RAIL_TITLE,'Unexpected requested film')
            try:upload(auth(),task['slot'],folder)
            except Closed as err:
                if str(err).endswith(' uploadLimitExceeded'):
                    sha,book=ledger()
                    book.retry_after=dt.datetime.now(KST)+dt.timedelta(hours=24)
                    save(sha,book)
                    print('::warning::YouTube upload limit. Paused until',book.retry_after.isoformat())
                    return
                raise
            count+=1
        check(count,'No finished videos')
    else:raise Closed('Bad command')

if __name__=='__main__':
    try:main()
    except Closed as err:
        print('::error::'+str(err));sys.exit(1)
    except Exception as err:
        print('::error::Channel stopped safely ('+type(err).__name__+')');sys.exit(1)
