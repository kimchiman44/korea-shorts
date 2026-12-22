import sys,json,re,html,math,array,wave,subprocess,urllib.request,urllib.parse,time
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont,ImageOps
from supertonic import TTS

ep=next(e for e in json.loads(Path("episodes_v2.json").read_text(encoding="utf-8")) if e[0]==sys.argv[1])
slug,title,source,refs,beats=ep
OUT=Path("output");OUT.mkdir(exist_ok=True)
WORK=Path("work");WORK.mkdir(exist_ok=True)
W,H,FPS=720,1280,30
FONT="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
REG="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
UA="KoreaShortsEditorial/1.0 (https://github.com/kimchiman44/korea-shorts)"
def run(args): subprocess.run(args,check=True)
def get(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":UA}),timeout=35) as r: return r.read()
        except Exception:
            if attempt==2: raise
            time.sleep(2*(attempt+1))
def plain(s): return html.unescape(re.sub(r"<[^>]+>","",s or "")).strip()
def font(n,b=True): return ImageFont.truetype(FONT if b else REG,n,index=1)
def fit(d,s,n,maxw=640,b=True):
    while n>18 and d.textlength(s,font=font(n,b))>maxw:n-=2
    return n
def text(d,xy,s,n,fill="white",stroke=0,b=True,maxw=640,anchor="mm"):
    d.text(xy,s,font=font(fit(d,s,n,maxw,b),b),fill=fill,anchor=anchor,stroke_width=stroke,stroke_fill="#07121C")
def wrap(d,s,n,maxw):
    lines=[];cur=""
    for word in s.split():
        t=(cur+" "+word).strip()
        if cur and d.textlength(t,font=font(n))>maxw: lines.append(cur);cur=word
        else:cur=t
    if cur:lines.append(cur)
    return lines
used=set(); credits=[]; manifest=[]
def photo(query,i):
    params={"action":"query","generator":"search","gsrsearch":query+" filetype:bitmap","gsrnamespace":6,"gsrlimit":12,"prop":"imageinfo","iiprop":"url|size|mime|extmetadata","iiurlwidth":1600,"format":"json","formatversion":2}
    try:
        data=json.loads(get("https://commons.wikimedia.org/w/api.php?"+urllib.parse.urlencode(params)))
        pages=sorted(data.get("query",{}).get("pages",[]),key=lambda p:p.get("index",999))
        for p in pages:
            if p["title"] in used:continue
            inf=p.get("imageinfo",[{}])[0]; meta=inf.get("extmetadata",{})
            val=lambda k:plain(meta.get(k,{}).get("value",""))
            lic=val("LicenseShortName")
            # Use only licenses that permit commercial reuse and modification.
            if not (re.fullmatch(r"CC BY(?:-SA)? (?:2\.0|2\.5|3\.0|4\.0)(?: [A-Za-z]+)?",lic) or lic in ("CC0","CC0 1.0","Public domain")):continue
            if min(inf.get("width",0),inf.get("height",0))<480 or inf.get("mime") not in ("image/jpeg","image/png"):continue
            if not inf.get("thumburl") and not inf.get("url"):continue
            artist=val("Artist")
            if not artist and lic not in ("CC0","CC0 1.0","Public domain"):continue
            try:
                raw=WORK/f"raw{i}";raw.write_bytes(get(inf.get("thumburl") or inf["url"]))
                with Image.open(raw) as im:
                    # Keep image visible rather than cropping landscape photos to a narrow strip.
                    im=im.convert("RGB")
                    bg=ImageOps.fit(im,(1080,1920),method=Image.Resampling.LANCZOS)
                    from PIL import ImageFilter,ImageEnhance
                    bg=ImageEnhance.Brightness(bg.filter(ImageFilter.GaussianBlur(25))).enhance(.65)
                    main=ImageOps.contain(im,(1080,1450),method=Image.Resampling.LANCZOS)
                    bg.paste(main,((1080-main.width)//2,(1920-main.height)//2))
                    out=WORK/f"base{i}.jpg";bg.save(out,quality=92)
                used.add(p["title"])
                url=inf.get("descriptionurl") or ("https://commons.wikimedia.org/wiki/"+urllib.parse.quote(p["title"].replace(" ","_")))
                credit={"scene":i+1,"query":query,"title":p["title"],"author":artist or "Public domain","license":lic,"license_url":val("LicenseUrl"),"url":url,"adaptation":"Cropped, blurred background, animated; adapted photo retains original CC BY-SA license where applicable."}
                credits.append(credit)
                return out,("자료 사진 · "+(artist or lic))[:70],True
            except Exception as ex:print("Image skipped",p["title"],str(ex)[:120])
    except Exception as ex:print("Search skipped",query,str(ex)[:120])
    # Never substitute an unrelated photo silently.
    out=WORK/f"base{i}.jpg"
    im=Image.new("RGB",(1080,1920));d=ImageDraw.Draw(im)
    colors=[(12,36,62),(65,24,42),(12,57,58),(48,35,67)]
    c=colors[i%4]
    for y in range(1920):
        f=y/1920;d.line((0,y,1080,y),fill=tuple(int(v*(.7+.4*f)) for v in c))
    for k in range(8):
        r=160+k*110;d.ellipse((540-r,790-r,540+r,790+r),outline=(75,105,130),width=2)
    d.rectangle((120,790,960,798),fill="#E9BF60");im.save(out,quality=94)
    credits.append({"scene":i+1,"query":query,"type":"original graphic (no verified reusable photograph obtained)"})
    return out,"자체 제작 그래픽",False

tts=TTS(model_dir="assets",auto_download=False);style=tts.get_voice_style("F1")
segments=[];total=0
for i,(query,hero,spoken) in enumerate(beats):
    base,credit,is_photo=photo(query,i)
    wav=WORK/f"{i}.wav"
    # Spell numerals and initials naturally where already supplied in the script.
    a,_=tts.synthesize(spoken,voice_style=style,lang="ko",total_steps=8,speed=1.10)
    tts.save_audio(a,str(wav))
    with wave.open(str(wav)) as f: sec=f.getnframes()/f.getframerate()
    frames=math.ceil((sec+.16)*FPS);dur=frames/FPS
    ov=Image.new("RGBA",(W,H));d=ImageDraw.Draw(ov)
    for y in range(H):
        alpha=int(180*max(0,1-y/270)+232*max(0,(y-600)/680))
        d.line((0,y,W,y),fill=(5,12,20,min(alpha,240)))
    d.rounded_rectangle((35,58,215,105),radius=12,fill="#C9172B")
    text(d,(125,81),"한국의 발견",23)
    text(d,(665,81),slug[:2]+" / "+f"{i+1:02d}",23,"#D3E1EC",anchor="rm")
    d.rounded_rectangle((27,205,693,325),radius=18,fill=(7,17,28,190))
    text(d,(360,265),hero,78,"#FFE064",2,maxw=630)
    lines=wrap(d,spoken,42,592)
    if len(lines)>5:lines=wrap(d,spoken,35,592);n=35
    else:n=42
    dy=n+14; height=len(lines)*dy+44;top=970-height
    d.rounded_rectangle((35,top,685,970),radius=16,fill=(8,15,24,235))
    for j,line in enumerate(lines):text(d,(360,top+24+dy*(j+.5)),line,n,"#FFFFFF",1,maxw=600)
    text(d,(360,1034),credit,19,"#DFE5EB",b=False)
    text(d,(360,1073),"자료: "+source,21,"#DFE5EB",b=False)
    d.rectangle((45,1122,675,1128),fill="#68727B")
    d.rectangle((45,1122,45+int(630*(i+1)/len(beats)),1128),fill="#F9D85D")
    op=WORK/f"overlay{i}.png";ov.save(op)
    seg=WORK/f"seg{i}.mp4"
    z="min(1.11,1+on*0.001)" if i%2==0 else "max(1,1.11-on*0.001)"
    vf=f"[0:v]zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS}[bg];[bg][1:v]overlay=0:0,format=yuv420p[v]"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(base),"-i",str(op),"-i",str(wav),"-filter_complex",vf,"-map","[v]","-map","2:a","-af","apad,aresample=48000","-t",str(dur),"-c:v","libx264","-preset","fast","-crf","19","-c:a","aac","-b:a","128k","-ac","1",str(seg)])
    segments.append(seg.resolve());total+=dur;manifest.append({"scene":i+1,"seconds":dur,"photo":is_photo,"caption":spoken})
    print(slug,"scene",i+1,"duration",dur,"photo",is_photo)
m=WORK/"concat.txt";m.write_text("".join("file '"+str(p)+"'\n" for p in segments))
joined=WORK/"joined.mp4"
run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(m),"-c","copy",str(joined)])
# Original quiet ambient soundtrack with a different chord order per episode.
sr=24000;samples=array.array("h")
chords=[(130.81,164.81,196.0),(110.0,130.81,164.81),(87.31,130.81,174.61),(98.0,146.83,196.0)]
for k in range(int(total*sr)):
    t=k/sr;p=t%4;fs=chords[(int(t/4)+int(slug[:2]))%4]
    env=max(0,min(1,p/.7,(4-p)/.7,t/.4,(total-t)/.4))
    samples.append(int(1000*env*sum(math.sin(2*math.pi*f*t) for f in fs)/3))
music=WORK/"music.wav"
with wave.open(str(music),"wb") as f:f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes(samples.tobytes())
out=OUT/(slug+"_v2.mp4")
run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(joined),"-i",str(music),"-filter_complex","[0:a]volume=1.0[voice];[1:a]volume=0.45[bed];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]","-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-movflags","+faststart",str(out)])
probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,codec_name,width,height","-of","json",str(out)]))
assert {s["codec_type"] for s in probe["streams"]}=={"video","audio"}
(OUT/(slug+"_credits.json")).write_text(json.dumps({"title":title,"fact_sources":refs,"image_credits":credits,"scenes":manifest,"media":probe,"review":"Check image subject and narration before publishing. Include full attribution in description."},ensure_ascii=False,indent=2),encoding="utf-8")
description=title+"\n\n자료 출처:\n"+"\n".join(refs)+"\n\n사진 출처 (관련 자료 사진, 편집 및 확대):\n"+"\n".join(c.get("title","자체 제작 그래픽")+" | "+c.get("author","")+" | "+c.get("license","")+" | "+c.get("url","")+" | "+c.get("license_url","") for c in credits)+"\n\n한국어 AI 내레이션 · 자체 제작 배경음악\n#한국의발견 #대한민국 #shorts"
(OUT/(slug+"_description.txt")).write_text(description,encoding="utf-8")
print(json.dumps({"episode":slug,"duration":probe["format"]["duration"],"photo_scenes":sum(s["photo"] for s in manifest),"total_scenes":len(manifest)},ensure_ascii=False))
