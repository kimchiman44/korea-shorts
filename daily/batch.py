"""Render with no channel credentials. Only complete, validated directories enter the queue."""
import shutil
from datetime import date
from .channel import WORK, read, fingerprint, validate
from .heritage import Skip, record, photos
from .film import make
from . import editorial
from studio.base import write, validate as validate_episode
from .scripts import feature, FEATURES
from .explore import candidates, auto
from .desk import SEEDS, prepare
from .channel import CLOCKS,SECTIONS,is_tribute
from collections import Counter


def starters():
    # The accession numbers are stable even if the catalogue is re-sorted.
    # Recheck designation, name, facts and licences on every production run.
    for key,kind,no,region,name in [
        ('1333700060000','13',6,'37','경주 황룡사지'),
        ('1123100040000','12',4,'31','안양 중초사지 당간지주'),
        ('1333400120000','13',12,'34','공주 공산성'),
        ('1353600030000','15',3,'36','완도 정도리 구계등'),
        ('1113802900000','11',290,'38','양산 통도사 대웅전 및 금강계단'),
        ('1353800850000','15',85,'38','함양 심진동 용추폭포')]:
        yield dict(ccbaCpno=key,ccbaKdcd=kind,ccbaCtcd=region,ccbaMnm1=name,
                   ccbaAsno=f'{no:06d}0000000')


# Rotate three candidate fields for two regular slots. The third stays in the fallback pool.
ROTATION=[
    ('technology','food','industry'),('sports','nature','technology'),
    ('food','sports','industry'),('sports','technology','history'),
    ('food','industry','technology'),('sports','food','nature'),
    ('industry','technology','sports'),('history','industry','food')]
LAND={'history','nature'}

def line_up(slot):
    days=(date.fromisoformat(slot[:10])-date(2027,1,16)).days
    row=ROTATION[days%len(ROTATION)]
    shift=days//len(ROTATION)%3
    return row[shift:]+row[:shift]

def priority(slot,booked):
    if is_tribute(slot):
        if not any(v=='tribute' and k[:10]==slot[:10] for k,v in booked.items()):yield 'tribute'
        return
    row=line_up(slot)
    used={v for k,v in booked.items() if k[:10]==slot[:10]}
    first=row[CLOCKS.index(slot[11:16])]
    for name in dict.fromkeys((first,*(s for s in SECTIONS if s not in row and s not in LAND),*row,*SECTIONS)):
        if name in used or (name in LAND and used&LAND):continue
        yield name

def seeds(category,when,topics):
    for row in SEEDS.values():
        if row['category']==category and fingerprint(row['topic']) not in topics:yield row

def profiles(category,when,topics,profile=None):
    from . import feeds,markets
    if category=='tribute':
        from .tribute import candidates as tributes
        yield from tributes(when,topics)
        return
    yield from editorial.rank(seeds(category,when,topics),profile)
    days=(when-date(2027,1,16)).days
    primary=feeds.candidates(category,when,topics,cards=editorial.rank(feeds.CLIPS,profile))
    if category=='sports':
        events=feeds.events(when,topics)
        streams=[events,primary] if days>9 and days%3==0 else [primary,events]
    else:
        # Rotate products and the preferred field for trade. Keep the first
        # serviceable alternate accessible even after failed image searches.
        exports=markets.options(category,when,topics,rank=lambda rows: editorial.rank(rows,profile))
        countries=markets.regions(category,when,topics)
        prefer=days>=4 and ('food','technology','industry')[days%3]==category
        streams=[exports,primary,countries] if prefer else [primary,exports,countries]
    while streams:
        for it in streams[:]:
            row=next(it,None)
            if row is None:streams.remove(it)
            else:yield row

def history_candidates(category,when,topics):
    for row in starters():
        if ('nature' if row['ccbaKdcd']=='15' else 'history')==category:yield row
    for row in candidates(when):
        if ('nature' if row['ccbaKdcd'] in ('15','16') else 'history')==category:yield row

def produce(i,task,topics,titles,lenses,seen,booked,profile=None,*,drafts=None):
    folder=WORK/str(i)
    if folder.exists():raise RuntimeError('Dirty working directory')
    pending=WORK/f'review-{i}'
    slot=task['slot']
    when=date.fromisoformat(slot[:10])
    rejections=Counter()
    for category in editorial.categories(list(priority(slot,booked)),profile):
        land=category in LAND
        options=history_candidates(category,when,topics) if land else profiles(category,when,topics,profile)
        tested=0
        for row in options:
            name=row['ccbaMnm1'] if land else row['topic']
            topic=fingerprint(name)
            if topic in topics or topic in seen:continue
            if tested>=(56 if land else 7):break
            seen.add(topic)
            tested+=1
            try:
                if land:
                    info=record(row)
                    if info['key'] in FEATURES:
                        ep,pref=feature(info)
                        lens=fingerprint('story'+info['key'])
                    else:
                        ep,pref=auto(info),[]
                        lens=fingerprint(ep['sources'][0]['terms'][3])
                        if lens in lenses:raise Skip('recent angle')
                    ep['angle']=lens
                    ep['section']=category
                    assets=photos(info,pref,ep['sources'][0]['terms'][3:])
                else:
                    if fingerprint(row['title']) in titles:raise Skip('existing title')
                    if fingerprint(row.get('angle',row['topic'])) in lenses:raise Skip('recent angle')
                    ep,assets=prepare(row)
                title=fingerprint(ep['title'])
                if title in titles:raise Skip('existing title')
                if profile:
                    try:
                        candidate,receipt=editorial.decide(ep,profile,blocked=lambda t:fingerprint(t) in titles)
                        validate_episode(candidate)
                    except (ImportError,KeyError,TypeError,ValueError,IndexError,OSError):
                        print('Optional copy comparison unavailable. Keeping reviewed script.',flush=True)
                    else:
                        ep=dict(candidate,editorial=receipt)
                        title=fingerprint(ep['title'])
                if title in titles:raise Skip('existing title')
                print('Producing',category,ep['topic'],flush=True)
                if drafts is not None:
                    drafts.append(draft(i,task,ep,assets,category))
                else:
                    deliver(folder,pending,ep,assets,task,category)
                topics.add(topic);titles.add(title);lenses.add(ep['angle'])
                booked[slot]=category
                print('Accepted',category,slot,flush=True)
                return
            except Skip as exc:
                print('Candidate held',category,name,str(exc)[:80],flush=True)
                rejections[str(exc)]+=1
                if pending.is_dir():shutil.rmtree(pending)
                if rejections['quality']>=3 or rejections['rate limit']:break
            except ValueError as exc:
                if not any(str(exc).startswith(msg) for msg in ('Description exceeds','Review duration','invalid phrase audio','TTS missing')):raise
                rejections['quality']+=1
                if pending.is_dir():shutil.rmtree(pending)
                if rejections['quality']>=3:break
        if rejections['quality']>=3 or rejections['rate limit']:break
    print('Screened out',dict(rejections),flush=True)
    raise Skip('No qualified film. Do not publish.')

def draft(i,task,ep,assets,category):
    """Freeze the winning script and its source-checked media before recording."""
    validate_episode(ep)
    if len({a['sha1'] for a in assets}) < 7 or any(
            x.get('status')!='matched' or not x.get('terms') for x in ep['sources']):
        raise Skip('Unverified draft')
    return dict(index=i,task=task,episode=ep,assets=assets,category=category)


def deliver(folder,pending,ep,assets,task,category):
    make(pending,ep,assets,task['variant'])
    item,_,_=validate(pending)
    if item['category']!=category:raise Skip('wrong section')
    if ep.get('editorial'):
        write(pending/'editorial.json',ep['editorial'])
    pending.rename(folder)


def finish():
    tasks=read(WORK/'plan.json')['tasks']
    passed=0
    for row in read(WORK/'drafts.json'):
        i=row['index']
        ep=row['episode']
        if tasks[i]!=row['task']:raise RuntimeError('Plan changed after narration')
        for key in ('graphics','labels','bars'):
            if key in ep:
                ep[key]={int(k):v for k,v in ep[key].items()}
        try:
            deliver(WORK/str(i),WORK/f'review-{i}',ep,row['assets'],tasks[i],row['category'])
            passed+=1
        except (Skip,ValueError):
            (WORK/f'held-{i}').write_text('held',encoding='utf8')
            print('::warning::Narrated film failed review. No substitute or second recording.')
    if not passed:raise Skip('No qualified film. Do not publish.')


def main(*,prepare_only=False):
    drafts=[] if prepare_only else None
    plan=read(WORK/'plan.json')
    topics=set(plan['topics']);titles=set(plan['titles'])
    lenses=set(plan.get('angles',[]));seen=set()
    booked=dict(plan.get('booked',{}))
    profile=None
    if 'insights' in plan:
        try:
            analysis=editorial.analyze(plan['insights'])
            # Private, ephemeral report. It is not included in Actions artifacts.
            write(WORK/'editorial-report.json',analysis)
            profile=analysis
        except (ImportError,KeyError,TypeError,ValueError,IndexError,OverflowError,OSError):
            print('Optional editorial analysis unavailable. Keeping original order.',flush=True)
    from . import rail
    # Avoid an ordinary source card or its tribute variant using this
    # subject elsewhere in the batch, including after a rejected render.
    topics.update(fingerprint(t) for t in (rail.TOPIC,rail.TRIBUTE))
    passed=0
    for i,task in enumerate(plan['tasks']):
        print('Making',task['slot'],flush=True)
        try:
            if task.get('rail'):
                slot=task['slot']
                if is_tribute(slot) or fingerprint(rail.TITLE) in titles or any(
                        d[:10]==slot[:10] and cat=='industry' for d,cat in booked.items()):
                    raise Skip('Requested slot unavailable')
                if prepare_only:
                    ep,photos=rail.selected(plan)
                    drafts.append(draft(i,task,ep,photos,'industry'))
                    item=ep
                else:
                    item=rail.delivery(WORK/str(i),plan)
                booked[slot]='industry'
                titles.add(fingerprint(rail.TITLE))
                lenses.add(item['angle'])
            else:
                produce(i,task,topics,titles,lenses,seen,booked,profile,drafts=drafts)
            passed+=1
        except Skip:
            (WORK/f'held-{i}').write_text('held',encoding='utf8')
    if not passed:raise Skip('No qualified film. Do not publish.')

    if prepare_only:write(WORK/'drafts.json',drafts)


if __name__=='__main__':
    import sys
    if sys.argv[1:]==['prepare']:main(prepare_only=True)
    elif sys.argv[1:]==['finish']:finish()
    elif not sys.argv[1:]:main()
    else:raise SystemExit('Unexpected batch command')
