"""Small shared utilities. No credentials, cloud inference or user-supplied paths in CI."""
import os, json, hashlib, time, subprocess, re, unicodedata
from pathlib import Path
from datetime import datetime, timezone
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.environ.get("DISCO_CACHE", ".discovery-cache")).resolve()
CACHE.mkdir(exist_ok=True, parents=True)
UA = "KoreaShortsEditorial/3.0 (https://github.com/kimchiman44/korea-shorts)"
FPS, W, H, SR = 30, 1080, 1920, 48000
MODEL = "https://huggingface.co/supertone-oss-archive/supertonic-3"
REV = "aafc6e32416a594460b32413efc49d7fe4ce6d46"
FONT = "https://raw.githubusercontent.com/orioncactus/pretendard/v1.3.9/packages/pretendard/dist/public/static/Pretendard-"
def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")
def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))
def write(path, data):
    Path(path).write_text(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
def catalog():
    return {ep['id']:ep for f in sorted((ROOT/'catalog').glob('*.json')) for ep in read(f)}
def require(ok, why):
    if not ok:
        raise ValueError(why)
def run(*cmd):
    return subprocess.run([str(v) for v in cmd],check=True,stdout=subprocess.PIPE).stdout
def digest(p, method="sha256"):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,method).hexdigest()
def fetch(url, path, expected, algo="sha256", limit=300_000_000):
    require(url.startswith("https://") and expected, "Unverified download")
    path.parent.mkdir(exist_ok=True,parents=True)
    if path.exists() and digest(path,algo)==expected:
        return path
    tmp=path.with_suffix(path.suffix+".part")
    commons=url.startswith("https://upload.wikimedia.org/")
    if commons:time.sleep(5)
    for k in range(5):
        try:
            with requests.get(url,stream=True,headers={"User-Agent":UA},timeout=(12,90)) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for buf in r.iter_content(256*1024):
                        f.write(buf)
                        require(f.tell()<=limit,"Large download blocked")
            require(digest(tmp,algo)==expected,f"Changed bytes for {path.name}")
            tmp.replace(path)
            return path
        except (requests.RequestException,ValueError) as err:
            if k==4: raise
            response=getattr(err,"response",None)
            pause=4*(k+1)
            if response is not None and response.status_code in (429,503):
                hint=response.headers.get('Retry-After','')
                if hint and not hint.isdecimal():raise
                pause=max(60*(k+1),int(hint or "0"))
            print(f"Retry {path.name} in {pause}s",flush=True)
            time.sleep(pause)
def install_fonts():
    for f,sha in read(ROOT/"assets.json").items():
        if f.endswith(".otf"):
            fetch(FONT+f,CACHE/f,sha)

def install(voice="F1"):
    install_fonts()
    for f,sha in read(ROOT/"assets.json").items():
        if f.startswith("voice_styles/") and f!=f"voice_styles/{voice}.json":
            continue
        if not f.endswith(".otf"):
            fetch(f"{MODEL}/resolve/{REV}/{f}",CACHE/"model"/f,sha)
def normalize(text):
    return re.sub(r"[\s,.\u00ad\u200b]+","",unicodedata.normalize('NFKC',text)).casefold()
def verify(source):
    url=source["url"]
    require(url.startswith("https://") and source["terms"] and all(source["terms"]) and source['claim'], "Incomplete evidence")
    report={**source,"checked":now()}
    try:
        r=requests.get(url,headers={"User-Agent":UA},timeout=(8,20))
        r.raise_for_status()
        try: text=r.content.decode('utf-8')
        except UnicodeDecodeError: text=r.content.decode("cp949",errors="replace")
        content=BeautifulSoup(text,"html.parser").get_text(" ",strip=True)
        index=normalize(content)
        missing=[t for t in source["terms"] if normalize(t) not in index]
        report.update(missing=missing, status="mismatch" if missing else "matched",
                      body_sha256=hashlib.sha256(content.encode()).hexdigest())
    except requests.RequestException as ex:
        report.update(status="unavailable", reason=str(ex)[:260])
    return report
def validate(ep):
    require(re.fullmatch(r"\d\d_[a-z0-9_-]+",ep['id']),"Bad topic ID")
    require(len(ep["beats"])>=10 and len(ep["cover"])==2 and ep['sources'] and ep['tags'] and 1<=len(ep['title'])<=95,ep['id'])
    for cap,said,query,highlight,idx in ep['beats']:
        require(cap and said and query and highlight in cap and 0<=idx<len(ep["sources"]),f"{ep['id']} {cap} {highlight}")
        require(not re.search(r"[0-9A-Za-z]",said),f"Write out pronunciation: {said}")
    return ep
