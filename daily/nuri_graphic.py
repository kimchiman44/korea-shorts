"""Explain the 4 + 1 + 1 engines. Symbols count engines, not physical locations."""
from PIL import ImageDraw
from studio.graphics import txt


def engines(im, beat, p, accent):
    d=ImageDraw.Draw(im,'RGBA')
    # A small moving counter accompanies the actual test and launch photographs.
    # Hide it on the opening question, before the camera reveals the first stage.
    if beat<3:
        return
    stage=1 if beat<12 else 2 if beat==12 else 3
    total=beat>=14
    base=(57,746,409,1002)
    d.rounded_rectangle(base,radius=29,fill=(5,21,34,215),outline=(209,229,240,142),width=2)
    txt(d,(91,793),'단별 엔진 수' if total else f'{stage}단 엔진',39,'white',w='Black')
    # First present the physical principle, then show four engines working together.
    if beat<8:
        txt(d,(92,891),'?' if beat<7 else '한 기',64,accent,w='Black')
    else:
        groups=[4,1,1] if total else [4] if stage==1 else [1]
        n=sum(groups)
        x=99
        index=0
        for j,group in enumerate(groups):
            if j:
                d.line((x-2,865,x-2,917),fill=(255,255,255,140),width=2)
                x+=19
            for _ in range(group):
                size=16 if total else 24
                active=beat not in (8,14) or p>=index/n
                color=accent if active else '#597185'
                d.ellipse((x-size,891-size,x+size,891+size),outline=color,width=5)
                if active:
                    d.ellipse((x-6,885,x+6,897),fill='white')
                x+=46 if total else 75
                index+=1
        if n==1:
            txt(d,(150,890),'한 기',46,accent,w='Black')
    # Stage sequence progress continues across adjacent cuts.
    start,stop=(3,12) if stage==1 else (12,13) if stage==2 else (13,14) if not total else (14,18)
    reach=int(278*(beat-start+p)/(stop-start))
    d.line((91,959,369,959),fill='#435567',width=8)
    d.line((91,959,91+reach,959),fill=accent,width=8)
    d.ellipse((81+reach,949,101+reach,969),fill='white')
