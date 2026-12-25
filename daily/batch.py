"""Queue contains only public production information and opaque topic fingerprints."""
import shutil
from .channel import WORK, read, fingerprint, validate
from .heritage import items, Skip, record, photos
from .film import make
from .scripts import feature, FEATURES

def starters():
    for key in FEATURES:
        for row in items(12 if key=='1123100040000' else 13):
            if row['ccbaCpno']==key:yield row

def produce(i,task,topics,titles):
    folder=WORK/str(i)
    assert not folder.exists()
    for row in starters():
        topic=fingerprint(row['ccbaMnm1'])
        if topic in topics:continue
        info=record(row)
        ep,pref=feature(info)
        title=fingerprint(ep['title'])
        if title in titles:continue
        assets=photos(info,pref)
        make(folder,ep,assets,task['variant'])
        validate(folder)
        topics.add(topic)
        titles.add(title)
        return
    raise Skip('No eligible feature')

def main():
    plan=read(WORK/'plan.json')
    topics=set(plan['topics']);titles=set(plan['titles'])
    for i,task in enumerate(plan['tasks']):
        print('Making',task['slot'],flush=True)
        produce(i,task,topics,titles)

if __name__=='__main__':main()
