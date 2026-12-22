"""Wikimedia Commons metadata search, rights checks and immutable file selection."""
import re, time, unicodedata, html
from urllib.parse import unquote,urlparse
import requests
from bs4 import BeautifulSoup
from .base import CACHE, UA, fetch, require, read, write, now

API="https://commons.wikimedia.org/w/api.php"
_last=0.0
def call(**args):
    global _last
    params=dict(action="query",prop="imageinfo",iiprop="url|size|mime|extmetadata|sha1",
                format="json",formatversion=2,maxlag=5,**args)
    for i in range(4):
        time.sleep(max(0,1.25-(time.monotonic()-_last)))
        _last=time.monotonic()
        r=requests.get(API,params=params,headers={'User-Agent':UA},timeout=(12,40))
        if r.status_code not in (429,503,502):
            r.raise_for_status()
            data=r.json()
            if 'error' not in data:
                return data.get("query",{}).get("pages",[])
        time.sleep(max(float(r.headers.get("Retry-After",0)),3*(i+1)))
    raise RuntimeError("Commons busy. No automatic unverified fallback.")
def key(name):
    return unicodedata.normalize("NFC",name.removeprefix("File:").replace("_"," ").strip()).casefold()
def metadata(names):
    result={}
    for k in range(0,len(names),18):
        group=names[k:k+18]
        for row in call(titles='|'.join("File:"+x.removeprefix("File:") for x in group),redirects=1):
            result[key(row['title'])]=row
    return [result.get(key(x),{}) for x in names]
def clean(v):
    return ' '.join(BeautifulSoup(v,"html.parser").get_text(' ',strip=True).split()) if '<' in v else html.unescape(v).strip()
def approved(row,reviewed=False):
    info=row['imageinfo'][0]
    meta=info['extmetadata']
    def val(k):
        return clean(meta.get(k,{}).get('value',''))
    lic,by=val("LicenseShortName"),val("Artist")
    terms=val("LicenseUrl").replace("http://","https://")
    title=row['title'][5:]
    cat=val('Categories')
    require(not val('Restrictions') and not re.search(r'AI-generated|PD-algorithm|disputed copyright|copyright violations|deletion requests|non-free files|unreviewed|personality rights',cat,re.I), "rights restriction")
    require(info['mime'] in ('image/jpeg','image/png','video/webm','video/ogg') and
            max(info["width"],info["height"])>=1280 and min(info["width"],info["height"])>=850 and
            info["width"]*info["height"]<82_000_000 and info["size"]<=300_000_000, "size/format")
    require(not info.get("duration") or info["duration"]>=3,"clip too short")
    if lic=="KOGL Type 1":
        require('kogl.or.kr/info/licenseType1.do' in terms,'KOGL provenance')
    elif lic in ('CC0','CC0 1.0'):
        require("creativecommons.org/publicdomain/zero/" in terms,'CC0 link')
        terms="https://creativecommons.org/publicdomain/zero/1.0/"
    elif lic=="Public domain":
        require(reviewed and val("Copyrighted")=="False", "PD requires reviewed provenance")
        terms="https://commons.wikimedia.org/wiki/Help:Public_domain"
    else:
        match=re.fullmatch(r"CC BY (2\.0|2\.5|3\.0|4\.0)",lic)
        require(match and terms.startswith("https://creativecommons.org/licenses/by/"+match[1]),"licence")
    require(by and len(by)<=180 and not re.search("unknown|anonymous|미상",by,re.I),"byline")
    if not reviewed:
        require(not re.search("youtube|youtu.be",val("Credit")+cat,re.I),"video origin")
    raw=info['url'].split('?')[0]
    require(raw.startswith("https://upload.wikimedia.org/wikipedia/commons/"),"file host")
    credit=meta.get("Credit",{}).get("value","")
    href=BeautifulSoup(credit,"html.parser").find("a",href=re.compile("^https?://"))
    return dict(id=row["pageid"],title=title,by=by,license=lic,license_url=terms,
                attribution=val("Attribution") or by, page="https://commons.wikimedia.org/?curid="+str(row['pageid']),
                source=href["href"] if href else info['descriptionurl'], original=raw,
                width=info['width'],height=info['height'],duration=info.get("duration",0),sha1=info["sha1"],
                edits="세로 크롭, 색 보정, 카메라 이동, 그래픽·자막 합성. 영상은 발췌하고 원음 제거.",
                attribution_required=lic not in ("CC0","CC0 1.0","Public domain"), checked=now())
def discover(query,video=False):
    terms=set(re.findall(r"[\w가-힣]{3,}",key(query)))-{'the','and','korea','south','korean'}
    matches=[]
    pages=call(generator='search',gsrsearch=query+' filetype:'+('video' if video else 'bitmap'),gsrnamespace=6,gsrlimit=16)
    for row in pages:
        try:
            m=approved(row)
        except (KeyError,IndexError,ValueError):
            continue
        desc=row["imageinfo"][0]['extmetadata'].get("ImageDescription",{}).get("value","")
        found=sum(t in key(m['title']+" "+clean(desc)) for t in terms)
        if terms and found/len(terms)>=.6:
            matches.append((found,m))
    return [m for _,m in sorted(matches,key=lambda p:-p[0])]
def local(m):
    suffix=urlparse(m['original']).path.split('.')[-1]
    return fetch(m['original'],CACHE/f"{m['id']}.{suffix}",m['sha1'],"sha1")
def verify_media(assets):
    require(len({x['sha1'] for x in assets})==len(assets),"duplicate media")
    pages=metadata([m['title'] for m in assets])
    for m,row in zip(assets,pages):
        fresh=approved(row,True)
        for k in ['sha1','id','by','license','license_url','attribution','original']:
            require(m[k]==fresh[k],f"Commons changed {m['title']} / {k}")
        m["checked"]=fresh["checked"]
        local(m)
    return assets
