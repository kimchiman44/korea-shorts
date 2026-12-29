"""One manually requested public release of a single verified delivery."""
import importlib.util
import os
import re
import sys
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('channel', root/'daily/channel.py')
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)
ARCHIVE = '537c86aaa9e3ef9d0abf318acdb69a4129916e76e63d04e2f537a3493893a71e'
MOVIE = 'e945c17e71d4a3087e8bad566be0593377c6015dcb4a65abae17fdc3b744b052'
TOPIC = c.fingerprint(c.RAIL_TOPIC)
ALIAS = c.fingerprint(c.RAIL_ALIAS)
TAG = 'kd-' + TOPIC


def unpack():
    path=Path('rail.zip')
    c.check(path.is_file() and not path.is_symlink() and path.stat().st_size<50000000 and
            c.hashlib.sha256(path.read_bytes()).hexdigest()==ARCHIVE,'Unexpected package')
    dest=Path('rail-verified')
    dest.mkdir()
    with zipfile.ZipFile(path) as z:
        for k in ('film.mp4','qa.json','delivery.json','upload.json','sources.json'):
            (dest/k).write_bytes(z.read(k))
    checked(dest)


def checked(dest):
    item,meta,path=c.validate(dest)
    c.check(item['sha256']==MOVIE and item['topic']==c.RAIL_TOPIC and
            item['category']=='industry' and item['variant']=='story' and
            meta['title']==c.RAIL_TITLE and c.read(dest/'sources.json')['voice']['preset']=='F1',
            'Unexpected railway delivery')
    return item,meta,path


def verify(token,video):
    c.check(re.fullmatch(r'[a-zA-Z0-9_-]{11}',video or ''),'Missing public video ID')
    for n in range(15):
        if n:c.time.sleep(min(15,3*n))
        rows=c.yt(token,'videos',part='snippet,status',id=video)['items']
        if not rows:continue
        row,=rows
        snippet=row['snippet']
        status=row['status']
        c.check(row['id']==video and snippet['channelId']==c.CHANNEL and
                snippet['title']==c.RAIL_TITLE and TAG in snippet.get('tags',[]),'Unexpected upload identity')
        c.check(status['uploadStatus'] not in ('failed','rejected','deleted'),'Processing failed')
        if status['uploadStatus']=='processed' and status['privacyStatus']=='public' and not status.get('publishAt'):
            return c.parse(snippet['publishedAt']).isoformat()
    raise c.Closed('Public visibility unconfirmed. Do not upload again.')


def release():
    item,meta,path=checked(Path('rail-verified'))
    token=c.auth()
    sha,book=c.ledger()
    slots,topics,titles,_,_,_=c.inventory(token,book)
    now=c.dt.datetime.now(c.KST)
    c.check(now.date()==c.dt.date(2026,12,29),'Release window closed')
    c.check(not book.retry_after or book.retry_after<=now,'Platform cooldown')
    c.check(not ({TOPIC,ALIAS} & (topics|{v['topic'] for v in book.values()}))
            and c.fingerprint(c.RAIL_TITLE) not in titles,'Existing railway item. Do not resubmit.')
    slot=now.replace(microsecond=0).isoformat()
    occupied=c.merge_slots(slots,book)
    c.check(not any(abs((c.parse(s)-now).total_seconds())<c.MIN_GAP for s in occupied),
            'Another video too close')
    c.check(slot not in book,'Occupied release time')
    tags=['kd-section-industry',TAG,'kd-style-story',c.RAIL_TOPIC,'한국의발견','Shorts']
    body=dict(snippet=dict(title=c.RAIL_TITLE,description=meta['description'],tags=tags,categoryId='27',
                           defaultLanguage='ko',defaultAudioLanguage='ko'),
              status=dict(privacyStatus='public',selfDeclaredMadeForKids=False,containsSyntheticMedia=True))
    url='https://www.googleapis.com/upload/youtube/v3/videos?part=snippet,status&uploadType=resumable&notifySubscribers=false'
    try:
        location=c.request(url,'POST',token,body,{'X-Upload-Content-Type':'video/mp4',
                            'X-Upload-Content-Length':str(path.stat().st_size)},label='Begin insert',session=True)
        u=c.urlsplit(location)
        c.check(u.scheme=='https' and u.netloc in ('www.googleapis.com','youtube.googleapis.com','upload.youtube.com')
                and u.path.startswith('/upload/youtube/'),'Unexpected upload destination')
        book[slot]=dict(topic=TOPIC,state='pending',angle=item['angle'],category='industry',
                        reservedAt=now.isoformat(),release='manual-public')
        sha=c.save(sha,book)
        result=c.request(location,'PUT',token,path.read_bytes(),{'Content-Type':'video/mp4'},
                         label='Send video',session='stream')
    except c.Closed as exc:
        if str(exc).endswith(' uploadLimitExceeded'):
            book.retry_after=now+c.dt.timedelta(hours=24)
            c.save(sha,book)
        raise
    video=result.get('id')
    public_at=verify(token,video)
    print('::notice title=PUBLIC::'+video+' '+public_at,flush=True)
    book[slot].update(state='confirmed',publicAt=public_at)
    c.save(sha,book)


if __name__=='__main__':
    try:
        if sys.argv[1:] == ['verify']:
            unpack()
        else:
            c.check(sys.argv[1:]==['release'] and os.environ.get('GITHUB_REPOSITORY')==c.REPO and
                    os.environ.get('GITHUB_EVENT_NAME')=='push' and
                    os.environ.get('GITHUB_REF')=='refs/tags/public-rail-20261229-e945c17e71d4' and
                    os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('PUBLIC_FILM')==MOVIE,
                    'Explicit railway release only')
            release()
    except c.Closed as exc:
        print('::error title=Rail release::'+str(exc))
        sys.exit(1)
    except Exception as exc:
        print('::error title=Rail release::Stopped safely '+type(exc).__name__)
        sys.exit(1)
