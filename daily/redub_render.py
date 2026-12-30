"""Re-render only the reviewed, already recorded takes. No account access."""
import json
from pathlib import Path
import re
from . import channel as c
from .film import make
from .redub_sources import prepare
from .heritage import Skip
from studio.base import install_fonts,write

ORIGINALS=Path(__file__).with_name('redub-20261230.json')


def render():
    install_fonts()
    rows={r['key']:r for r in c.read(ORIGINALS)['reservations']}
    audio=c.WORK/'audio'
    batch=sorted(audio.glob('*.json'))
    c.check(1<=len(batch)<=3, 'Batch size')
    complete=0
    for index, path in enumerate(batch):
        source=rows[path.stem]
        take=c.read(path)
        c.check(take['source']==source['key'], 'Recording identity')
        take['wav']=path.with_suffix('.wav')
        out=c.WORK/'delivery'/source['key']
        try:
            ep,assets=prepare(source)
            make(out,ep,assets,'story',take=take)
            item,meta,_=c.validate(out)
            c.check(c.fingerprint(item['topic'])==source['topic'] and
                    c.fingerprint(meta['title'])==source['title'],'Identity mismatch')
            qa=c.read(out/'qa.json')
            write(out/'redub.json',dict(source=source['key'],speech=take['speechHash'],
                  recording=take['sha256'],kind=ep['redub_source']))
            print(f"::notice title=Redub QA::Pass {index+1}, {qa['media']['seconds']:.2f}s, {len(assets)} licensed images, {len(ep['beats'])} cues",flush=True)
            complete+=1
        except Exception as err:
            reason=str(err) if isinstance(err,(Skip,c.Closed,ValueError)) else type(err).__name__
            reason=re.sub('[^a-zA-Z0-9 ._-]', '',reason)[:84]
            print(f'::warning title=Redub QA::Hold {index+1} {reason}',flush=True)
            if (out/'qa.json').is_file():
                qa=c.read(out/'qa.json')
                for problem in (qa['errors']+qa['warnings'])[:5]:
                    print('::warning title=QA::'+re.sub('[^가-힣a-zA-Z0-9 ._-]', '',str(problem))[:110])
    c.check(complete==len(batch),'Some deliveries held')


if __name__=='__main__':
    render()
