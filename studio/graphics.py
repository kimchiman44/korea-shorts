"""Korean typography, geographic overlays and story-specific data drawings."""
from functools import lru_cache
import math, re
import numpy as np
import cv2
from PIL import Image, ImageDraw, ImageFont
from .base import W,H,CACHE,fetch,read,require
LAND="https://raw.githubusercontent.com/nvkelso/natural-earth-vector/v5.1.2/geojson/ne_110m_land.geojson"
LAND_SHA="9e0729ee253ca7d7a5c4ae9395fb1902264c5377c52e224d13dd85010e2835d9"
IVORY="#fffef9"
DARK="#0a1c26"
PALETTE={'nature':'#ffde76','industry':'#8cf3ff','history':'#ffcf86','sports':'#dcff67','culture':'#ffcf91'}
@lru_cache(maxsize=120)
def font(n,weight="ExtraBold"):
    return ImageFont.truetype(str(CACHE/(weight+".otf")),int(n))
def fit(text,maxsize,span=794,weight='Black'):
    return max(12,min(maxsize,int(maxsize*span/max(1,font(maxsize,weight).getlength(text)))))
def txt(d,xy,t,n,color=IVORY,anchor="lm",w="ExtraBold",stroke=0):
    d.text(xy,t,font=font(n,w),anchor=anchor,fill=color,stroke_width=stroke,stroke_fill=DARK)
def overlay(w=W,h=H):
    im=Image.new("RGBA",(w,h))
    return im,ImageDraw.Draw(im)
def ease(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)
def lines_for(s,accent,big):
    if len(s)<=9 or (font(78,'Black').getlength(s)<=780 and not big):
        return [s]
    options=[]
    for m in re.finditer(' ',s):
        i=m.start()
        if accent and s.find(accent)<i<s.find(accent)+len(accent):
            continue
        a,b=s[:i],s[i+1:]
        cost=abs(len(a)-len(b))+(8 if b.split()[0] in ('한','또','등','수','더','게','걸','이','있죠.') else 0)
        options.append((cost,[a,b]))
    return min(options)[1] if options else [s]

def lettering(s,style,first=False):
    color=PALETTE[style]; big=first or s.get('effect')=='end'
    accent=s['accent']; t=s['text']
    rows=lines_for(t,accent,big)
    if s.get('effect')=='bill': rows=["부리가 왜","이렇게 길까요?"]
    if s.get('effect')=='end': rows=["한 끼가","차려지는 곳입니다."]
    size=min(fit(line,111 if big else 84) for line in rows)
    require(size>=49,f"Caption too long: {t}")
    step=int(size*1.16)
    h=len(rows)*step+44
    im,d=overlay(838,h)
    for i,line in enumerate(rows):
        f=font(size,"Black")
        x=(838-f.getlength(line))/2
        y=21+i*step+step//2
        parts=line.partition(accent) if accent else (line,'','')
        for p,part in enumerate(parts):
            if not part:continue
            txt(d,(x,y+4),part,size,'#031019ad','lm','Black',6)
            txt(d,(x,y),part,size,color if p==1 else IVORY,'lm','Black',2)
            x+=f.getlength(part)
    ybase=1244 if big else 1270
    top=ybase-h//2
    b=im.getbbox()
    s['box']=[b[0]+64,top+b[1],b[2]+64,top+b[3]+16]
    return im,(64,top)

def brand(s,style):
    im,d=overlay(970,146)
    c=PALETTE[style]
    for j,dy in enumerate([0,13,26]):
        d.line([(5,33+dy),(20,23+dy),(36,33+dy),(52,23+dy)],fill=c,width=5,joint='curve')
    txt(d,(72,39),"한국의 발견",39,IVORY,w="Black",stroke=1)
    txt(d,(842,39),"AI 합성 음성",29,"#f4f5f3",anchor="rm",w="Medium",stroke=1)
    txt(d,(4,104),s["label"],fit(s['label'],32,800,"ExtraBold"),IVORY,stroke=1)
    return im

@lru_cache(maxsize=1)
def geography():
    data=read(fetch(LAND,CACHE/'land.geojson',LAND_SHA))
    # Cylindrical map. The moving curve is an illustrative corridor, not a GPS track.
    grid=np.zeros((H,W,3),np.uint8);grid[:]=[9,37,55]
    for f in data['features']:
        g=f['geometry']
        groups=[g['coordinates']] if g['type']=='Polygon' else g['coordinates']
        for poly in groups:
            for k,ring in enumerate(poly):
                pts=np.array([project(*p) for p in ring],np.int32)
                cv2.fillPoly(grid,[pts],(63,110,108) if k==0 else (9,37,55),lineType=cv2.LINE_AA)
                cv2.polylines(grid,[pts],True,(113,165,151),2,cv2.LINE_AA)
    for j in range(-60,90,10):
        y=project(0,j)[1]
        cv2.line(grid,(0,y),(W,y),(66,108,119),1,cv2.LINE_AA)
    for j in range(60,190,10):
        x=project(j,0)[0]
        cv2.line(grid,(x,0),(x,H),(66,108,119),1,cv2.LINE_AA)
    return Image.fromarray(grid)
def project(lon,lat):
    return (round(469+(lon-126.5)*9.4),round(589-(lat-35)*8.8))
def route(p):
    im=geography().copy()
    d=ImageDraw.Draw(im)
    nodes=[project(*v) for v in [(143,60),(132,51),(126.5,35),(121,25),(116,11),(120,1),(132,-13),(144,-27)]]
    path=np.array([np.interp(np.linspace(0,len(nodes)-1,150),np.arange(len(nodes)),a) for a in zip(*nodes)]).T
    end=int(149*ease(p*1.7))
    for j in range(0,148,5):
        d.line([tuple(x) for x in path[j:j+3]],width=4,fill="#b4c5ba")
    if end>0:d.line([tuple(x) for x in path[:end+1]],width=8,fill="#ffde76",joint="curve")
    for j,(k,t) in enumerate([(0,"시베리아"),(2,"한국의 갯벌"),(7,"호주")]):
        x,y=nodes[k]
        c="#ffde76" if j==1 else IVORY
        if j==1:
            radius=int(22+48*((p*3)%1))
            d.ellipse((x-radius,y-radius,x+radius,y+radius),outline=c,width=3)
        d.ellipse((x-11,y-11,x+11,y+11),fill=c)
        txt(d,(x+24,y),t,39,c,stroke=2)
    x,y=path[end];d.ellipse((x-11,y-11,x+11,y+11),fill="white")
    txt(d,(70,1460),"이동 경로 개념도  ·  Natural Earth",28,w="Medium")
    return np.array(im)

def annotate(im,s,p,xy,c):
    d=ImageDraw.Draw(im); fx=s['effect']; ramp=ease(p*2)
    if fx=='bill':
        pts=[xy((508+175*t)/800,(241+24*t+48*t**3)/792) for t in np.linspace(0,1,60)]
        index=int(59*ease(p*1.65))
        if index:d.line(pts[:index+1],fill=c,width=6,joint="curve")
        x,y=pts[index];d.ellipse((x-9,y-9,x+9,y+9),fill=c)
    elif fx=='crab':
        x,y=xy(.618,.484)
        r=int(254-87*ramp)
        for ang in [15,105,195,285]:d.arc((x-r,y-r,x+r,y+r),ang,ang+41,fill=c,width=5)
    elif fx=='locator':
        x,y=xy(.48,.46)
        r=int(28+120*(p%1));d.ellipse((x-r,y-r,x+r,y+r),outline=c,width=5)
        d.ellipse((x-15,y-15,x+15,y+15),fill=c)
        txt(d,(x+36,y-50),"순천만",43,stroke=3)
    elif fx in ('count','risk','measure'):
        value={'count':216,'risk':24,'measure':3}[fx]
        num=round(value*ease(p*2.5)) if fx=='count' else value
        a,b={'count':("기록된 조류","종"),'risk':("세계적 멸종위기종","종"),'measure':("머리 길이의 약","배")}[fx]
        col=DARK if fx=='risk' else IVORY
        txt(d,(85,388),a,43,col,stroke=0 if fx=='risk' else 2)
        tx=str(num);sz=166
        txt(d,(76,505),tx,sz,DARK if fx=='risk' else c,w='Black')
        txt(d,(90+font(sz,'Black').getlength(tx),525),b,69,col,w="Black")
        if fx=='risk':
            for i in range(216):
                x,y=90+21*(i%36),622+21*(i//36)
                ink='#c65024' if i<round(24*ramp) else '#799098'
                d.ellipse((x,y,x+12,y+12),fill=ink)
    elif fx=='bars':
        d.rounded_rectangle((57,357,904,783 if len(s['series'])==3 else 610),radius=24,fill="#10232c")
        rows=s['series'];span=max(v for _,v in rows)
        for i,(label,v) in enumerate(rows):
            y=435+i*92
            txt(d,(85,y),label,40,stroke=2)
            right=276+int(v/span*391*ease(p*2.25-i*.19))
            d.rounded_rectangle((275,y-14,right,y+14),radius=10,fill=c)
            if len(rows)==3:txt(d,(700,y),f"{v:g}억",42,c,stroke=2)
        if len(rows)==3:txt(d,(85,739),"한국 김 수출액  ·  달러 기준  /  해양수산부",35,stroke=2)
    elif fx=="heat":
        modern=s.get("modern")
        d.rounded_rectangle((81,483,898,905),radius=26,fill="#1c2027")
        txt(d,(132,548),"온수 배관  ·  개념도" if modern else "전통 온돌  ·  단면 개념도",40)
        for k in range(6):
            x=122+k*120
            d.rounded_rectangle((x,651,x+113,712),radius=6,fill="#aea396")
        if modern:
            for j in range(6):
                x=178+j*120
                d.ellipse((x-36,726,x+36,798),fill="#ec8146",outline="#ffe3a0",width=8)
        else:
            d.line([(117,802),(794,802),(794,624)],fill="#6a6768",width=16)
            for j in range(13):
                t=((p*2+j/13)%1)*800
                x=117+min(t,676)
                y=785-max(0,t-676)
                d.ellipse((x-10,y-10,x+10,y+10),fill="#ffb44a")
        for j in range(5):
            x=191+j*145
            off=int(18*math.sin(p*7+j))
            d.line((x,650,x,603+off),fill=c,width=4)
            d.polygon([(x-10,615+off),(x,599+off),(x+10,615+off)],fill=c)
        txt(d,(132,854),"배관 속의 온수" if modern else "아궁이   →   방고래   →   굴뚝",37,c)
    elif fx=="sales":
        val=s["sales"]
        d.rounded_rectangle((78,411,897,915),radius=30,fill="#111c21")
        txt(d,(118,479),"불닭 브랜드 누적 판매  ·  삼양식품",36)
        for j in range(10):
            x=119+j*74
            top=int(805-222*ease(p*3-j*.13)) if j<val else 805
            d.rounded_rectangle((x,576,x+54,811),radius=6,fill="#344751")
            if top<804:d.rounded_rectangle((x,top,x+54,811),radius=5,fill="#ff794f")
        txt(d,(119,861),"한 칸  10억 봉",34)
        txt(d,(852,861),f"{val*10}억 봉",45,c,anchor="rm")
    elif fx=='timeline':
        lab=s.get('display',s['accent'])
        txt(d,(86,460),lab,fit(lab,122,760),c,w='Black',stroke=3)
        d.line((90,555,90+int(744*ramp),555),width=5,fill=c)
        for x in range(90,int(90+744*ramp),124):d.ellipse((x-7,548,x+7,562),fill=c)
    elif fx=='glyph':
        val=s['accent']
        txt(d,(476,707),val,fit(val,360,710),c,'mm','Black',4)
    elif fx=='stack':
        n=round(8+4*ramp)
        for k in range(n):
            h=round(335/n)
            x,y=480,930-k*h
            d.polygon([(x-242,y),(x-55,y-80),(x+242,y-34),(x+55,y+46)],fill='#287487',outline=c,width=4)
        txt(d,(480,394),f'{n}단',91,c,'mm','Black',3)
    elif fx=='target':
        r=int(245-73*ramp)
        for i,col in enumerate(["#145573","#dc4536","#ffc542","#ffe06b"]):
            rr=int(r*(1-i*.235));d.ellipse((482-rr,705-rr,482+rr,705+rr),fill=col,outline=DARK,width=3)
        # Arrow shaft touches the line separating the two yellow scoring rings.
        xx=482+int(r*.295)+8+148*(1-ramp)
        d.line((xx,705,xx+180,500),width=10,fill=IVORY)
        d.ellipse((xx-10,695,xx+10,715),fill=DARK)
        txt(d,(480,1032),"판정 원리 재구성",32,IVORY,'mm',stroke=2)
    elif fx=='number':
        lab=s['accent']
        txt(d,(87,481),lab,fit(lab,122,765),c,w='Black',stroke=3)
    elif fx=='country':
        d.rounded_rectangle((57,355,904,785),radius=24,fill="#13202c")
        for i,lab in enumerate(["한국","일본","아랍에미리트"]):
            y=431+i*90
            txt(d,(86,y),lab,38,stroke=2)
            d.rectangle((345,y-10,346+int(390*ease(p*2.3-i*.24)),y+10),fill=c)
            txt(d,(771,y),"188",40,c,stroke=2)
        txt(d,(86,718),"헨리 여권지수   2026. 7.",31,stroke=1)
