"""Full-bleed editorial shots, animated masks, live clips and kinetic captions."""
import re
import subprocess
import unicodedata
import cv2
import numpy as np
from PIL import Image, ImageDraw
from .base import W,H,FPS,require
from .commons import local
from .graphics import scene_label,lettering,annotate,route,fit,font,txt,PALETTE,ease,IVORY
cv2.setNumThreads(3)

def frame_source(asset):
    path=local(asset)
    if asset['duration']:
        cap=cv2.VideoCapture(str(path))
        require(cap.isOpened(),"decode video")
        return cap
    a=cv2.imdecode(np.fromfile(path,dtype=np.uint8),cv2.IMREAD_COLOR)
    require(a is not None, "decode image")
    return cv2.cvtColor(a,cv2.COLOR_BGR2RGB)

def camera(a,s,p):
    h,w=a.shape[:2]
    x,y,z0,z1=s['camera']
    t=.6*p+.4*ease(p)
    z=z0+(z1-z0)*t
    drift=s.get("drift",.033)
    cx=x+(t-.5)*drift
    if s["effect"]=="takeoff":cx=np.interp(p,[0,.16,.26,.34,.45,.55,.66,.77,.9,1],[.54,.52,.46,.36,.28,.16,.13,.34,.34,.3])
    scale=max(W/w,H/h)*z
    left=max(0,min(w*scale-W,w*scale*cx-W*.5))
    top=max(0,min(h*scale-H,h*scale*y-H*.5))
    def point(a,b):return (int(a*w*scale-left),int(b*h*scale-top))
    # Vertical depth ramp. Faster movement in the near plane of landscape shots.
    if s['effect'] in ('end','locator') or s['label'].endswith('고창 갯벌'):
        shift=42*(t-.5)
        mat=np.array([[scale,-shift/h,-left+shift/2],[0,scale,-top]],np.float32)
    else:
        mat=np.array([[scale,0,-left],[0,scale,-top]],np.float32)
    rgb=cv2.warpAffine(a,mat,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
    return rgb,point

def contrast(style):
    x=np.linspace(0,1,256)
    l=x+.038*np.sin((x-.5)*np.pi*2)
    tone={'history':[1.045,1,.935],'industry':[.96,1,1.03],'nature':[1,.996,.98],
          'sports':[1.02,1,.97],'culture':[1.026,1,.95]}[style]
    return np.clip(255*(l[:,None]*tone)+[2,5,7],0,255).astype(np.uint8).reshape(256,1,3)
def shade(heavier=False):
    alpha=np.interp(np.arange(H),[0,155,315,530,830,1030,1250,1410,1740,1920],
                    [160,126,76,86 if heavier else 9,64 if heavier else 0,40,153,155,92,139])
    return Image.fromarray(np.repeat(alpha.astype('uint8')[:,None],W,axis=1))

class InvalidCover(ValueError):
    pass

def daily_cover(draw,lines,color):
    """Render the selected pairing only, with room for the Shorts interface."""
    if not isinstance(lines,(tuple,list)) or len(lines)!=2 or any(
            not isinstance(t,str) or len(t.splitlines())!=1 for t in lines):
        raise InvalidCover('Expected two thumbnail lines')
    keys=[re.sub(r'[^가-힣a-z0-9]','',unicodedata.normalize('NFKC',t).lower()) for t in lines]
    if not all(keys) or keys[0]==keys[1] or any(
            word in ''.join(keys) for word in ('한국의발견','ai합성음성')):
        raise InvalidCover('Invalid thumbnail copy')
    boxes=[]
    for j,line in enumerate(lines):
        xy=(78,1110+172*j)
        size=fit(line,138,807)
        box=draw.textbbox(xy,line,font=font(size,'Black'),anchor='lm',stroke_width=5)
        left,top,right,bottom=box
        if size<42 or not (52<=left<right<=910 and 220<=top<bottom<=1480) or (
                boxes and boxes[-1][3]+8>top):
            raise InvalidCover('Thumbnail outside safe area')
        boxes.append(box)
        txt(draw,xy,line,size,IVORY if j==0 else color,w='Black',stroke=5)
    return boxes

def cover(ep,asset,scene,path):
    a=frame_source(asset)
    if isinstance(a,cv2.VideoCapture):
        ok,v=a.read();a.release();require(ok,"missing poster frame");a=cv2.cvtColor(v,cv2.COLOR_BGR2RGB)
    rgb,point=camera(a,scene,.1)
    im=Image.fromarray(cv2.LUT(rgb,contrast(ep['style'])))
    im.paste((4,14,23),(0,0,W,H),shade())
    d=ImageDraw.Draw(im)
    c=PALETTE[ep['style']]
    if ep.get('id','').startswith('90_k'):
        daily_cover(d,ep['cover'],c)
    else:
        if scene["effect"]=="bill":
            annotate(im,scene,.94,point,c)
        txt(d,(74,208),"한국의 발견",43,stroke=2)
        d.line((76,259,175,259),fill=c,width=7)
        for j,line in enumerate(ep['cover']):
            txt(d,(68,1150+j*153),line,fit(line,141,840),IVORY if j==0 else c,w="Black",stroke=5)
        txt(d,(77,1475),ep['topic'],43,stroke=2)
    im.save(path,quality=96,subsampling=0)
def render(ep,scenes,assets,folder,preview=False):
    palette=ep["style"];lut=contrast(palette);color=PALETTE[palette]
    source={m["id"]:m for m in assets}
    mask=[shade(),shade(True)]
    cover(ep,source[scenes[0]['media']],scenes[0],folder/"thumbnail.jpg")
    if preview:
        grid=Image.new("RGB",(4*270,480*((len(scenes)+3)//4)))
    else:
        proc=subprocess.Popen(["ffmpeg","-y","-loglevel","error","-f","rawvideo","-pix_fmt","rgb24",
            "-s","1080x1920","-r",str(FPS),"-i","pipe:0","-i",str(folder/"mix.wav"),
            "-vf","scale=out_color_matrix=bt709:out_range=tv,format=yuv420p","-colorspace","bt709",
            "-color_trc","bt709","-color_primaries","bt709","-c:v","libx264","-crf","17",
            "-preset","veryfast","-threads","5","-c:a","aac","-b:a","192k","-movflags","+faststart",
            str(folder/"film.mp4")],stdin=subprocess.PIPE)
    last=None
    try:
        for i,s in enumerate(scenes):
            m=s["media"];effect=s['effect']
            cap,pos=lettering(s,palette,i==0); mark=scene_label(s)
            a=frame_source(source[m]) if m!="map" else None
            movie=isinstance(a,cv2.VideoCapture)
            if movie:
                rate=a.get(cv2.CAP_PROP_FPS);index=-1
            n=s["frames"]
            for j in ([n//2] if preview else range(n)):
                p=j/max(n-1,1)
                if m=="map":
                    rgb=route((p+(effect=="route2"))/2)
                    xy=None
                else:
                    if movie:
                        goal=round((s.get('offset',0)+j/FPS)*rate)
                        while index<goal:
                            ok,raw=a.read();require(ok,"clip ended early");index+=1
                        frame=cv2.cvtColor(raw,cv2.COLOR_BGR2RGB)
                    else:frame=a
                    rgb,xy=camera(frame,s,p)
                    rgb=cv2.LUT(rgb,lut)
                im=Image.fromarray(rgb)
                im.paste((4,14,23),(0,0,W,H),mask[int(effect in ("measure","count","glyph","country","number","bars","timeline","stack"))])
                if last is not None and j<6 and s.get("transition"):
                    if s["transition"]=="wipe":
                        cut=int(W*(j+1)/6)
                        im.paste(last.crop((cut,0,W,H)),(cut,0))
                    else:im=Image.blend(last,im,(j+1)/6)
                if j==n-1:last=im.copy()
                annotate(im,s,p,xy,color)
                im.paste(mark,(65,172),mark)
                im.paste(cap,(pos[0],pos[1]+round(16*(1-ease(j/5)))),cap)
                if preview:grid.paste(im.resize((270,480)),(270*(i%4),480*(i//4)))
                else:proc.stdin.write(im.tobytes())
            if movie:a.release()
            if not preview:print(f"  {i+1}/{len(scenes)}",s['text'],flush=True)
    finally:
        if not preview:
            proc.stdin.close()
            require(proc.wait()==0,"encoder failed")
    if preview:grid.save(folder/"preview.jpg",quality=93)

