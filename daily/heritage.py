"""National Heritage Service. Match record, licensing code, image and rights by immutable ID."""
from pathlib import Path
import hashlib, io, re, time
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
import requests
from PIL import Image, ImageOps
from studio.base import CACHE, UA, now, require, normalize

BASE = 'https://www.khs.go.kr/cha/Search'
LICENCE = 'https://www.kogl.or.kr/info/licenseType1.do'
_LAST = 0
LISTS = {}
PUBLIC = requests.Session()

class Skip(ValueError):
    """Candidate is not adequate for unattended delivery."""

def get(url, maximum):
    global _LAST
    for attempt in range(3):
        time.sleep(max(0, _LAST + .55 - time.monotonic()))
        _LAST = time.monotonic()
        try:
            with PUBLIC.get(url, headers={'User-Agent':UA}, timeout=(8,20),
                              allow_redirects=False, stream=True) as r:
                if r.status_code == 429:
                    raise RuntimeError('Source rate limit. Stop production.')
                if r.status_code in (403,404,410):
                    raise Skip('unavailable')
                r.raise_for_status()
                buf=bytearray()
                for block in r.iter_content(65536):
                    buf.extend(block)
                    if len(buf)>maximum:
                        raise Skip('large file')
                if not buf: raise Skip('empty response')
                return bytes(buf)
        except requests.RequestException:
            if attempt==2: raise Skip('source timeout') from None
            time.sleep(2**attempt)

def xml(method,params):
    url=BASE+method+'.do?'+urlencode(params)
    raw=get(url,6_000_000)
    if b'<!DOCTYPE' in raw.upper():raise Skip('not xml')
    try:return ET.fromstring(raw),url
    except ET.ParseError:raise Skip('bad xml') from None

def items(kind,page=1):
    if (kind,page) not in LISTS:
        t,_=xml('KindOpenapiList',dict(ccbaKdcd=kind,pageUnit=100,pageIndex=page))
        LISTS[kind,page]=[dict((s.tag,(s.text or '').strip()) for s in row)
                          for row in t.findall('item') if row.findtext('ccbaCncl')=='N']
    return LISTS[kind,page]

def record(row):
    key=row['ccbaCpno']
    if not re.fullmatch(r'\d{13}',key): raise Skip('bad key')
    params={k:row[k] for k in ('ccbaKdcd','ccbaAsno','ccbaCtcd')}
    root,url=xml('KindOpenapiDt',params)
    if root.findtext('ccbaCpno')!=key or root.findtext('item/ccbaCncl')!='N':raise Skip('retired')
    info={s.tag:(s.text or '').strip() for s in root.find('item')}
    if info['ccbaMnm1']!=row['ccbaMnm1']:raise Skip('record mismatch')
    info.update(key=key,params=params,url=url,
                page='https://www.heritage.go.kr/heri/cul/culSelectDetail.do?'+urlencode(params))
    return info

def evidence(info,terms,claim):
    corpus=normalize(' '.join(v for k,v in info.items() if k in
        ('ccbaMnm1','content','ccbaAsdt','ccmaName','ccceName','ccbaQuan','scodeName','mcodeName')))
    if not terms or not all(t and normalize(t) in corpus for t in terms):
        raise Skip('evidence changed')
    return dict(name='국가유산청 · '+info['ccbaMnm1'],url=info['page'],api=info['url'],
                claim=claim,terms=terms,checked=now(),status='matched',missing=[])

def photos(info, preferred=(),keywords=()):
    from .matching import rank
    tree,api=xml('ImageOpenapi',info['params'])
    key=info['key']
    if (tree.findtext('ccbaCpno',key)!=key or tree.findtext('ccbaMnm1','').strip()!=info['ccbaMnm1']
        or any(tree.findtext(k)!=v for k,v in info['params'].items())):raise Skip('image record mismatch')
    fields=[tree.findall('.//'+s) for s in ('imageUrl','imageNuri','ccimDesc')]
    if not fields[0] or len(set(map(len,fields)))!=1:raise Skip('unpaired media')
    rows={}
    for pos,(u,license_code,desc) in enumerate(zip(*fields)):
        link=(u.text or '').strip().replace('http://','https://',1)
        label=' '.join((desc.text or '').split())
        if license_code.text not in ('A','A/F'):continue
        if not re.fullmatch(r'https://www\.khs\.go\.kr/unisearch/images/[a-zA-Z0-9_/-]+\.jpg',link,re.I):continue
        if not label or re.search('[<>]|무단|저작권|소장자|제공자|복원상상|상상도|복원도|조감도|관리사무실|안내판|매표소|주차장',label):continue
        rows[pos]=(link,label,license_code.text)
    if len(rows)<7:raise Skip('insufficient licensed photos')
    if not preferred and len(rows)<10 and not any('촬영' in v[1] for v in rows.values()):
        raise Skip('sparse gallery')
    order=list(preferred)+[i for i in rank(rows,info,keywords) if i not in preferred]
    assets=[]; hashes=[]
    for n,idx in enumerate(order[:24]):
        if n>=9 and not preferred and len(assets)<2:break
        if idx not in rows:continue
        link,label,code=rows[idx]
        uid='k'+key+'_'+str(idx)
        p=CACHE/(uid+'.'+link.rsplit('.',1)[1])
        try:
            # This cache is local to a single fresh CI runner.
            data=p.read_bytes() if p.exists() else get(link,25_000_000)
            with Image.open(io.BytesIO(data)) as img:
                w,h=img.size
                if img.format!='JPEG' or min(w,h)<850 or max(w,h)<1280 or w*h>48_000_000:continue
                img.draft('RGB',(360,360))
                gray=ImageOps.grayscale(ImageOps.exif_transpose(img)).resize((9,8))
                vals=list(gray.getdata())
                if max(vals)-min(vals)<45:continue
                dh=sum((vals[j]>vals[j+1])<<j for j in range(72) if j%9<8)
                if any((dh^prev).bit_count()<7 for prev in hashes):continue
        except (Skip,OSError,Image.DecompressionBombError):continue
        hashes.append(dh)
        if not p.exists():p.write_bytes(data)
        assets.append(dict(id=uid,title=label,by='국가유산청',attribution='국가유산청',
           page=link,source=api,original=link,record=info['page'],license='KOGL Type 1',
           license_url=LICENCE,code=code,attribution_required=True,
           edits='세로 크롭, 팬과 줌, 색 보정, 자막 및 그래픽',role=info['ccbaMnm1'],
           checked=now(),sha1=hashlib.sha1(data).hexdigest(),sha256=hashlib.sha256(data).hexdigest(),
           width=w,height=h,duration=0,position=idx))
        if len(assets)>=max(10,len(preferred)):break
    if len(assets)<7:raise Skip('insufficient distinct full resolution photos')
    return assets
