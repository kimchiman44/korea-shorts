"""Render with no channel credentials. Only complete, validated directories enter the queue."""
import shutil
from datetime import date
from itertools import chain
from .channel import WORK, read, fingerprint, validate
from .heritage import Skip, record, photos
from .film import make
from .scripts import feature, FEATURES
from .explore import candidates, auto

def starters():
    # The accession numbers are stable even if the catalogue is re-sorted.
    # Recheck designation, name, facts and licences on every production run.
    for key,kind,no,region,name in [
        ('1333700060000','13',6,'37','경주 황룡사지'),
        ('1123100040000','12',4,'31','안양 중초사지 당간지주'),
        ('1333400120000','13',12,'34','공주 공산성'),
        ('1353600030000','15',3,'36','완도 정도리 구계등'),
        ('1113802900000','11',290,'38','양산 통도사 대웅전 및 금강계단'),
        ('1353800850000','15',85,'38','함양 심진동 용추폭포')]:
        yield dict(ccbaCpno=key,ccbaKdcd=kind,ccbaCtcd=region,ccbaMnm1=name,
                   ccbaAsno=f'{no:06d}0000000')

def produce(i,task,topics,titles,lenses,seen):
    folder=WORK/str(i)
    if folder.exists():raise RuntimeError('Dirty working directory')
    pending=WORK/f'review-{i}'
    date_key=date.fromisoformat(task['slot'][:10])
    rejections={}
    tested=0
    for row in chain(starters(),candidates(date_key)):
        topic=fingerprint(row['ccbaMnm1'])
        if topic in topics or topic in seen:continue
        seen.add(topic)
        tested+=1
        if tested>110:break
        try:
            info=record(row)
            if info['key'] in FEATURES:
                ep,pref=feature(info)
                lens=fingerprint('story'+info['key'])
            else:
                ep,pref=auto(info),[]
                lens=fingerprint(ep['sources'][0]['terms'][3])
                if lens in lenses:raise Skip('recent angle')
            title=fingerprint(ep['title'])
            if title in titles:raise Skip('existing title')
            ep['angle']=lens
            assets=photos(info,pref,ep['sources'][0]['terms'][3:])
            make(pending,ep,assets,task['variant'])
            validate(pending)
            pending.rename(folder)
            topics.add(topic)
            titles.add(title)
            lenses.add(lens)
            print('Accepted after screening',tested,'records',flush=True)
            return
        except Skip as exc:
            rejections[str(exc)]=rejections.get(str(exc),0)+1
            if pending.is_dir():
                # Failed media never carries a delivery receipt.
                shutil.rmtree(pending)
            if rejections.get('quality',0)>=3:break
    print('Screened out',rejections,flush=True)
    raise Skip('No qualified film. Do not publish.')

def main():
    plan=read(WORK/'plan.json')
    topics=set(plan['topics']);titles=set(plan['titles'])
    lenses=set(plan.get('angles',[]));seen=set()
    for i,task in enumerate(plan['tasks']):
        print('Making',task['slot'],flush=True)
        produce(i,task,topics,titles,lenses,seen)

if __name__=='__main__':main()
