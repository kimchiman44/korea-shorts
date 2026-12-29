"""Requested Korean railway explainer. Only the existing channel job may publish."""
import os
import tempfile
import zipfile
from pathlib import Path
import requests

from . import channel, desk, editorial
from .heritage import Skip
from studio.base import digest, validate as validate_script, write

TOPIC = channel.RAIL_TOPIC
TITLE = channel.RAIL_TITLE
TRIBUTE = channel.RAIL_ALIAS
COVER = ['10km일까', '20km일까']
# Two identical main tracks on one fictional section, no sidings or yards.
# A track consists of a pair of rails, not one of the rails in that pair.
SCRIPT = [
    (TITLE, '', 'question'),
    ('두 역 사이를 잇는 철길이', '', ''),
    ('딱 10km라고 해 보죠.', '딱 십 킬로미터라고 해 보죠.', 'single'),
    ('그 옆에 똑같은 길이로', '', ''),
    ('선로를 하나 더 깔았습니다.', '', 'double'),
    ('기차가 양쪽에서 마주 와도', '', ''),
    ('서로 지나갈 수 있는 복선이죠.', '', ''),
    ('두 선로를 모두 더하면', '', ''),
    ('10 더하기 10, 20km입니다.', '십 더하기 십, 이십 킬로미터입니다.', 'total'),
    ('그런데 노선 길이는요?', '', ''),
    ('여전히 10km입니다.', '여전히 십 킬로미터입니다.', 'route'),
    ('한국철도통계에서도', '', ''),
    ('나란히 놓인 두 선로가', '', ''),
    ('같은 구간을 잇고 있다면', '', ''),
    ('그 구간은 한 번만 셉니다.', '', 'route'),
    ('창밖으로 기차 한 대가 지나가도', '', ''),
    ('내가 갈 길이 두 배가 되진 않잖아요.', '', 'loop'),
]

def card():
    return dict(category='industry', topic=TOPIC, title=TITLE, cover=COVER, label='한국 철도 · 자료 화면',
                tag='복선철도', script='/'.join(t+('~'+v if v else '') for t,v,_ in SCRIPT),
                graph={i:k for i,(_,_,k) in enumerate(SCRIPT) if k},
                sources=[
                    dict(name='세계은행 WDI · 철도 노선 길이 집계 기준 · CC BY 4.0',
                         url='https://databank.worldbank.org/metadataglossary/world-development-indicators/series/IS.RRS.TOTL.KM',
                         terms=['IS.RRS.TOTL.KM','Rail lines (total route-km)',
                                'irrespective of the number of parallel tracks','CC BY-4.0'],
                         claim='같은 노선의 평행한 선로 수와 무관하게 구간을 한 번만 센다.'),
                    dict(name='세계은행 철도 개혁 안내서 · 10km 가상 구간으로 환산한 계산 예시',
                         url='https://documents1.worldbank.org/curated/en/529921469672181559/txt/'
                             '69256-REVISED-ENGLISH-PUBLIC-RR-Toolkit-EN-New-report-date-2017-12-27.txt',
                         terms=['100 km of double track = 200 track-km', '100 km of double track = 100 route-km'],
                         claim='같은 10km 구간에 10km 선로 두 개를 놓는 경우 두 선로의 합은 20km이다.')],
                sourceAt={i:1 for i in range(1,11)},
                queries=[['Korail railway tracks',r'korail|south korea|korea.*rail|rail.*korea|경부선|경의선'],
                         ['KTX train Korea',r'korail|KTX|korea.*rail|rail.*korea'],
                         ['Korea railway',r'korail|korea.*rail|rail.*korea|경부선|경의선']])

def prepare():
    """Use freshly checked evidence and Commons metadata, then the ordinary quality gate."""
    row = card()
    # Both documents independently support the same parallel-track rule. The
    # illustration uses two equal hypothetical tracks, never a national total.
    from studio.base import verify
    facts = []
    for spec in row['sources']:
        result = verify(spec)
        if result['status']=='matched':
            facts.append(result)
        elif result['status']=='mismatch':
            raise Skip('rail evidence changed')
    if not facts:
        raise Skip('rail evidence unavailable')
    if len(facts)==1:
        row['sourceAt'] = {}
    # The Korean statistics definitions were also checked in the official
    # 2019 report (pp. 17-18); credit the definitions, not its graphics.
    ep = desk.build_story(row, facts)
    ep['rail'] = True
    ep['rail_reference'] = ('한국철도통계 통계정보보고서 · 복선 구간의 계산 기준, 17~18쪽 '
                            'https://mods.go.kr/boardDownload.es?bid=12030&list_no=365757&seq=2#page=20')
    try:
        photos = desk.originals(desk.discover(row), TOPIC)
    except (Skip, ValueError, RuntimeError, requests.RequestException):
        # Recheck original hash, attribution, resolution and licence of the
        # railway collection prepared for the channel. Do not reuse any cut.
        collection = next(r for r in desk.read(desk.DATA/'tribute.json') if r['topic']=='KTX 첫차와 철도인')
        photos = desk.originals(desk.pinned(collection['pins']), TOPIC, directed=True)
    return ep, photos


def render(folder, plan):
    """Render one episode without access to OAuth, without a publisher or remote writes."""
    from .film import make
    topics = set(plan['topics'])
    titles = set(plan['titles'])
    if any(channel.fingerprint(t) in topics for t in (TOPIC, TRIBUTE)) or channel.fingerprint(TITLE) in titles:
        raise Skip('rail duplicate')
    ep, photos = prepare()
    profile = editorial.analyze(plan.get('insights', {}))
    ep, receipt = editorial.decide(ep, profile, blocked=lambda t: channel.fingerprint(t) in titles)
    validate_script(ep)
    if ep['title'] != TITLE or ep['beats'][0][0] != TITLE:
        raise Skip('rail script changed')
    ep['editorial'] = receipt
    make(folder, ep, photos, 'story')
    item, meta, path = channel.validate(folder)
    if item['category']!='industry' or item['topic']!=TOPIC or meta['title']!=TITLE:
        raise Skip('rail manifest mismatch')
    write(folder/'editorial.json', receipt)
    qa = channel.read(folder/'qa.json')
    print('::notice title=Rail QA::F1, 1080x1920, 30fps, '
          f"{qa['media']['seconds']:.2f}s, {qa['picture']['decoded']} frames, "
          f"{qa['sources']['used']} photos, {qa['sound']['lufs']} LUFS, "
          f"{qa['sound']['true_peak_dbtp']} dBTP, no errors or warnings. SHA256 {item['sha256']}", flush=True)
    return item


ARCHIVE_HASH = '537c86aaa9e3ef9d0abf318acdb69a4129916e76e63d04e2f537a3493893a71e'
MOVIE_HASH = 'e945c17e71d4a3087e8bad566be0593377c6015dcb4a65abae17fdc3b744b052'
BUNDLE = channel.WORK/'rail.zip'
DELIVERY = {'film.mp4','upload.json','delivery.json','sources.json','qa.json','QA.md',
            'thumbnail.jpg','contact.jpg','storyboard.json','editorial.json','captions.srt',
            'title.txt','script.txt','description.txt','audio.json'}


def unpack(path, folder):
    # Only the one approved, unexpired upload-artifact archive is accepted.
    # Never use an archive path or a command embedded in the archive.
    if path.is_symlink() or path.stat().st_size>245_000_000 or digest(path)!=ARCHIVE_HASH:
        raise Skip('Rail package changed')
    folder.mkdir()
    with zipfile.ZipFile(path) as bundle:
        if sum(file.file_size for file in bundle.infolist())>250_000_000:
            raise Skip('Unexpected rail package size')
        for name in DELIVERY:
            (folder/name).write_bytes(bundle.read(name))
    item,meta,path=channel.validate(folder)
    if (item['topic']!=TOPIC or item['category']!='industry' or item['variant']!='story'
            or meta['title']!=TITLE or item['sha256']!=MOVIE_HASH
            or channel.read(folder/'sources.json')['voice']['preset']!='F1'):
        raise Skip('Wrong approved railway delivery')
    return item


def delivery(folder, plan):
    if (any(channel.fingerprint(t) in plan['topics'] for t in (TOPIC, TRIBUTE))
            or channel.fingerprint(TITLE) in plan['titles']):
        raise Skip('Railway subject is already occupied')
    # Only fully validated folders are visible to the publisher. If the
    # one-day artifact expires, repeat full asset verification and QA.
    try:
        with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
            stage=Path(tmp)/'verified'
            if BUNDLE.is_file():
                item=unpack(BUNDLE,stage)
                print('::notice title=Rail delivery::Verified the exact reviewed MP4 and metadata.')
            else:
                item=render(stage,plan)
            if folder.exists():
                raise Skip('Occupied queue directory')
            stage.rename(folder)
            return item
    except (requests.RequestException,channel.Closed,ValueError,TypeError,KeyError,
            OSError,RuntimeError,IndexError,zipfile.BadZipFile) as exc:
        print('::warning::Requested railway Short held for review. No replacement.')
        raise Skip('Rail review') from exc


def preview():
    if (os.environ.get('GITHUB_EVENT_NAME')!='push' or os.environ.get('PUBLISH')!='false'
            or os.environ.get('RAIL_PREVIEW')!='true'):
        raise RuntimeError('Preview only')
    plan = channel.read(channel.WORK/'plan.json')
    try:
        render(channel.WORK/'rail', plan)
    except Skip as exc:
        print('::error title=Rail::'+str(exc)[:80])
        raise


if __name__=='__main__':
    preview()
