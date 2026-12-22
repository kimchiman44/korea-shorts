from pathlib import Path
import math, subprocess, wave
from PIL import Image, ImageDraw, ImageFont
from supertonic import TTS

OUT=Path("output")
OUT.mkdir(exist_ok=True)
WORK=Path("work")
WORK.mkdir(exist_ok=True)
W,H=720,1280
REG="/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
BOLD="/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
def font(n,b=True):
    return ImageFont.truetype(BOLD if b else REG,n,index=1)
def label(d,xy,s,n,fill="#F4F4E9",b=True,anchor="mm"):
    d.text(xy,s,font=font(n,b),fill=fill,anchor=anchor,spacing=12,align="center")
def run(args):
    subprocess.run(args,check=True)
scenes=[
 ("철새가 한국에\n들르는 이유","세계적인 철새의 휴게소","철새들은 왜 먼 길을 날아 한국의 갯벌을 찾을까요?","birds"),
 ("갯벌은\n천연 식당이다","갯지렁이 · 조개 · 작은 생물","물이 빠지면 갯벌의 작은 생물들이 철새의 중요한 먹이가 됩니다.","food"),
 ("2,454종","동식물 기록 · 유네스코","유네스코에 따르면 세계유산 한국의 갯벌에서 기록된 동식물은 이천사백오십사 종입니다.","species"),
 ("2021","세계자연유산 첫 등재","한국의 갯벌은 이천이십일 년 세계자연유산에 등재됐고, 이천이십육 년 그 범위가 확대됐습니다.","year"),
 ("바다가 비운 자리,\n생명을 채우다","우리가 지켜야 할 한국의 갯벌","수많은 생명이 쉬어 가는 곳. 한국의 갯벌이 특별한 이유입니다.","birds"),
]
def draw_card(i,head,sub,kind):
    im=Image.new("RGB",(W,H));d=ImageDraw.Draw(im)
    for y in range(H):
        f=y/H
        d.line((0,y,W,y),fill=(int(12+13*f),int(42+33*f),int(49+25*f)))
    for y in range(240,1000,72):
        d.line((42,y,678,y),fill="#234B51",width=1)
    d.rounded_rectangle((35,60,685,130),radius=25,fill="#143D46",outline="#36717A",width=2)
    label(d,(58,95),"한국의 발견",24,anchor="lm")
    label(d,(661,95),f"014 / {i+1:02d}",20,fill="#AED9D4",anchor="rm")
    # Editorial illustration of tide channels (not a geographic map)
    for k in range(4):
        pts=[(-40,680+k*29)]+[(x,680+k*29+int(24*math.sin(x/96+k*.55))) for x in range(0,W+1,15)]+[(760,680+k*29),(760,980),(-40,980)]
        d.polygon(pts,fill=["#4C7474","#66837E","#8D9381","#B1A08B"][k])
    d.ellipse((275,270,445,440),fill="#EBD69D")
    if kind=="birds":
        for x,y,s in [(170,408,1.1),(367,475,1.35),(535,380,.8),(475,550,.65)]:
            p=[(x-54*s,y+8*s),(x-24*s,y-14*s),(x,y+1*s),(x+24*s,y-14*s),(x+54*s,y+8*s)]
            d.line(p,fill="#F8E9C8",width=max(3,int(5*s)),joint="curve")
        for j in range(11):
            x=70+j*50;y=578+int(23*math.sin(j*.55))
            d.ellipse((x,y,x+8,y+8),fill="#E7C382")
    elif kind=="food":
        for x,y,r in [(160,575,52),(355,495,70),(550,575,50)]:
            d.ellipse((x-r,y-r,x+r,y+r),fill="#163F46",outline="#E9CA91",width=3)
            for a in range(5):
                d.arc((x-r+12+a*5,y-r+12+a*5,x+r-12-a*5,y+r-12-a*5),180,360,fill="#E9CA91",width=3)
    elif kind=="species":
        for j in range(60):
            x=104+(j%10)*56;y=300+(j//10)*54
            d.ellipse((x,y,x+22,y+22),fill="#E9CA91" if j%3==0 else "#67A99F")
    else:
        d.line((115,515,605,515),fill="#F2D291",width=5)
        for x,t in [(145,"2021"),(575,"2026")]:
            d.ellipse((x-15,500,x+15,530),fill="#F2D291")
            label(d,(x,562),t,32)
    d.rounded_rectangle((34,756,686,1086),radius=28,fill="#102F36",outline="#477D7B",width=2)
    size=66 if kind in ("species","year") else 48
    label(d,(360,866),head,size,fill="#FFFFFF")
    label(d,(360,1007),sub,27,fill="#F1D29A")
    for j in range(5):
        d.rounded_rectangle((40+j*130,1125,160+j*130,1132),radius=3,fill="#F2D291" if j<=i else "#476763")
    label(d,(360,1177),"설명용 그래픽 · 출처 UNESCO",20,fill="#BDD4D2",b=False)
    label(d,(360,1210),"whc.unesco.org/en/list/1591/",17,fill="#BDD4D2",b=False)
    p=WORK/f"{i}.png";im.save(p);return p

tts=TTS(model_dir="assets",auto_download=False)
style=tts.get_voice_style("M1")
segments=[]
for i,(head,sub,kindcaption,kind) in enumerate(scenes):
    image=draw_card(i,head,sub,kind)
    wav=WORK/f"{i}.wav"
    audio,_=tts.synthesize(kindcaption,voice_style=style,lang="ko",total_steps=8,speed=1.06)
    tts.save_audio(audio,str(wav))
    with wave.open(str(wav)) as f:
        seconds=f.getnframes()/f.getframerate()
    assert seconds>1
    dur=math.ceil((seconds+.45)*24)/24
    seg=WORK/f"{i}.mp4"
    run(["ffmpeg","-hide_banner","-loglevel","error","-y","-loop","1","-framerate","24","-i",str(image),"-i",str(wav),"-vf","scale=720:1280,format=yuv420p,fade=t=in:st=0:d=0.12","-af","apad,aresample=48000,afade=t=in:st=0:d=0.08","-t",str(dur),"-c:v","libx264","-preset","fast","-crf","19","-c:a","aac","-b:a","128k","-ac","1","-movflags","+faststart",str(seg)])
    segments.append(seg.resolve())
    print(f"Scene {i+1}: voice {seconds:.2f}s, clip {dur:.2f}s")
manifest=WORK/"concat.txt"
manifest.write_text("".join("file '"+str(p)+"'\n" for p in segments))
run(["ffmpeg","-hide_banner","-loglevel","error","-y","-f","concat","-safe","0","-i",str(manifest),"-c","copy","-movflags","+faststart",str(OUT/"014_getbol.mp4")])
run(["ffprobe","-v","error","-show_entries","format=duration:stream=codec_type,codec_name,width,height","-of","json",str(OUT/"014_getbol.mp4")])
(OUT/"source.txt").write_text("UNESCO World Heritage Centre: https://whc.unesco.org/en/list/1591/\nOriginal illustrative graphics; synthetic Korean narration.\n"+"\n".join(s[2] for s in scenes),encoding="utf-8")
