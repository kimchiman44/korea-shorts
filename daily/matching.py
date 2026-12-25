"""Link a narration cue to the photograph captions within the same KHS record."""
import re
from collections import Counter

GROUPS=[
 ('갯돌','자갈','몽돌','해변','해안','파도','해안선'),
 ('방풍림','숲','원림','나무','나뭇잎','가지','수림'),
 ('건물','전경','정면','건축','외관','대웅전'),
 ('공포','다포','주심포','두공','기둥','처마','지붕','겹처마','맞배','팔작'),
 ('기단','기초','초석','주춧돌','받침','하대석','아랫부분'),
 ('열차','철도','선로','기차','레일'),
 ('해자','성벽','석성','성곽','토성','석축'),
 ('마당','안채','사랑채','마루','대청','뜰'),
 ('기암','지층','절리','절벽','암석','바위','화강암'),
 ('서식','생물','번식','보호구역'),
 ('연꽃','연화문','장식','조각','문양'),
 ('비문','글씨','기록','명문','비신'),
 ('기와','막새','출토품','출토유물'),
 ('무덤','능침','고분','봉분','분묘','무덤방','묘역'),
 ('연못','수면','호수','저수지'),
 ('폭포','계곡','하천','물줄기'),
 ('지붕돌','석탑','옥개석','탑신','상륜부'),
]

def matches(text,desc):
    return sum(1 for group in GROUPS if any(w in text for w in group)
               and any(w in desc for w in group))

def kind(label,topic):
    simple=label.replace(topic,'').split('(')[0]
    return re.sub(r'[\d\s_·-]','',simple)

def rank(rows,info,keywords):
    subjects=' '.join(keywords)
    def score(i):
        lab=rows[i][1]
        detail=kind(lab,info['ccbaMnm1'])
        return (matches(subjects,detail)*3+int('전경' in lab)*2+
                int('촬영' in lab)-4*int(any(w in lab for w in ('입구','후문','사무소','안내판','관리소','주차장'))))
    # Prefer the first example of a new subject to a long burst of similar frames.
    counts=Counter()
    def weight(i):
        group=kind(rows[i][1],info['ccbaMnm1'])
        counts[group]+=1
        return score(i)-.85*counts[group]
    return sorted(rows,key=weight,reverse=True)

def arrange(ep,assets,scenes):
    counts=Counter();seq=[]
    selected=''
    text=''
    for i,s in enumerate(scenes):
        current=s['text']
        if any(word in current for group in GROUPS for word in group):text=current
        elif i==0:text=' '.join(ep['sources'][0]['terms'][3:5])
        def score(m):
            lab=kind(m['title'],ep['topic'])
            return (matches(text,lab)*6+int('전경' in lab)*(3 if i==0 else 1)
                    -counts[m['id']]*2-2*int(selected==lab))
        pool=[m for m in assets if (not seq or seq[-1]!=m['id']) and counts[m['id']]<3]
        if not pool:pool=[m for m in assets if seq[-1]!=m['id']]
        m=max(pool,key=score)
        seq.append(m['id'])
        counts[m['id']]+=1
        selected=kind(m['title'],ep['topic'])
    if seq[0]!=seq[-2]:seq[-1]=seq[0]
    return seq
