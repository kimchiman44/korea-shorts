"""One manual command. An episode becomes deliverable only after all checks pass."""
import argparse, os, sys, time, tempfile, re
from pathlib import Path
from .base import ROOT, MODEL, REV, catalog, validate, verify, read, write, require, now, normalize
from .commons import discover, verify_media
from .voice import narrate
from .score import mix
from .edit import render
from .quality import audit
from .graphics import LAND

def plan(selection, previous=(), repeat=False):
    items=catalog()
    key=normalize(selection)
    if key in ('auto','자동',''):
        todo=[k for k in ['14_getbol',*list(items)] if k not in previous]
        require(todo,"모든 주제 제작 완료")
        return [items[todo[0]]]
    if key in ('all','전체'):
        return [e for k,e in items.items() if repeat or k not in previous]
    result=[]
    for term in selection.split(','):
        t=normalize(term)
        options=[e for k,e in items.items() if t and t in {normalize(x) for x in [k,k[:2],str(int(k[:2])),e['topic'],*e['tags']]}]
        if not options:
            options=[e for e in items.values() if t and t in normalize(e['topic'])]
        require(len(options)==1,"주제가 없거나 여러 건입니다. 번호나 등록 주제명을 입력하세요.")
        e=options[0]
        require(e not in result and (repeat or e['id'] not in previous),"이미 제작한 주제입니다. 재제작 옵션을 확인하세요.")
        result.append(e)
    return result

def storyboard(ep,scenes,media):
    require(len(scenes)==len(media['order']),"Missing shots")
    used={}
    slug=ep['id'][:2]
    for i,(s,m) in enumerate(zip(scenes,media['order'])):
        if 'shots' in ep:
            code,label,x,y,z0,z1,effect,fx,*offset=ep['shots'][i]
            require(code==m,"Curated media changed")
            s.update(media=m,label=label,camera=[x,y,z0,z1],effect=effect,fx=fx,
                     offset=offset[0] if offset else 0,transition='fade' if i in (4,15,18) else '')
            continue
        count=used.get(m,0);used[m]=count+1
        focus=[.50,.38,.62,.46,.55,.44,.58,.5][count%8]
        z=1.02+(count%4)*.14
        if slug=='06': z=1.24+(count%4)*.25
        push=.13 if ep['style'] in ('nature','history') else .21
        a=s['accent']
        effect='timeline' if re.match(r'^\d{4}년',a) else 'number' if re.match(r'^\d',a) and i else ''
        if slug=='01' and i in (7,9):
            effect='bars';s['series']=[['23년',7.9],['24년',10],['25년',11.3]]
        if slug=='02' and a in ('ㅁ','ㅂ','ㅍ','ㅅ','마, 바, 파'):effect='glyph'
        if slug=='05' and i==4:effect='country'
        if slug=='06' and i in (10,15):
            effect='bars';s['series']=[['약 5년',60],['약 6개월',6]]
        if slug=='06' and i in (4,7,13):
            effect='sales'; s['sales']={4:1,7:9,13:10}[i]
        if slug=='07' and i in (4,7,9,14):
            effect='heat'; s['modern']=i==14
        if slug=='09' and i in (1,10):effect='target'
        if slug=='11' and i in (0,9):effect='stack'
        label={'03':'직지  ·  복제 및 관련 자료', '04':'LNG 운반선 관련 자료', '09':'양궁  ·  관련 자료 화면',
               '11':'반도체 구조  ·  예시 자료','12':'숲과 버섯  ·  자료 화면',
               '13':'제주 해녀  ·  자료 화면'}.get(slug,ep["topic"]+"  ·  자료 화면")
        moves=[z,z+push] if (i+count)%2 else [z+push,z]
        s.update(media=m,label=label,camera=[focus,.50+(count%3-1)*.036,*moves],effect=effect,
                 drift=.079 if i%2 else -.068,
                 fx='hit' if not i else 'ping' if effect else 'sweep' if i%5==2 else '',
                 transition=('wipe' if ep['style'] in ('industry','sports') else 'fade') if i%4==2 else '')

        # Focal points for narrow portrait crops, after EXIF orientation.
        if slug=='13':
            focus=[.565,.49,.59,.53,.67,.59,.41,.6,.466,.35,.502,.655,.30,.55,.595][i]
            cy=[.41,.45,.37,.8,.43,.49,.5,.48,.39,.5,.49,.82,.52,.355,.38][i]
            z=[1.03,1.04,1.37,1.04,1.46,1.02,1.06,1.06,1.23,1.34,1.14,1.19,1.23,1.24,1.14][i]
            s.update(camera=[focus,cy,z,z+.105] if i%2 else [focus,cy,z+.115,z],drift=.032 if i%2 else -.038)
        if slug=='08':
            s['camera'][0]=[.405,.475,.47,.65,.35,.395,.574,.463,.59,.387,.514,.305,.42,.44][i]
            s['drift']*=.72
        if slug=='12' and '1973' in s['text']:s.update(display='1973–1978년')

TYPECAST_MISO = 'tc_677f2ac4934cbfb52bee8a9c'
TYPECAST_LICENSE = 'https://typecast.ai/kr/pricing/api/'


def package(folder,ep,scenes,assets,facts,voice):
    if voice == TYPECAST_MISO:
        narrator=dict(provider="Typecast",preset="미소",voice_id=voice,synthetic=True,
                      license=TYPECAST_LICENSE)
    else:
        require(voice in ('F1','F2'), "Unrecognized narrator")
        narrator=dict(provider="Supertonic 3",preset=voice,synthetic=True,
                      license=MODEL+"/blob/"+REV+"/LICENSE")
    tags=' '.join('#'+a.replace(' ','') for a in ['한국의발견',*ep['tags'],'Shorts'])
    title=ep['title']
    meta=dict(channel="한국의 발견",handle="@한국의발견스토리",title=title,tags=tags,upload_enabled=False)
    links=["사실 확인"]+[s["name"]+" "+s["url"] for s in facts]
    if ep.get('rail_reference'):links.append(ep['rail_reference'])
    if ep['id']=='14_getbol':
        links+=["철새 이동 경로는 개념도입니다. 호주·미국·스페인 등에서 촬영된 생태 자료를 포함합니다.",
                "지도 원본 Natural Earth · 퍼블릭 도메인 https://www.naturalearthdata.com/about/terms-of-use/"]
    licences={m['license']:m['license_url'] for m in assets}
    credits=[f"{m['title']} / {m['attribution']} / {m['license']} {m['page']}" for m in assets]
    tracks=read(folder/"audio.json")["cleared_audio"]
    sound=" / ".join(t["credit"] for t in tracks) or "내레이션 전용"
    desc="\n".join([title,"",*links,"","사진과 영상 · 세로 재구성, 확대, 색 보정, 발췌 및 자막 합성. 영상 원음 제외.",
        *credits,*[f'{k} {v}' for k,v in licences.items()],"",
        f"AI로 합성한 한국어 내레이션 · {narrator['provider']} {narrator['preset']} | {sound}",tags])
    require(len(desc.encode('utf8'))<=5000 and '<' not in desc and '>' not in desc,"Description exceeds YouTube limits")
    write(folder/"description.txt",desc);write(folder/"title.txt",title)
    write(folder/"upload.json",dict(**meta,description=desc))
    write(folder/"sources.json",dict(episode=ep['id'],facts=facts,media=assets,
          voice=narrator,
          fonts="Pretendard 1.3.9 · SIL OFL 1.1 https://github.com/orioncactus/pretendard",
          map=LAND if 'map' in [s['media'] for s in scenes] else None,
          soundtrack=sound,additional_audio=tracks))
    write(folder/"storyboard.json",scenes)

def research(ep):
    results=[]
    for src in ep['sources']:
        for k in range(3):
            report=verify(src)
            if report["status"]!="unavailable":break
            time.sleep((k+1)*2)
        if report["status"]=="unavailable":
            from datetime import datetime,timezone
            for receipt in read(ROOT/"verified.json").get(ep["id"],[]):
                age=datetime.now(timezone.utc)-datetime.fromisoformat(receipt["checked"])
                if (all(receipt.get(k)==v for k,v in src.items()) and receipt["status"]=="matched"
                    and receipt["body_sha256"] and 0<=age.days<30):
                    report=dict(receipt,status="verified_snapshot",live=report)
                    break
        print(src['name'],report['status'],report.get('missing',[]),flush=True)
        results.append(report)
    return results

def build(ep,root,voice):
    validate(ep)
    name=ep["id"]
    stage=Path(tempfile.mkdtemp(prefix=name+"-",dir=root/".checks"))
    facts=research(ep)
    write(stage/'factcheck.json',facts)
    require(all(r['status'] in ('matched','verified_snapshot') for r in facts),f"근거 확인 보류 {name} {stage}")
    plan_media=read(ROOT/"media"/(name+".json"))
    assets=verify_media(plan_media['assets'])
    lines=narrate(ep,stage,voice)
    storyboard(ep,lines,plan_media)
    mix(stage,lines,ep['style'])
    render(ep,lines,assets,stage)
    package(stage,ep,lines,assets,facts,voice)
    report=audit(stage,lines,assets)
    require(report['passed'],f"{stage} {report['errors']}")
    (stage/"mix.wav").unlink()
    out=root/"passed"/name
    if out.exists():out=out.with_name(name+"-"+stage.name.split("-")[-1])
    stage.rename(out)
    print("PASS",out,flush=True)
    return out

def main():
    p=argparse.ArgumentParser()
    p.add_argument('topic',nargs='?',default="auto")
    p.add_argument('--output',type=Path,default=Path('delivery'))
    p.add_argument('--repeat',action='store_true')
    p.add_argument('--voice',choices=['F1','F2'],default='F1')
    p.add_argument('--discover',help="미등록 소재 검색, 후보만 생성")
    opts=p.parse_args()
    root=opts.output
    root.mkdir(exist_ok=True,parents=True)
    if opts.discover:
        write(root/"review.json",discover(opts.discover,True)+discover(opts.discover))
        return
    for dirname in ('.checks','passed'):(root/dirname).mkdir(exist_ok=True)
    ledger=root/'history.json'
    prior=read(ledger) if ledger.exists() else {}
    jobs=plan(opts.topic,prior,opts.repeat)
    require(jobs,"미제작 주제가 없습니다.")
    failures=[]
    for ep in jobs:
        try:
            print("START",ep['id'],flush=True)
            build(ep,root,opts.voice)
            prior[ep['id']]=now()
            write(ledger,prior)
        except Exception as exc:
            failures.append(ep["id"]);print("FAILED",ep['id'],str(exc).split('?')[0][:440],file=sys.stderr,flush=True)
    if failures:raise SystemExit("검사 보류 "+", ".join(failures))
if __name__=='__main__': main()
