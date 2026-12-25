"""Korea technology, industry, sports and food features. Fetch original credits every time."""
import hashlib,re,requests
from pathlib import Path
from studio import commons
from studio.base import read,verify,validate,CACHE,digest
from .heritage import Skip
from .channel import fingerprint
from .scripts import episode

DATA=Path(__file__).parent
SEEDS=read(DATA/'features.json')
LABELS={'tribute':'대한민국을 만든 사람들','technology':'한국기술','industry':'한국산업','food':'한국음식','sports':'한국스포츠'}
STYLES={'tribute':'history','technology':'industry','industry':'industry','food':'culture','sports':'sports'}

def build_story(data,facts):
    category=data['category']
    key='8'+str(int(fingerprint(data['topic']),16)%10**12).zfill(12)
    facts=[dict(x) for x in facts]
    if data['topic'] not in data['title']:
        facts[0]['name']=data['topic']+' · '+facts[0]['name']
    ep=episode(dict(key=key,ccbaMnm1=data['topic'],ccmaName=LABELS[category]),
              data['title'],data['cover'],data['script'],facts[0],
              {int(i):v for i,v in data.get('graph',{}).items()},STYLES[category])
    ep.update(measure=data.get('measure',data['topic']),sources=facts,category=category,tags=[data['topic'],LABELS[category],data['tag']],
              credit_label=data['label'],labels={int(i):v for i,v in data.get('labels',{}).items()},
              bars=data.get('bars',{}),photo_order=data.get('order') if data.get('pins') else None,angle=fingerprint(data.get('angle',data['topic'])))
    for i,ix in data.get('sourceAt',{}).items():ep['beats'][int(i)][4]=ix
    validate(ep)
    return ep

def check_sources(data):
    if data.get('kind') in ('sport','wdi','imports'):
        facts=data['facts']
        if not facts or any(f['status']!='matched' or not f['terms'] for f in facts):raise Skip('structured evidence')
        return facts
    facts=[]
    for src in data['sources']:
        report=verify(src)
        if report['status']!='matched':raise Skip('fact source '+report['status'])
        facts.append(report)
    return facts

def pinned(pins):
    if not 7<=len(pins)<=15:raise Skip('photo count')
    rows=commons.call(pageids='|'.join(map(str,pins)))
    results={}
    for row in rows:
        try:m=commons.approved(row)
        except (KeyError,ValueError,IndexError):continue
        if m['sha1']==pins.get(str(m['id'])):results[str(m['id'])]=m
    if set(results)!=set(pins):raise Skip('changed image or rights')
    return [results[k] for k in pins]

def originals(rows,topic,directed=False):
    from PIL import Image
    saved=[];seen=set();thumbs=[]
    for m in rows:
        if m['sha1'] in seen:continue
        if m['duration'] or m['width']*m['height']>64_000_000:continue
        if not re.search(r'\.(?:jpe?g|png)$',m['original'],re.I):continue
        if any(x in m['title']+m['attribution'] for x in '<>'):continue
        if not directed and len((m['title']+m['attribution']).encode())>228:continue
        try:
            file=commons.local(m)
            with Image.open(file) as img:
                if sorted(img.size)!=sorted([m['width'],m['height']]):continue
                img.verify()
            with Image.open(file) as im:
                import numpy as np
                im.draft('RGB',(144,144))
                sample=np.array(im.convert('RGB').resize((28,28)),dtype=np.float32)
                if not directed and any(np.mean(np.abs(sample-old))<6 for old in thumbs):continue
                thumbs.append(sample)
        except (OSError,ValueError,requests.RequestException) as e:
            if getattr(getattr(e,'response',None),'status_code',None)==429:raise Skip('rate limit')
            continue
        saved.append(dict(m,role=topic,provider='commons',sha256=digest(file)))
        seen.add(m['sha1'])
        if len(saved)>=11:break
    if len(saved)<7:raise Skip('insufficient verified images')
    return saved

def prepare(data):
    try:
        ep=build_story(data,check_sources(data))
        rows=pinned(data['pins']) if data.get('pins') else discover(data)
        assets=originals(rows,ep['topic'],bool(data.get('pins')))
        if ep['photo_order'] and set(ep['photo_order'])!={m['id'] for m in assets}:
            raise Skip('shot missing')
        return ep,assets
    except (requests.RequestException,RuntimeError,KeyError,ValueError,IndexError) as e:
        if isinstance(e,Skip):raise
        raise Skip('source or media unavailable') from None

def discover(data):
    pool={}
    for query,include in data['queries']:
        result=commons.call(generator='search',gsrnamespace=6,gsrlimit=40,
            iiextmetadatafilter='Artist|LicenseShortName|LicenseUrl|Restrictions|Attribution|Categories|Credit|Copyrighted',
            gsrsearch=query+' incategory:"CC-BY-2.0|CC-BY-4.0|CC-BY-3.0|CC-Zero|KOGL Type 1" filetype:bitmap')
        for row in result:
            try:m=commons.approved(row)
            except (KeyError,ValueError,IndexError):continue
            if not re.search(include,m['title'],re.I) or re.search(
                r'\bmap\b|poster|diagram|logo|CGI|render|stamp|replica|screenshot|portrait|museum|alley|파전골목|exhibition|storefront|shopfront|mural|shop exterior|restaurant exterior|exhibit|signage|mini car|leaflet|COVID|document|formulaire|notice|brochure|photocopy|event poster|signboard|infographic|chart|monument|GPS navigation|file:?book|affûteur|patins de short|ceremony|memorial|illustration|doll|figurine|advertisement|comic|North Korea|Pyongyang|Medal ceremony|podium|autograph|signed|mascot|cosplay|(?:^| )toy |공연 포스터',m['title'],re.I):
                continue
            if m['duration'] or m['sha1'] in pool:continue
            pool[m['sha1']]=m
        if len(pool)>=14:break
    if len(pool)<7:raise Skip('no related gallery')
    # Spread near-identical series titles across the shortlist.
    seen=set()
    def rank(m):
        stem=re.sub(r'[\W\d_]+','',m['title'].lower())[:28]
        score=(stem in seen,-min(m['width'],m['height']))
        seen.add(stem)
        return score
    return sorted(pool.values(),key=rank)[:16]
