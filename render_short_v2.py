from pathlib import Path
import math, subprocess, wave, urllib.request, array
from PIL import Image, ImageDraw, ImageFont, ImageOps
from supertonic import TTS

W,H,FPS=720,1280,30
OUT=Path("output"); OUT.mkdir(exist_ok=True)
WORK=Path("work"); WORK.mkdir(exist_ok=True)
FONT="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
REG="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
sources=[
("https://upload.wikimedia.org/wikipedia/commons/0/02/Gochang_tidal_flat_01.jpg","고창 갯벌 · 문화재청 / 공공누리 1유형","https://commons.wikimedia.org/wiki/File:Gochang_tidal_flat_01.jpg"),
("https://upload.wikimedia.org/wikipedia/commons/5/5e/Gochang_tidal_flat_02.jpg","고창 갯벌 · 문화재청 / 공공누리 1유형","https://commons.wikimedia.org/wiki/File:Gochang_tidal_flat_02.jpg"),
("https://upload.wikimedia.org/wikipedia/commons/e/ef/%EC%A0%80%EC%96%B4%EC%83%88%EB%B2%88%EC%8B%9D%EC%A7%803.jpg","강화 저어새 번식지 · 문화재청 / 공공누리 1유형","https://commons.wikimedia.org/wiki/File:저어새번식지3.jpg"),
("https://upload.wikimedia.org/wikipedia/commons/b/bd/Sediment_off_South_Korea_%28MODIS%29.jpg","한국 연안 위성사진 · NASA GSFC / MODIS","https://commons.wikimedia.org/wiki/File:Sediment_off_South_Korea_(MODIS).jpg"),
]
# Each beat is voiced individually, so captions and cuts follow actual audio.
beats=[
(2,"철새들이 한국을 찾는 이유","철새들은 왜 한국까지 날아올까요?","철새들의 중간 기착지",False),
(0,"바다가 물러난 순간","바다가 물러나면 거대한 식탁이 열립니다.","바다가 만든 식탁",False),
(1,"조개와 작은 생물","조개와 갯지렁이는 철새들의 에너지원이 되죠.","먹이 공급",False),
(3,"2,454종","유네스코가 기록한 동식물은 이천사백오십사 종.","동식물 기록",True),
(2,"216종","이곳을 찾는 새도 무려 이백십육 종입니다.","조류 기록",True),
(0,"2021년","이 가치를 인정받아 이천이십일 년 세계자연유산에 올랐고,","세계자연유산 등재",True),
(1,"2026년","이천이십육 년에는 그 보호 범위가 확대됐습니다.","세계유산 경계 확대",True),
(0,"한국의 갯벌","그저 진흙으로 보였던 곳이, 생명을 이어 주는 쉼터였습니다.","우리의 자연유산",False),
]
def run(a): subprocess.run(a,check=True)
def font(n,b=True): return ImageFont.truetype(FONT if b else REG,n,index=1)
def text(d,xy,s,n,color="white",stroke=0,anchor="mm",b=True):
    while n>19 and d.textbbox((0,0),s,font=font(n,b),stroke_width=stroke)[2]>640: n-=2
    d.text(xy,s,font=font(n,b),fill=color,anchor=anchor,stroke_width=stroke,stroke_fill="#101820")
def wrap(s,n=17):
    lines=[]; cur=""
    for word in s.split():
        if cur and len(cur)+len(word)+1>n: lines.append(cur);cur=word
        else: cur=(cur+" "+word).strip()
    return lines+[cur]
for i,(url,_,_) in enumerate(sources):
    p=WORK/f"photo{i}.jpg"
    req=urllib.request.Request(url,headers={"User-Agent":"KoreaShortsEditorial/1.0 (https://github.com/kimchiman44/korea-shorts)"})
    with urllib.request.urlopen(req,timeout=60) as r: p.write_bytes(r.read())
    with Image.open(p) as im:
        ImageOps.fit(im.convert("RGB"),(1080,1920),method=Image.Resampling.LANCZOS).save(WORK/f"base{i}.jpg",quality=95)
tts=TTS(model_dir="assets",auto_download=False)
style=tts.get_voice_style("M1")
segments=[]; total=0
for i,(photo,hero,spoken,detail,stat) in enumerate(beats):
    wav=WORK/f"{i}.wav"
    a,_=tts.synthesize(spoken,voice_style=style,lang="ko",total_steps=8,speed=1.10)
    tts.save_audio(a,str(wav))
    with wave.open(str(wav)) as f: seconds=f.getnframes()/f.getframerate()
    frames=math.ceil((seconds+.12)*FPS); dur=frames/FPS
    # Distinct photo motion + fixed safe-area text overlay.
    overlay=Image.new("RGBA",(W,H));d=ImageDraw.Draw(overlay)
    for y in range(H):
        alpha=int(165*max(0,1-y/250)+225*max(0,(y-500)/780))
        d.line((0,y,W,y),fill=(5,12,20,min(alpha,230)))
    d.rounded_rectangle((42,82,214,125),radius=12,fill="#C9172B")
    text(d,(128,103),"한국의 발견",23)
    text(d,(360,220),detail,36,stroke=2)
    if stat:
        d.rounded_rectangle((40,360,680,600),radius=18,fill=(10,22,32,185),outline="#F9D85D",width=2)
        text(d,(360,475),hero,115,"#F9D85D",2)
    else:
        text(d,(360,450),hero,64,"#FFFFFF",4)
    lines=wrap(spoken)
    d.rounded_rectangle((35,752,685,752+len(lines)*58+44),radius=16,fill=(8,15,24,225))
    for j,line in enumerate(lines): text(d,(360,794+j*58),line,42,"#FFFFFF",1)
    text(d,(360,1070),sources[photo][1],19,"#E3E7EA",b=False)
    text(d,(360,1104),"자료: UNESCO 세계유산센터",20,"#E3E7EA",b=False)
    d.rectangle((45,1140,675,1146),fill="#68727B")
    d.rectangle((45,1140,45+int(630*(i+1)/len(beats)),1146),fill="#F9D85D")
    op=WORK/f"overlay{i}.png";overlay.save(op)
    seg=WORK/f"seg{i}.mp4"
    z="min(1.13,1+on*0.0011)" if i%2==0 else "max(1,1.13-on*0.0011)"
    vf=f"[0:v]zoompan=z='{z}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d={frames}:s={W}x{H}:fps={FPS}[bg];[bg][1:v]overlay=0:0,format=yuv420p[v]"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(WORK/f"base{photo}.jpg"),"-i",str(op),"-i",str(wav),"-filter_complex",vf,"-map","[v]","-map","2:a","-af","apad,aresample=48000","-t",str(dur),"-c:v","libx264","-preset","fast","-crf","19","-c:a","aac","-b:a","128k","-ac","1",str(seg)])
    segments.append(seg.resolve());total+=dur
    print("Beat",i+1,"duration",dur)
m=WORK/"concat.txt";m.write_text("".join("file '"+str(p)+"'\n" for p in segments))
joined=WORK/"joined.mp4"
run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(m),"-c","copy",str(joined)])
# Original soft ambient score, mixed well below speech.
sr=24000; samples=array.array("h")
chords=[(130.81,164.81,196.0),(110.0,130.81,164.81),(87.31,130.81,174.61),(98.0,146.83,196.0)]
for n in range(int(total*sr)):
    t=n/sr; k=int(t/4)%4; p=t%4
    env=min(1,p/.8,(4-p)/.8)*min(1,t/.4,(total-t)/.5)
    value=sum(math.sin(2*math.pi*f*t) for f in chords[k])/3
    samples.append(int(900*max(0,env)*value))
music=WORK/"music.wav"
with wave.open(str(music),"wb") as f:
    f.setnchannels(1);f.setsampwidth(2);f.setframerate(sr);f.writeframes(samples.tobytes())
out=OUT/"014_getbol_v2.mp4"
run(["ffmpeg","-hide_banner","-loglevel","error","-y","-i",str(joined),"-i",str(music),"-filter_complex","[0:a]volume=1.0[voice];[1:a]volume=0.45[bed];[voice][bed]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]","-map","0:v","-map","[a]","-c:v","copy","-c:a","aac","-b:a","160k","-movflags","+faststart",str(out)])
run(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,codec_name,width,height","-of","json",str(out)])
(OUT/"sources.txt").write_text("UNESCO: https://whc.unesco.org/en/list/1591/\n"+ "\n".join(s[1]+" "+s[2]+" (cropped and animated)" for s in sources)+"\nOriginal ambient music; Supertonic 3 synthetic narration.",encoding="utf-8")
