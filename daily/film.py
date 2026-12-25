from pathlib import Path
import math, re, shutil
import numpy as np
import cv2
from PIL import ImageDraw
from studio import edit
from studio.base import write, read, digest, require
from studio.produce import package, storyboard, mix, audit
from studio.graphics import txt, fit, ease
from studio.voice import narrate
from .heritage import Skip

from .matching import arrange

def camera(original,a,s,p):
    rgb,xy=original(a,s,p)
    h,w=a.shape[:2]
    if s.get('panorama') and w>h*1.15:
        # Reveal actual wider context after the full-bleed detail.
        t=ease(p)
        bh=round(max(630,min(975,1080*h/w+110)))
        y=round(738-bh/2-53*t)
        scale=max(1080/w,bh/h)*(1+.105*t)
        matrix=np.array([[scale,0,540-w*scale/2],[0,scale,bh/2-h*scale/2]],np.float32)
        bg=cv2.resize(rgb,(72,128),interpolation=cv2.INTER_AREA)
        rgb=cv2.resize(cv2.GaussianBlur(bg,(13,13),2.2),(1080,1920))
        rgb=cv2.convertScaleAbs(rgb,alpha=.53)
        rgb[y:y+bh]=cv2.warpAffine(a,matrix,(1080,bh),borderMode=cv2.BORDER_REPLICATE)
    return rgb,xy

def annotate(im,s,p,point,c):
    if not s.get('callout'):return
    lab=s['callout']
    d=ImageDraw.Draw(im)
    if s.get('bars'):
        a,b,x,y,old,new,selected=s['bars']
        d.rounded_rectangle((68,298,874,560),radius=31,fill='#0d2232')
        t=ease(min(1,p*2.2))
        txt(d,(105,346),s['measure'],fit(s['measure'],42,705),'#ffffff',w='Black')
        for j,(year,value,caption) in enumerate(((a,x,old),(b,y,new))):
            if selected!=j and not s['reveal']:continue
            top=397+76*j
            color=c if selected==j else '#c1cdda'
            txt(d,(105,top+19),str(year),34,color)
            d.rounded_rectangle((222,top+3,473,top+36),radius=8,fill='#2b465b')
            reach=round(251*value/max(x,y)*(t if j==selected else 1))
            if reach>=2:d.rounded_rectangle((222,top+3,222+reach,top+36),radius=7,fill=color)
            txt(d,(831,top+19),caption,fit(caption,45,330),color,anchor='rm',w='Black')
        return
    n=re.fullmatch(r'([0-9]+)(cm|m|자|층)',lab)
    t=ease(min(1,p*2.7))
    if n:lab=str(round(int(n[1])*t))+n[2]
    size=fit(s['callout'],128,790)
    txt(d,(78,413),lab,size,c,w='Black',stroke=4)
    if s.get('diagram'):
        for j in range(min(9,math.ceil(t*9))):
            x,y=698,1030-68*j
            half=165-j*10
            d.polygon([(x-half,y),(x-half+26,y-15),(x,y-48),(x+half-26,y-15),(x+half,y)],fill='#172330',outline=c,width=4)
            d.line((x-48,y-33,x-48,y-68),fill=c,width=5)
            d.line((x+48,y-33,x+48,y-68),fill=c,width=5)
        txt(d,(648,1085),'구조 예시',30,c,stroke=2)
    width=int(720*t)
    d.line((83,507,83+width,507),fill=c,width=6)
    for x in range(83,83+width,90):d.line((x,494,x,520),fill=c,width=4)

def cut(ep,scenes,assets,variant):
    seq=[m['id'] for m in assets]
    # Change scale, side and framing on any second visit to the same source.
    order=(seq+seq[2::2]+seq[1::2]+seq[:1]+seq)*2
    key=ep['id'][4:]
    directed={
        '1333700060000':[11,3,0,10,11,4,12,1,3,13,0,14,2,12,1,4,10,11],
        '1123100040000':[13,54,39,23,75,11,9,10,65,23,39,54,13,70,68,70,65,75,13],
        '1333400120000':[25,3,48,46,44,28,3,44,45,25,51,46,53,27,52,51,52,45,48]}
    directed.update({
        '1353600030000':[10,12,13,11,10,11,13,10,12,16,18,14,17,12,11,19,20,13],
        '1113802900000':[36,40,26,39,41,24,23,24,38,37,36,39,41,26,35,40,39,36],
        '1353800850000':[20,19,15,31,17,18,30,29,28,27,19,17,15,20,30,18,31,15]})
    if ep.get('photo_order'):
        order=ep['photo_order']
        if len(order)!=len(scenes) or set(order)!=set(seq):raise Skip('incomplete cut list')
    elif ep.get('category'):
        order=order[:len(scenes)]
    elif key in directed:
        order=['k'+key+'_'+str(j) for j in directed[key]]
        if not set(order)<=set(seq):raise Skip('shot changed')
    else:
        order=arrange(ep,assets,scenes)
        if len(set(order))<7:raise Skip('insufficient visual variety')
    storyboard(ep,scenes,dict(order=order[:len(scenes)]))
    wide_seen=set()
    for i,s in enumerate(scenes):
        s.update(label='',fx='',effect='',callout=ep['graphics'].get(i,''))
        if i in ep.get('bars',{}):
            s.update(bars=ep['bars'][i],measure=ep.get('measure',ep['topic']),reveal=i==max(ep['bars']))
        if i in (2,7,12,16) and key!='1123100040000' and not s['callout']:
            s['panorama']=True
        if i in (2,10):s['label']=ep['topic']
        if i>=len(seq):
            s['camera'][0]=.37 if i%2 else .635
        if key=='1353600030000' and i in (2,12,17):
            s['panorama']=True
        if key=='1123100040000':
            s['camera'][0]=.50
            if i in (8,9,13,14,15,17):s['camera'][2:]=[1.04,1.17]
        if key=='1333400120000' and i in (12,13,14,15,16):
            s.update(label={12:'진남루',13:'공북루',14:'영동루',15:'금서루',16:'영동루'}[i])
        if key=='1333700060000' and i in (4,8):
            s['label']='경주 황룡사지  ·  목탑터'
        if key=='1333700060000' and i==4:s['diagram']=True
        if ep.get('category'):
            category=ep['category']
            s['label']=ep['labels'].get(i,ep['credit_label'] if i in (1,8,14) or category=='sports' else '')
            if category=='sports':
                s['camera'][0]=[.5,.47,.53,.5][i%4]
                s['camera'][2:]=[1.02,1.085] if i%2 else [1.10,1.015]
                if i in (1,5,10,15) and not s['callout']:s['panorama']=True
            elif category=='food':
                s['camera'][1]=.54 if i%3==1 else .48
            elif i in (4,11,15) and not s['callout']:s['panorama']=True
        elif key not in directed:
            if i==len(scenes)-1:s['camera']=[.50,.464,1.14,1.025]
            if i in (2,10):s['label']=ep['topic']+' · 자료 화면'
            if s['callout']:s['label']=ep['topic']+' · '+ep['tags'][1]
        if s.get('panorama'):
            if s['media'] in wide_seen:s.pop('panorama')
            else:wide_seen.add(s['media'])
        s['drift']=(.046 if variant=='story' else .068)*(-1 if i%2 else 1)
        if ep.get('category') in ('sports','technology','industry') and i in (3,8,14):
            s['transition']='wipe'
        else:s['transition']='fade' if i in (3,10,15) and variant=='story' else ''

def make(folder,ep,assets,variant):
    folder.mkdir(parents=True,exist_ok=True)
    speed=1.025 if variant=='story' else 1.08
    for _ in range(3):
        ep['speeds']={str(i):round(speed+(.035 if len(b[1])>16 else 0)
                       -(.05 if '?' in b[1] or i==len(ep['beats'])-1 else 0),3)
                       for i,b in enumerate(ep['beats'])}
        try:
            sc=narrate(ep,folder,'F1')
            seconds=sc[-1]['end']
        except ValueError as err:
            if 'invalid phrase audio' in str(err) or 'TTS missing' in str(err):
                speed=max(.91,speed-.075)
                continue
            if 'Review duration' not in str(err):raise
            seconds=float(str(err).split()[-1][:-1])
        n=len(ep['beats'])
        if max(25,n*1.5)<=seconds<=min(60,n*3):break
        speed=max(.9,min(1.24,speed*(1.10 if seconds>min(60,n*3) else .92)))
    else:raise Skip('duration')
    cut(ep,sc,assets,variant)
    mix(folder,sc,ep['style'])
    original,old=edit.camera,edit.annotate
    try:
        edit.camera=lambda a,s,p:camera(original,a,s,p)
        edit.annotate=annotate
        edit.render(ep,sc,assets,folder)
    finally:edit.camera,edit.annotate=original,old
    package(folder,ep,sc,assets,ep['sources'],'F1')
    qa=audit(folder,sc,assets)
    print(ep['topic'],round(seconds,2),'s',len(sc),'cuts',len(assets),'images',
          qa['errors'],qa['warnings'],flush=True)
    if not qa['passed'] or qa['warnings']:raise Skip('quality')
    for f in ('voice.wav','mix.wav'):(folder/f).unlink(missing_ok=True)
    write(folder/'delivery.json',dict(topic=ep['topic'],key=ep['id'][4:],variant=variant,angle=ep.get('angle',''),
          category=ep.get('section',ep.get('category',ep['style'])),
          sha256=digest(folder/'film.mp4')))
