from pathlib import Path
import hashlib, json, math, re, shutil
import numpy as np
import cv2
from PIL import ImageDraw
from studio import edit
from studio.base import write, read, digest, require, install_fonts
from studio.produce import package, storyboard, mix, audit, TYPECAST_MISO, TYPECAST_LICENSE
from studio.graphics import txt, fit, ease
from studio.voice import narrate
from . import editorial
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
    if 'nuri_scene' in s:
        from .nuri_graphic import engines
        engines(im,s['nuri_scene'],p,c)
    if s.get('rail_phase'):
        from .rail_graphic import draw
        draw(im,s['rail_phase'],p)
        return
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
    if s.get('tribute'):
        # A small departure board. Leave the middle clear for the subject.
        t=ease(p*3.7)
        if lab in ('차륜삭정','베어링'):
            d.rounded_rectangle((148,505,808,1060),radius=44,fill='#071e2c')
            def ring(r,fill,line):
                d.ellipse((478-r,780-r,478+r,780+r),outline=line,fill=fill,width=6)
            ring(221,'#375168','#d4e3e8')
            ring(176,'#0c2533','#acc1ce')
            ring(90,'#516474','#f9fcfc')
            ring(54,'#132736','#bed2dd')
            for j in range(12):
                angle=(j/6+p*.4)*math.pi
                u,v=math.cos(angle),math.sin(angle)
                if lab=='베어링':
                    x,y=478+133*u,780+133*v
                    d.ellipse((x-30,y-30,x+30,y+30),fill=c,outline='white',width=3)
                else:
                    d.line((478+187*u,780+187*v,478+206*u,780+206*v),fill='white',width=5)
            if lab=='차륜삭정':
                d.arc((250,552,706,1008),-p*360,0,fill=c,width=9)
                d.polygon([(702,780),(770,726),(770,780)],fill=c)
        if lab.startswith('인식표'):
            # Original illustration, no names or service numbers.
            for j in (1,0):
                x=259+j*(106+int(t*150))
                y=538+j*54
                d.arc((x+45,400,x+158,y+98),82,460,fill='#bbc4c8',width=9)
                d.rounded_rectangle((x,y,x+206,y+351),radius=64,fill='#929fa9',outline='white',width=6)
                d.rounded_rectangle((x+14,y+14,x+192,y+337),radius=54,outline='#5b6773',width=4)
                d.ellipse((x+89,y+31,x+117,y+59),fill='#172937')
                for a in range(4):
                    d.line((x+36+44*a,y+114,x+36+44*a,y+286),fill='#596b76',width=10)
        x0=76
        stop=744 if len(lab)>6 else 556
        d.rounded_rectangle((x0,298,stop,448),radius=21,fill='#0b2334')
        if lab.endswith('명') and lab[:-1].isdigit():lab=str(round(int(lab[:-1])*t))+'명'
        txt(d,((x0+stop)//2,361),lab,fit(s['callout'],89,stop-x0-55),c,'mm','Black')
        d.line((x0+25,424,stop-25,424),fill='#355060',width=5)
        x=x0+25+int((stop-x0-50)*t)
        d.line((x0+25,424,x,424),fill=c,width=5)
        d.ellipse((x-9,415,x+9,433),fill='white')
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
            if ep.get('rail'):
                s['rail_phase']=s['callout']
                # Keep Korean phrases and their units together on the same line.
                breaks={0:'두 줄이면',4:'하나',6:'있는',8:'10,',14:'구간은',15:'창밖으로',16:'길이'}
                if i in breaks:
                    left,middle,right=s['text'].partition(breaks[i])
                    if middle and right.strip():s['caption_rows']=[left+middle,right.strip()]
            if category=='tribute':
                s.update(tribute=True,camera=[.50,.49,1.02,1.112] if i%2 else [.50,.49,1.12,1.02])
                if i in (4,11,15,19) and not s['callout']:s['panorama']=True
                if s['media'] in order[:i] and not s.get('panorama'):
                    s['camera']=[.35 if i%2 else .64,.50,1.20,1.05]
            elif category=='sports':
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
        if ep.get('topic')=='누리호 엔진':
            s['nuri_scene']=i
            s['camera']=[.5,.48,1.02,1.21] if i%2 else [.5,.5,1.21,1.02]
            s['drift']=.082*(-1 if i%2 else 1)
            if i in (11,12,13,14):s['panorama']=True
        if ep.get('category') in ('sports','technology','industry') and i in (3,8,14):
            s['transition']='wipe'
        else:s['transition']='fade' if i in (3,10,15) and variant=='story' else ''

def review_speech(ep,scenes):
    """Flag gaps between actual synthesized phrases without changing any media."""
    report=ep.get('editorial')
    if not isinstance(report,dict) or not scenes:return
    cues=[(s['speech_start'],s['speech_end'],s.get('spoken') or s.get('text','')) for s in scenes]
    gaps=[current[0]-previous[1] for previous,current in zip(cues,cues[1:])]
    floor=.45
    try:
        result=editorial.tool('edit').analyze(cues,floor=floor)
    except (ImportError,OSError,ValueError,TypeError,KeyError,IndexError):
        report['speech']={'unavailable':True}
        return
    # Never export the raw speech, diagnostic explanations, or local file paths.
    report['speech']=dict(phrases=len(cues),openingEndSeconds=round(cues[0][1],3),
                          maxGapSeconds=round(max(gaps,default=0),3),
                          floorSeconds=floor,flags=[{k:cut[k] for k in ('kind','start','end')}
                                                    for cut in result['cuts']])

def _narrate_f1(folder,ep,variant):
    speed=1.025 if variant=='story' else 1.08
    if ep.get('category')=='tribute':speed=.965 if variant=='story' else 1.01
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
    return sc


def _redub(folder,ep,take):
    from studio.redub_audio import sync
    require(isinstance(take,dict) and take.get('voice_id')==TYPECAST_MISO,
            'Expected the approved Typecast voice')
    speech=json.dumps([b[1] for b in ep['beats']],ensure_ascii=False).encode()
    require(hashlib.sha256(speech).hexdigest()==take.get('speechHash'),
            'Narration script changed')
    require(isinstance(take.get('wav'),(str,Path)) and 'timings' in take,
            'Incomplete Typecast take')
    wav=Path(take['wav'])
    require(wav.is_file() and not wav.is_symlink() and wav.resolve().parent!=folder.resolve()
            and 0<wav.stat().st_size<=24*1024*1024
            and digest(wav)==take.get('sha256'), 'Narration recording changed')
    require(not any((folder/name).exists() for name in ('film.mp4','delivery.json','qa.json')),
            'Expected fresh redub staging folder')
    sc=sync(ep,folder,wav,take['timings'])
    install_fonts()
    return sc


def make(folder,ep,assets,variant,*,take=None):
    folder.mkdir(parents=True,exist_ok=True)
    sc=_narrate_f1(folder,ep,variant) if take is None else _redub(folder,ep,take)
    seconds=sc[-1]['end']
    cut(ep,sc,assets,variant)
    editorial.apply_cuts(sc,ep.get('trial'))
    review_speech(ep,sc)
    mix(folder,sc,ep['style'])
    original,old=edit.camera,edit.annotate
    try:
        edit.camera=lambda a,s,p:camera(original,a,s,p)
        edit.annotate=annotate
        edit.render(ep,sc,assets,folder)
    except edit.InvalidCover as exc:
        raise Skip('quality') from exc
    finally:edit.camera,edit.annotate=original,old
    package(folder,ep,sc,assets,ep['sources'],'F1' if take is None else TYPECAST_MISO)
    if take is not None:
        voice=read(folder/'sources.json')['voice']
        require(voice['provider']=='Typecast' and voice['preset']=='미소' and
                voice['voice_id']==TYPECAST_MISO and voice['synthetic'] is True and
                voice['license']==TYPECAST_LICENSE and
                'AI로 합성한 한국어 내레이션 · Typecast 미소' in read(folder/'upload.json')['description'],
                'Typecast disclosure mismatch')
    qa=audit(folder,sc,assets)
    print(ep['topic'],round(seconds,2),'s',len(sc),'cuts',len(assets),'images',
          qa['errors'],qa['warnings'],flush=True)
    if ep.get('rail') and (not qa['passed'] or qa['warnings']):
        print('::error title=Rail quality::'+str(qa['errors']+qa['warnings'])[:280])
    if qa['passed'] is not True or qa['errors'] or qa['warnings']:raise Skip('quality')
    for f in ('voice.wav','mix.wav'):(folder/f).unlink(missing_ok=True)
    write(folder/'delivery.json',dict(topic=ep['topic'],key=ep['id'][4:],variant=variant,angle=ep.get('angle',''),
          category=ep.get('section',ep.get('category',ep['style'])),
          sha256=digest(folder/'film.mp4')))
